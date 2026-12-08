"""Prepare the time-ordered, scored test replay: python -m src.monitor.build_replay."""

from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Dict, Optional

import pandas as pd

from src.data.config import MODELS_DIR, PROJECT_ROOT
from src.monitor.archive import REPLAY_PATH
from src.monitor.incidents import grid_incidents
from src.monitor.replay import V5_DIR, _iso, _r, grid_snapshot, merge_flicker, predicted_episodes, severity_of

MODEL_DIR = MODELS_DIR / "hybrid_xgb_ewma_v5"
GEO_DIR = PROJECT_ROOT / "data" / "geo"
MEASUREMENTS = ["meter_id", "event_timestamp", "feeder_id", "voltage_V", "frequency_Hz",
                "neutral_current_A", "derived_load_kW", "derived_export_kW", "breaker_state"]


def _read_scored_test(v5_dir: Path, model_dir: Path) -> pd.DataFrame:
    from src.models.xgboost_hybrid import HybridXGBoostDetector

    detector = HybridXGBoostDetector.load(model_dir)
    window = []
    scored = []
    for split in ("test_temporal", "test_spatial"):
        df = pd.read_parquet(v5_dir / "processed" / f"{split}.parquet", filters=window or None)
        df["event_timestamp"] = pd.to_datetime(df["event_timestamp"], utc=True)
        if df.empty:
            raise ValueError(f"No {split} data in the temporal test window")
        if split == "test_temporal":
            window = [("event_timestamp", ">=", _iso(df["event_timestamp"].min())),
                      ("event_timestamp", "<=", _iso(df["event_timestamp"].max()))]
        print(f"Scoring {len(df):,} {split} readings…", flush=True)
        predictions = detector.predict(df.drop(columns=["label_25", "label_tier1"], errors="ignore"))
        part = df[MEASUREMENTS].copy()
        part["pred_label_25"] = predictions["pred_label_25"].astype(str).to_numpy()
        part["pred_label_tier1"] = predictions["pred_label_tier1"].astype(str).to_numpy()
        part["label_25_confidence"] = predictions["label_25_confidence"].to_numpy()
        part["unseen_in_training"] = split == "test_spatial"
        scored.append(part)
    return pd.concat(scored, ignore_index=True)


def _packed(value: Any) -> str:
    return json.dumps(value, allow_nan=False, separators=(",", ":"))


def _readings(rows: pd.DataFrame) -> Dict[str, Any]:
    return {
        r.meter_id: {
            "voltage_V": _r(r.voltage_V, 1), "neutral_current_A": _r(r.neutral_current_A),
            "frequency_Hz": _r(r.frequency_Hz), "active_power_kW": _r(r.derived_load_kW),
            "breaker_state": str(r.breaker_state) if pd.notna(r.breaker_state) else None,
            "prediction": {"label": r.pred_label_25, "tier1": r.pred_label_tier1,
                           "confidence": _r(r.label_25_confidence, 4),
                           "severity": "OK" if r.pred_label_tier1 == "NORMAL" else severity_of(r.pred_label_tier1)},
        }
        for r in rows.itertuples(index=False)
    }


def _load_summary(rows: pd.DataFrame) -> Dict[str, Any]:
    return {"total_load_kw": _r(rows["derived_load_kW"].sum(), 4), "total_meters": len(rows),
            "avg_voltage_v": _r(rows["voltage_V"].mean(), 1), "active_meters": int(rows["voltage_V"].count()),
            "export_kwh": _r(rows["derived_export_kW"].sum() / 60.0, 7)}


def write_replay(path: Path, rows: pd.DataFrame, heads: pd.DataFrame, substations: pd.DataFrame,
                 model_f1: Optional[float] = None, confirm_minutes: int = 2,
                 merge_gap_min: int = 0) -> Dict[str, Any]:
    """Publish a complete archive atomically. Input rows already contain predictions.

    ``confirm_minutes`` consecutive minutes of one verdict raise an alert; runs on one meter
    less than ``merge_gap_min`` apart are one alert (0 keeps them apart).
    """
    rows = rows.sort_values(["event_timestamp", "meter_id"], kind="mergesort")
    cols = ["meter_id", "feeder_id", "substation_id", "unseen_in_training"]
    cols += ["dcu_id"] if "dcu_id" in rows else []
    topology = rows[cols].drop_duplicates()
    if "dcu_id" in topology:
        topology["dcu_id"] = topology["dcu_id"].fillna("")  # cellular meters have no DCU
    if topology.empty or topology.isna().any().any() or topology["meter_id"].duplicated().any():
        raise ValueError("Replay needs a fixed feeder and substation for every test meter")
    meters = topology.set_index("meter_id").to_dict(orient="index")
    feeder_map = (topology.groupby("substation_id")["feeder_id"].unique().map(sorted).to_dict())
    frames = rows.groupby("event_timestamp", sort=True)
    timestamps = frames.size()
    expected = pd.date_range(timestamps.index[0], timestamps.index[-1], freq="min")
    if (not timestamps.index.equals(expected) or not timestamps.eq(len(meters)).all()
            or rows.duplicated(["event_timestamp", "meter_id"]).any()):
        raise ValueError("Replay needs exactly one reading per test meter per consecutive minute")

    positions = {_iso(t): i for i, t in enumerate(timestamps.index)}

    def pos(iso: str) -> int:
        # Incidents may start (SCADA) a few minutes before the first replayed minute.
        return positions.get(iso, 0 if iso < next(iter(positions)) else len(positions) - 1)

    episodes = merge_flicker(predicted_episodes(rows, k=confirm_minutes), merge_gap_min)
    incidents = grid_incidents(episodes, meters, heads, substations)
    member_of = {mid: inc["id"] for inc in incidents for mid in inc["member_ids"]}
    meta = {"meters": meters, "feeders": sorted(topology["feeder_id"].unique()),
            "model_f1_pct": _r(model_f1 * 100, 2) if model_f1 is not None else None,
            "first_timestamp": next(iter(positions)), "last_timestamp": next(reversed(positions))}
    head_groups = dict(tuple(heads.groupby("ts")))
    sub_groups = dict(tuple(substations.groupby("ts")))
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        with closing(sqlite3.connect(staged)) as db, db:
            db.executescript("""
                CREATE TABLE metadata (payload TEXT NOT NULL);
                CREATE TABLE minutes (seq INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE episodes (
                    id TEXT PRIMARY KEY, label TEXT NOT NULL, start_seq INTEGER NOT NULL,
                    confirmed_seq INTEGER NOT NULL, end_seq INTEGER NOT NULL, payload TEXT NOT NULL,
                    incident_id TEXT
                );
                CREATE INDEX episodes_by_confirmation ON episodes (confirmed_seq, id);
                CREATE TABLE incidents (
                    id TEXT PRIMARY KEY, label TEXT NOT NULL, start_seq INTEGER NOT NULL,
                    confirmed_seq INTEGER NOT NULL, end_seq INTEGER NOT NULL, payload TEXT NOT NULL
                );
            """)
            db.execute("INSERT INTO metadata VALUES (?)", (_packed(meta),))
            for seq, (ts, minute) in enumerate(frames):
                scopes = {f: _load_summary(g) for f, g in minute.groupby("feeder_id")}
                scopes["ALL"] = _load_summary(minute)
                payload = {"meters": _readings(minute), "loads": scopes, "finished": seq == len(timestamps) - 1,
                           "substations": grid_snapshot(head_groups.get(ts, heads.iloc[:0]),
                                                        sub_groups.get(ts, substations.iloc[:0]), feeder_map)}
                db.execute("INSERT INTO minutes VALUES (?, ?, ?)", (seq, _iso(ts), _packed(payload)))
            confirmed_seq = {}
            for e in episodes:
                e.update(meters[e["meter_id"]], confidence=e.pop("confirmation_confidence"))
                e["incident_id"] = member_of.get(e["id"])
                confirmed_seq[e["id"]] = positions[e["confirmed_at"]]
                db.execute("INSERT INTO episodes VALUES (?, ?, ?, ?, ?, ?, ?)", (
                    e["id"], e["pred_label_25"], positions[e["start"]], positions[e["confirmed_at"]],
                    positions[e["end"]], _packed(e), e["incident_id"]))
            for inc in incidents:
                inc["members"] = sorted(([confirmed_seq[m], m] for m in inc.pop("member_ids")))
                db.execute("INSERT INTO incidents VALUES (?, ?, ?, ?, ?, ?)", (
                    inc["id"], inc["pred_label_25"], pos(inc["start"]), pos(inc["confirmed_at"]),
                    pos(inc["end"]), _packed(inc)))
        staged.replace(path)
    return meta


def build_replay(path: Path = REPLAY_PATH) -> Dict[str, Any]:
    rows = _read_scored_test(V5_DIR, MODEL_DIR)
    geo = json.loads((GEO_DIR / "meters.geojson").read_text(encoding="utf-8"))
    substations = {f["properties"]["meter_id"]: f["properties"]["substation_id"] for f in geo["features"]}
    rows["substation_id"] = rows["meter_id"].map(substations)
    grid = [pd.read_parquet(V5_DIR / f"{name}.parquet", filters=[
        ("ts", ">=", _iso(rows["event_timestamp"].min())), ("ts", "<=", _iso(rows["event_timestamp"].max())),
    ]) for name in ("feeder_head", "substation")]
    for table in grid:
        table["ts"] = pd.to_datetime(table["ts"], utc=True)
    results = PROJECT_ROOT / "reports" / "ewma_hybrid_results_v5.json"
    f1 = json.loads(results.read_text(encoding="utf-8"))["splits"]["test_spatial"]["tier2_macro_f1_present"] \
        if results.exists() else None
    return write_replay(path, rows, *grid, model_f1=f1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REPLAY_PATH)
    args = parser.parse_args()
    meta = build_replay(args.output)
    print(f"Replay ready: {len(meta['meters'])} meters, {meta['first_timestamp']} to {meta['last_timestamp']}")
    print(args.output.resolve())


if __name__ == "__main__":
    main()
