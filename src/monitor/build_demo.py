"""Score the demo dataset and write its console replay: python -m src.monitor.build_demo.

Run ``python -m src.data_gen.v5.demo`` first. Steps:

1. v5 features for all 200 meters over the 5 demo days -> ``data/demo/processed/demo.parquet``
   (the report backend and root-cause investigator read this);
2. the v5 detector scores every minute (causal: the history days warm it up);
3. the replay range (day 3 06:00 onwards) becomes ``data/demo/monitor_cache/demo_replay.sqlite3``,
   grid incidents included.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict

import pandas as pd

from src.data.config import MODELS_DIR, PROJECT_ROOT
from src.data_gen.v5.demo import DEMO_DIR
from src.monitor.build_replay import MEASUREMENTS, write_replay

DEMO_PROCESSED = DEMO_DIR / "processed"
DEMO_REPLAY_PATH = DEMO_DIR / "monitor_cache" / "demo_replay.sqlite3"
SCORED_PATH = DEMO_DIR / "monitor_cache" / "scored.parquet"
#: Demo alerting: three consecutive minutes confirm an alert, and runs on one meter less than
#: ten minutes apart are one alert, so a drifting meter does not raise a dozen of them.
CONFIRM_MINUTES = 3
MERGE_GAP_MIN = 10
MODEL_DIR = MODELS_DIR / "hybrid_xgb_ewma_v5"
METERS_PER_BATCH = 25


def build_features(demo_dir: Path = DEMO_DIR, out: Path = DEMO_PROCESSED / "demo.parquet") -> pd.DataFrame:
    from src.data.feature_matrix import FEATURE_EXPORT_COLUMNS, compute_feature_matrix

    telemetry = demo_dir / "telemetry.parquet"
    if out.exists() and out.stat().st_mtime > telemetry.stat().st_mtime:
        print(f"Reusing features in {out}", flush=True)
        return pd.read_parquet(out)
    meters = sorted(pd.read_parquet(telemetry, columns=["meter_id"])["meter_id"].unique())
    parts = []
    for i in range(0, len(meters), METERS_PER_BATCH):
        batch = meters[i:i + METERS_PER_BATCH]
        print(f"Features: meters {i + 1}-{i + len(batch)} of {len(meters)}", flush=True)
        df = compute_feature_matrix(pd.read_parquet(telemetry, filters=[("meter_id", "in", batch)]))
        keep = list(dict.fromkeys([*FEATURE_EXPORT_COLUMNS, "dcu_id", "substation_id"]))
        parts.append(df[[c for c in keep if c in df.columns]])
    feats = pd.concat(parts, ignore_index=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    feats.to_parquet(out, index=False)
    return feats


def score(feats: pd.DataFrame, model_dir: Path = MODEL_DIR) -> pd.DataFrame:
    from src.models.xgboost_hybrid import HybridXGBoostDetector

    detector = HybridXGBoostDetector.load(model_dir)
    held = set(json.loads((PROJECT_ROOT / "data" / "v5" / "splits_manifest.json").read_text(encoding="utf-8"))
               ["meters"]["held_out_meters"])
    parts = []
    for i, (meter_ids, g) in enumerate(feats.groupby(feats["meter_id"].rank(method="dense").sub(1)
                                                     .floordiv(METERS_PER_BATCH))):
        print(f"Scoring batch {int(meter_ids) + 1}", flush=True)
        pred = detector.predict(g.drop(columns=["label_25", "label_tier1"], errors="ignore"))
        part = g[MEASUREMENTS + ["substation_id", "dcu_id"]].copy()
        part["pred_label_25"] = pred["pred_label_25"].astype(str).to_numpy()
        part["pred_label_tier1"] = pred["pred_label_tier1"].astype(str).to_numpy()
        part["label_25_confidence"] = pred["label_25_confidence"].to_numpy()
        parts.append(part)
    rows = pd.concat(parts, ignore_index=True)
    rows["event_timestamp"] = pd.to_datetime(rows["event_timestamp"], utc=True)
    rows["unseen_in_training"] = rows["meter_id"].isin(held)
    return rows


def build_demo(demo_dir: Path = DEMO_DIR, path: Path = DEMO_REPLAY_PATH, rescore: bool = False) -> Dict[str, Any]:
    meta = json.loads((demo_dir / "demo_meta.json").read_text(encoding="utf-8"))
    telemetry = demo_dir / "telemetry.parquet"
    if not rescore and SCORED_PATH.exists() and SCORED_PATH.stat().st_mtime > telemetry.stat().st_mtime:
        rows = pd.read_parquet(SCORED_PATH)
    else:
        rows = score(build_features(demo_dir))
        SCORED_PATH.parent.mkdir(parents=True, exist_ok=True)
        rows.to_parquet(SCORED_PATH, index=False)
    start = pd.Timestamp(meta["replay_start"])
    rows = rows[rows["event_timestamp"] >= start]
    grid = []
    for name in ("feeder_head", "substation"):
        t = pd.read_parquet(demo_dir / f"{name}.parquet")
        t["ts"] = pd.to_datetime(t["ts"], utc=True)
        grid.append(t[t["ts"] >= start - pd.Timedelta(minutes=30)])
    results = PROJECT_ROOT / "reports" / "ewma_hybrid_results_v5.json"
    f1 = json.loads(results.read_text(encoding="utf-8"))["splits"]["test_spatial"]["tier2_macro_f1_present"] \
        if results.exists() else None
    return write_replay(path, rows, *grid, model_f1=f1, confirm_minutes=CONFIRM_MINUTES,
                        merge_gap_min=MERGE_GAP_MIN)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--output", type=Path, default=DEMO_REPLAY_PATH)
    ap.add_argument("--rescore", action="store_true", help="score again even if the scored cache is fresh")
    args = ap.parse_args()
    meta = build_demo(path=args.output, rescore=args.rescore)
    print(f"Demo replay ready: {len(meta['meters'])} meters, {meta['first_timestamp']} to {meta['last_timestamp']}")
    print(args.output.resolve())


if __name__ == "__main__":
    main()
