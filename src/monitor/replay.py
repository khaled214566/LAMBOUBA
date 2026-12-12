"""
v5 single-day replay and shared monitoring helpers
==================================================
The day-based API steps through the v5 operational day on a replay clock.
The indexed PowerSense console replay in ``src.monitor.archive`` shares
this module's alert, report, and grid formatting. The day replay uses:

* meter telemetry and the detector's per-minute verdict (processed test splits)
* feeder heads and substations (``feeder_head.parquet``, ``substation.parquet``)
* alerts: runs of non-normal predictions on one meter, raised only once the
  detector confirms them (2 of 5 consecutive minutes), exactly like the
  episode evaluation. Ground-truth labels are never used.

``DayReplay`` accepts injected frames for tests. ``DayReplay.load()`` builds
them from the v5 files when a day-based endpoint is called.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from src.data.config import PROJECT_ROOT, TIER1_TARGET_MAP

logger = logging.getLogger(__name__)

V5_DIR = PROJECT_ROOT / "data" / "v5"
CACHE_DIR = V5_DIR / "monitor_cache"
OPERATIONAL_DATE = "2026-11-26"
SIX_FAMILY_LABELS = {"device_fault", "meter_drift", "constant_bias", "overvoltage", "undervoltage",
                     "power_cut", "dropout", "missing_data", "tamper_magnetic"}
SEVERITY = {"FALSIFICATION_ATTACK": "HIGH", "EQUIPMENT_FAULT": "MEDIUM", "GENUINE_GRID_EVENT": "MEDIUM",
            "DATA_QUALITY_ISSUE": "INFO"}
#: Which signal best shows each kind of anomaly in the episode replay.
SIGNAL_BY_TIER1 = {"GENUINE_GRID_EVENT": "voltage_V", "FALSIFICATION_ATTACK": "neutral_current_A",
                   "EQUIPMENT_FAULT": "derived_load_kW", "DATA_QUALITY_ISSUE": "derived_load_kW"}
TREND_MINUTES = 12


def severity_of(tier1: str) -> str:
    return SEVERITY.get(tier1, "INFO")


def _r(x: Any, nd: int = 2) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if not np.isfinite(v) else round(v, nd)


def _pct(confidence: float) -> float:
    """A confidence as a one-decimal percentage that reads 100 only when it is exactly 1."""
    from src.models.report_knowledge import confidence_pct

    return confidence_pct(confidence)


def predicted_episodes(frame: pd.DataFrame, k: int = 2, n: int = 5) -> List[Dict[str, Any]]:
    """Runs of one non-normal predicted class on one meter, kept only once k of n minutes confirm them."""
    out: List[Dict[str, Any]] = []
    f = frame.sort_values(["meter_id", "event_timestamp"], kind="mergesort")
    for meter, g in f.groupby("meter_id", sort=True):
        labels = g["pred_label_25"].to_numpy()
        ts = g["event_timestamp"].to_numpy()
        conf = g["label_25_confidence"].to_numpy() if "label_25_confidence" in g else np.full(len(g), np.nan)
        start = None
        for i in range(len(labels) + 1):
            same = i < len(labels) and start is not None and labels[i] == labels[start]
            if same:
                continue
            # normal_* operating states (export, capacitive) are tier-1 NORMAL, never alerts
            if start is not None and TIER1_TARGET_MAP.get(str(labels[start]), "NORMAL") != "NORMAL":
                run = slice(start, i)
                # k-of-n confirmation inside the run (consecutive minutes of the same verdict).
                if i - start >= k:
                    confirm_idx = start + k - 1
                    lab = str(labels[start])
                    t1 = TIER1_TARGET_MAP.get(lab, "NORMAL")
                    c = conf[run]
                    out.append({
                        "id": f"{meter}@{_iso(ts[start])}",
                        "meter_id": str(meter),
                        "start": _iso(ts[start]),
                        "end": _iso(ts[i - 1]),
                        "confirmed_at": _iso(ts[confirm_idx]),
                        "duration_min": int(i - start),
                        "pred_label_25": lab,
                        "pred_label_tier1": t1,
                        "confidence": _r(np.nanmean(c), 4) if np.isfinite(c).any() else None,
                        "confirmation_confidence": _r(conf[confirm_idx], 4),
                        "severity": severity_of(t1),
                    })
            start = i if i < len(labels) else None
    out.sort(key=lambda e: (e["confirmed_at"], e["meter_id"]))
    return out


def merge_flicker(episodes: List[Dict[str, Any]], gap_min: int) -> List[Dict[str, Any]]:
    """One alert per anomaly: runs on one meter less than ``gap_min`` apart become one episode.

    The detector can alternate between close classes (meter_drift / constant_bias) on one
    drifting meter; without this, one anomaly becomes a dozen alerts. The merged episode keeps
    the first confirmation and takes the class that covers the most minutes.
    """
    if gap_min <= 0:
        return episodes
    by_meter: Dict[str, List[Dict[str, Any]]] = {}
    for e in sorted(episodes, key=lambda x: (x["meter_id"], x["start"])):
        by_meter.setdefault(e["meter_id"], []).append(e)
    out = []
    gap = pd.Timedelta(minutes=gap_min)
    for eps in by_meter.values():
        group = [eps[0]]
        for e in eps[1:]:
            if pd.Timestamp(e["start"]) - pd.Timestamp(group[-1]["end"]) <= gap:
                group.append(e)
                continue
            out.append(_merged(group))
            group = [e]
        out.append(_merged(group))
    out.sort(key=lambda e: (e["confirmed_at"], e["meter_id"]))
    return out


def _merged(group: List[Dict[str, Any]]) -> Dict[str, Any]:
    if len(group) == 1:
        return group[0]
    minutes: Dict[str, int] = {}
    for e in group:
        minutes[e["pred_label_25"]] = minutes.get(e["pred_label_25"], 0) + e["duration_min"]
    lab = max(minutes, key=lambda k: (minutes[k], k))
    first, last = group[0], group[-1]
    confs = [(e["confidence"], e["duration_min"]) for e in group if e["confidence"] is not None]
    t1 = TIER1_TARGET_MAP.get(lab, "NORMAL")
    span = int((pd.Timestamp(last["end"]) - pd.Timestamp(first["start"])).total_seconds() // 60) + 1
    return dict(first, end=last["end"], duration_min=span, pred_label_25=lab, pred_label_tier1=t1,
                severity=severity_of(t1),
                confidence=_r(sum(c * d for c, d in confs) / sum(d for _, d in confs), 4) if confs else None)


def _iso(t: Any) -> str:
    ts = pd.Timestamp(t)
    return (ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")).isoformat()


def alert_view(episode: Dict[str, Any], meter: Any, at: str, is_read: bool = False) -> Dict[str, Any]:
    e = episode
    active = e["end"] >= at
    confidence = _confidence_text(e["confidence"])
    duration = "ongoing" if active else f"{e['duration_min']} min"
    return {
        "id": e["id"], "severity": e["severity"], "is_read": is_read,
        "title": f"{e['pred_label_25']} — {e['meter_id']}",
        "description": f"{meter['feeder_id']} · {meter['substation_id']} · {e['pred_label_tier1']}"
                       f" · confidence {confidence} · {duration}",
        "timestamp": e["confirmed_at"][11:16], "meter_id": e["meter_id"],
        "feeder_id": meter["feeder_id"], "substation_id": meter["substation_id"],
        "label": e["pred_label_25"], "tier1": e["pred_label_tier1"],
        "confidence": e["confidence"], "start": e["start"], "end": e["end"],
        "duration_min": e["duration_min"], "active": active, "report_time": e["confirmed_at"],
        "rc_eligible": e["pred_label_25"] in SIX_FAMILY_LABELS,
    }


def _confidence_text(value: Optional[float]) -> str:
    from src.models.report_knowledge import confidence_text

    return confidence_text(value)


def audit_row(alert: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "event_id": alert["id"], "timestamp": alert["report_time"][:16].replace("T", " "),
        "location": f"{alert['meter_id']} · {alert['feeder_id']} · {alert['substation_id']}",
        "parameter": alert["label"], "norm": alert["tier1"],
        "certainty": _confidence_text(alert["confidence"]), "operator": "Detector (auto)",
        "status": "ACTIVE" if alert["active"] else "RESOLVED",
        "meter_id": alert["meter_id"], "report_time": alert["report_time"], "rc_eligible": alert["rc_eligible"],
    }


def audit_csv(rows: List[Dict[str, Any]]) -> str:
    cols = ["event_id", "timestamp", "location", "parameter", "norm", "certainty", "operator", "status"]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def grid_snapshot(heads: pd.DataFrame, subs: pd.DataFrame, substations: Dict[str, List[str]],
                  feeder_id: str = "ALL") -> List[Dict[str, Any]]:
    out = []
    for sid, feeders in substations.items():
        s = subs[subs["substation_id"] == sid]
        fl = []
        for f in feeders:
            if feeder_id not in ("", "ALL", None) and f != feeder_id:
                continue
            h = heads[heads["feeder_id"] == f]
            if len(h):
                r = h.iloc[0]
                fl.append({"feeder_id": f, "head_voltage_V": _r(r["head_voltage_V"], 1),
                           "total_current_A": _r(r["total_current_A"], 1), "delivered_kW": _r(r["delivered_kW"], 1),
                           "breaker_state": str(r["breaker_state"]), "tap_position": _r(r["tap_position"], 0)})
        if feeder_id not in ("", "ALL", None) and not fl:
            continue
        row = s.iloc[0] if len(s) else None
        out.append({"substation_id": sid, "mv_voltage_kV": _r(row["mv_voltage_kV"], 2) if row is not None else None,
                    "tap_position": _r(row["tap_position"], 0) if row is not None else None,
                    "total_kW": _r(row["total_kW"], 1) if row is not None else None, "feeders": fl})
    return sorted(out, key=lambda x: x["substation_id"])


def _earlier_firing(history: Optional[pd.DataFrame], alert: Dict[str, Any], feature: str, lang: str) -> str:
    """For a flag that reads 0 at the explained minute: how often it fired earlier in the same episode."""
    if history is None or feature not in history.columns or not alert.get("start"):
        return ""
    ts = pd.to_datetime(history["event_timestamp"], utc=True)
    seen = history.loc[(ts >= pd.Timestamp(alert["start"])) & (ts <= pd.Timestamp(alert["report_time"]))]
    fired = pd.to_datetime(seen.loc[seen[feature] == 1, "event_timestamp"], utc=True)
    if not len(fired):
        return ""
    n, total, last = len(fired), len(seen), fired.max().strftime("%H:%M")
    if lang == "fr":
        return f"Déclenché plus tôt dans cet épisode : {n} minute(s) sur {total}, la dernière à {last}."
    return f"Fired earlier in this episode: {n} of {total} minutes, last at {last}."


def xai_view(alert: Dict[str, Any], report: Dict[str, Any], lang: str = "en",
             history: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
    """The console's "why this alert" panel, from the deterministic technician report of that episode."""
    from src.models.report_knowledge import feature_info, format_value

    tech = report.get("technician") or {}
    feats = (report.get("section_2_why_classified") or {}).get("top_shap_features") or []
    feats = sorted(feats, key=lambda f: -abs(float(f.get("shap_contribution") or 0)))[:5]
    total = sum(abs(float(f.get("shap_contribution") or 0)) for f in feats) or 1.0
    steps = (tech.get("checklist") or {}).get("steps") or []
    name = (tech.get("verdict") or {}).get("name") or alert["label"]
    conf = f" ({_confidence_text(alert['confidence'])})" if alert.get("confidence") is not None else ""
    return {
        "alert_id": alert["id"], "meter_id": alert["meter_id"], "feeder_id": alert.get("feeder_id"),
        "substation_id": alert.get("substation_id"), "label": alert["label"], "report_time": alert["report_time"],
        "rc_eligible": bool(alert.get("rc_eligible")),
        "title": f"{name} — {alert['meter_id']}{conf}",
        "subtitle": tech.get("summary") or report.get("executive_note") or "",
        "top_features": [{
            "feature": f["feature"], "name": feature_info(f["feature"]).name(lang),
            "impact_pct": round(100 * abs(float(f.get("shap_contribution") or 0)) / total, 1),
            "direction": "supports" if float(f.get("shap_contribution") or 0) >= 0 else "against",
            "reading": format_value(f["feature"], f.get("value"), lang),
            "note": (_earlier_firing(history, alert, f["feature"], lang)
                     if feature_info(f["feature"]).kind == "flag" and f.get("value") == 0 else ""),
        } for f in feats],
        "actions": [f"{s['text']} — {s['expect']}" if s.get("expect") else s["text"] for s in steps],
    }


class ReplayClock:
    """Minute of the replayed day, advancing ``speed`` data-seconds per wall-second, wrapping at midnight."""

    def __init__(self, start_minute: int = 6 * 60, speed: float = 30.0, now: Callable[[], float] = time.monotonic):
        self.start_minute = int(start_minute)
        self.speed = float(speed)
        self._now = now
        self._t0 = now()

    def minute(self) -> int:
        elapsed_min = (self._now() - self._t0) * self.speed / 60.0
        return int(self.start_minute + elapsed_min) % 1440


class DayReplay:
    def __init__(self, frame: pd.DataFrame, feeder_head: pd.DataFrame, substation: pd.DataFrame,
                 daily_load: pd.DataFrame, model_f1: Optional[float], date: str = OPERATIONAL_DATE,
                 clock: Optional[ReplayClock] = None):
        self.date = date
        self.day = pd.Timestamp(date, tz="UTC")
        f = frame.copy()
        f["event_timestamp"] = pd.to_datetime(f["event_timestamp"], utc=True)
        self.frame = f.sort_values(["event_timestamp", "meter_id"], kind="mergesort").reset_index(drop=True)
        h = feeder_head.copy()
        h["ts"] = pd.to_datetime(h["ts"], utc=True)
        self.heads = h.sort_values(["ts", "feeder_id"]).reset_index(drop=True)
        s = substation.copy()
        s["ts"] = pd.to_datetime(s["ts"], utc=True)
        self.subs = s.sort_values(["ts", "substation_id"]).reset_index(drop=True)
        self.daily_load = daily_load
        self.model_f1 = model_f1
        self.clock = clock or ReplayClock()
        self.episodes = predicted_episodes(self.frame)
        self.meters = (self.frame.drop_duplicates("meter_id")
                       .set_index("meter_id")[["feeder_id", "substation_id"]].sort_index())
        self.feeders = sorted(self.meters["feeder_id"].unique())
        self._read: set = set()
        self._replay_cursor: Dict[str, int] = {}
        self._lock = threading.Lock()

    # ── time ─────────────────────────────────────────────────────────────────
    def now(self) -> pd.Timestamp:
        return self.day + pd.Timedelta(minutes=self.clock.minute())

    def _at(self, at: Optional[pd.Timestamp]) -> pd.Timestamp:
        return self.now() if at is None else pd.Timestamp(at)

    def _scope(self, df: pd.DataFrame, feeder_id: str) -> pd.DataFrame:
        return df if feeder_id in ("", "ALL", None) else df[df["feeder_id"] == feeder_id]

    def _confirmed(self, at: pd.Timestamp, feeder_id: str = "ALL") -> List[Dict[str, Any]]:
        iso = at.isoformat()
        eps = [e for e in self.episodes if e["confirmed_at"] <= iso]
        if feeder_id not in ("", "ALL", None):
            eps = [e for e in eps if self.meters.at[e["meter_id"], "feeder_id"] == feeder_id]
        return eps

    def _alert_view(self, e: Dict[str, Any], at: pd.Timestamp) -> Dict[str, Any]:
        return alert_view(e, self.meters.loc[e["meter_id"]], at.isoformat(), e["id"] in self._read)

    # ── endpoints ────────────────────────────────────────────────────────────
    def feeders_info(self) -> Dict[str, Any]:
        subs: Dict[str, List[str]] = {}
        for f in self.feeders:
            sid = str(self.meters[self.meters["feeder_id"] == f]["substation_id"].iloc[0])
            subs.setdefault(sid, []).append(f)
        return {"feeders": self.feeders, "substations": subs, "date": self.date}

    def dashboard(self, days: int = 0, feeder_id: str = "ALL", at: Optional[pd.Timestamp] = None) -> Dict[str, Any]:
        at = self._at(at)
        rows = self._scope(self.frame, feeder_id)
        now_rows = rows[rows["event_timestamp"] == at]
        live = now_rows[now_rows["voltage_V"].notna()]
        active = [e for e in self._confirmed(at, feeder_id) if e["end"] >= at.isoformat()]
        if days and days > 0:
            dl = self._scope(self.daily_load, feeder_id).groupby("day")["load_kW"].sum().sort_index()
            dl = dl[dl.index <= self.date].tail(days)
            labels, values = list(dl.index), [_r(v, 1) for v in dl.to_numpy()]
        else:
            window = rows[(rows["event_timestamp"] <= at) &
                          (rows["event_timestamp"] >= at - pd.Timedelta(minutes=TREND_MINUTES))]
            tr = window.groupby("event_timestamp")["derived_load_kW"].sum().sort_index()
            labels = [t.strftime("%H:%M") for t in tr.index]
            values = [_r(v, 1) for v in tr.to_numpy()]
        export_kwh = rows[(rows["event_timestamp"] <= at)]["derived_export_kW"].sum() / 60.0
        return {
            "total_load_kw": _r(now_rows["derived_load_kW"].sum(), 1),
            "avg_voltage_v": _r(live["voltage_V"].mean(), 1),
            "active_alerts": len(active),
            "unread_alerts": sum(1 for e in self._confirmed(at) if e["id"] not in self._read),
            "active_meters": int(len(live)),
            "total_meters": int(rows["meter_id"].nunique()),
            "export_kwh": _r(export_kwh, 1),
            "model_f1_pct": _r(self.model_f1 * 100, 2) if self.model_f1 is not None else None,
            "live_timestamp": at.strftime("%Y-%m-%d %H:%M UTC"),
            "trend_labels": labels, "trend_values": values,
            "substations": self._grid_snapshot(at, feeder_id),
        }

    def _grid_snapshot(self, at: pd.Timestamp, feeder_id: str = "ALL") -> List[Dict[str, Any]]:
        return grid_snapshot(self.heads[self.heads["ts"] == at], self.subs[self.subs["ts"] == at],
                             self.feeders_info()["substations"], feeder_id)

    def live(self, feeder_id: str = "ALL", meter_id: Optional[str] = None, switch_meter: bool = False,
             at: Optional[pd.Timestamp] = None) -> Dict[str, Any]:
        at = self._at(at)
        pool = list(self._scope(self.meters.reset_index(), feeder_id)["meter_id"])
        if not pool:
            raise KeyError(f"Unknown feeder {feeder_id!r}")
        if meter_id not in pool:
            meter_id = pool[0]
        elif switch_meter:
            meter_id = pool[(pool.index(meter_id) + 1) % len(pool)]
        g = self.frame[(self.frame["meter_id"] == meter_id) & (self.frame["event_timestamp"] <= at)
                       & (self.frame["event_timestamp"] >= at - pd.Timedelta(minutes=TREND_MINUTES))]
        cur = g[g["event_timestamp"] == at]
        r = cur.iloc[0] if len(cur) else (g.iloc[-1] if len(g) else None)
        m = self.meters.loc[meter_id]
        head = next((h for s in self._grid_snapshot(at) for h in s["feeders"] if h["feeder_id"] == m["feeder_id"]), None)
        pred = None
        if r is not None:
            pred = {"label": str(r["pred_label_25"]), "tier1": str(r["pred_label_tier1"]),
                    "confidence": _r(r.get("label_25_confidence"), 4),
                    "severity": severity_of(str(r["pred_label_tier1"])) if str(r["pred_label_tier1"]) != "NORMAL" else "OK"}
        return {
            "meter_id": meter_id, "feeder_id": m["feeder_id"], "substation_id": m["substation_id"],
            "timestamp": at.strftime("%H:%M"), "dataset_timestamp": at.strftime("%Y-%m-%d %H:%M UTC"),
            "voltage_V": _r(r["voltage_V"], 1) if r is not None else None,
            "neutral_current_A": _r(r["neutral_current_A"], 2) if r is not None else None,
            "frequency_Hz": _r(r["frequency_Hz"], 2) if r is not None else None,
            "active_power_kW": _r(r["derived_load_kW"], 2) if r is not None else None,
            "breaker_state": str(r["breaker_state"]) if r is not None else None,
            "chart_labels": [t.strftime("%H:%M") for t in g["event_timestamp"]],
            "chart_voltages": [_r(v, 1) for v in g["voltage_V"]],
            "prediction": pred, "feeder_head": head,
        }

    def alerts(self, severity: str = "ALL", at: Optional[pd.Timestamp] = None) -> Dict[str, Any]:
        at = self._at(at)
        eps = self._confirmed(at)
        views = [self._alert_view(e, at) for e in reversed(eps)]
        unread = sum(1 for v in views if not v["is_read"])
        if severity not in ("", "ALL", None):
            views = [v for v in views if v["severity"] == severity]
        return {"alerts": views[:200], "unread_count": unread, "total": len(eps),
                "timestamp": at.strftime("%Y-%m-%d %H:%M UTC")}

    def alert(self, alert_id: str) -> Dict[str, Any]:
        for e in self.episodes:
            if e["id"] == alert_id:
                return self._alert_view(e, self.now())
        raise KeyError(f"Unknown alert {alert_id!r}")

    def latest_alert(self, at: Optional[pd.Timestamp] = None) -> Optional[Dict[str, Any]]:
        at = self._at(at)
        eps = self._confirmed(at)
        return self._alert_view(eps[-1], at) if eps else None

    def mark_read(self, at: Optional[pd.Timestamp] = None) -> int:
        at = self._at(at)
        with self._lock:
            ids = {e["id"] for e in self._confirmed(at)}
            self._read |= ids
        return len(ids)

    def reports(self, at: Optional[pd.Timestamp] = None) -> Dict[str, Any]:
        at = self._at(at)
        return {"reports": [audit_row(self._alert_view(e, at)) for e in reversed(self._confirmed(at))]}

    def reports_csv(self, at: Optional[pd.Timestamp] = None) -> str:
        return audit_csv(self.reports(at)["reports"])

    def replay_classes(self) -> List[Dict[str, Any]]:
        counts: Dict[str, int] = {}
        for e in self.episodes:
            counts[e["pred_label_25"]] = counts.get(e["pred_label_25"], 0) + 1
        return [{"label": k, "count": v} for k, v in sorted(counts.items())]

    def replay_episode(self, label: str) -> Dict[str, Any]:
        """The next real episode of ``label`` on the replayed day, with its signal next to its feeder's median."""
        eps = [e for e in self.episodes if e["pred_label_25"] == label]
        if not eps:
            raise KeyError(f"No episode of {label!r} on {self.date}")
        with self._lock:
            i = self._replay_cursor.get(label, 0) % len(eps)
            self._replay_cursor[label] = i + 1
        e = eps[i]
        signal = SIGNAL_BY_TIER1.get(e["pred_label_tier1"], "voltage_V")
        lo = pd.Timestamp(e["start"]) - pd.Timedelta(minutes=10)
        hi = pd.Timestamp(e["end"]) + pd.Timedelta(minutes=10)
        feeder = self.meters.at[e["meter_id"], "feeder_id"]
        win = self.frame[(self.frame["event_timestamp"] >= lo) & (self.frame["event_timestamp"] <= hi)
                         & (self.frame["feeder_id"] == feeder)]
        mine = win[win["meter_id"] == e["meter_id"]].set_index("event_timestamp")[signal]
        others = win[win["meter_id"] != e["meter_id"]].groupby("event_timestamp")[signal].median()
        idx = mine.index
        return {
            "alert_id": e["id"], "meter_id": e["meter_id"], "feeder_id": feeder, "signal": signal,
            "start": e["start"], "end": e["end"], "report_time": e["confirmed_at"],
            "labels": [t.strftime("%H:%M") for t in idx],
            "anomaly_series": [_r(v, 2) for v in mine.to_numpy()],
            "normal_series": [_r(others.get(t), 2) for t in idx],
            "verdict": e["pred_label_25"], "tier1": e["pred_label_tier1"],
            "confidence": _pct(e["confidence"]) if e["confidence"] is not None else None,
            "episode_index": i + 1, "episode_count": len(eps),
            "rc_eligible": e["pred_label_25"] in SIX_FAMILY_LABELS,
        }

    # ── loading the real v5 day ──────────────────────────────────────────────
    @classmethod
    def load(cls, date: str = OPERATIONAL_DATE, speed: float = 30.0, start_minute: int = 6 * 60) -> "DayReplay":
        from src.data.loader import NeighborhoodDataLoader
        from src.models.xgboost_hybrid import HybridXGBoostDetector
        from src.rootcause.store import V5Store

        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache = CACHE_DIR / f"day_{date}.parquet"
        day = pd.Timestamp(date, tz="UTC")
        if cache.exists():
            frame = pd.read_parquet(cache)
        else:
            logger.info("Scoring the v5 operational day %s with the v5 detector (first run only) ...", date)
            det = HybridXGBoostDetector.load(PROJECT_ROOT / "models" / "hybrid_xgb_ewma_v5")
            loader = NeighborhoodDataLoader(processed_dir=V5_DIR / "processed")
            parts = []
            for split in ("test_temporal", "test_spatial"):
                df = loader.load_processed_split(split)
                ts = pd.to_datetime(df["event_timestamp"], utc=True)
                df = df.loc[(ts >= day) & (ts < day + pd.Timedelta(days=1))].reset_index(drop=True)
                preds = det.predict(df)
                keep = df[["meter_id", "event_timestamp", "feeder_id", "voltage_V", "frequency_Hz",
                           "neutral_current_A", "derived_load_kW", "derived_export_kW", "breaker_state"]].copy()
                keep["pred_label_25"] = preds["pred_label_25"].astype(str).to_numpy()
                keep["pred_label_tier1"] = preds["pred_label_tier1"].astype(str).to_numpy()
                keep["label_25_confidence"] = preds["label_25_confidence"].to_numpy() \
                    if "label_25_confidence" in preds else np.nan
                parts.append(keep)
            frame = pd.concat(parts, ignore_index=True)
            frame["event_timestamp"] = pd.to_datetime(frame["event_timestamp"], utc=True)
            frame["breaker_state"] = frame["breaker_state"].astype(str)
            frame.to_parquet(cache, index=False)
        reg = V5Store().registry
        frame["substation_id"] = frame["meter_id"].map(reg["substation_id"])

        def day_rows(name: str) -> pd.DataFrame:
            df = pd.read_parquet(V5_DIR / f"{name}.parquet")
            ts = pd.to_datetime(df["ts"], utc=True)
            return df.loc[(ts >= day) & (ts < day + pd.Timedelta(days=1))]

        daily = cls._daily_load()
        f1 = None
        res = PROJECT_ROOT / "reports" / "ewma_hybrid_results_v5.json"
        if res.exists():
            f1 = json.loads(res.read_text(encoding="utf-8"))["splits"]["test_spatial"]["tier2_macro_f1_present"]
        logger.info("Monitor ready: %d rows, %d meters on %s", len(frame), frame["meter_id"].nunique(), date)
        return cls(frame, day_rows("feeder_head"), day_rows("substation"), daily, f1, date=date,
                   clock=ReplayClock(start_minute=start_minute, speed=speed))

    @staticmethod
    def _daily_load() -> pd.DataFrame:
        """Mean feeder load per day across the 14 days (kW), from all processed splits."""
        cache = CACHE_DIR / "daily_load.parquet"
        if cache.exists():
            return pd.read_parquet(cache)
        parts = []
        for split in ("train", "val", "test_temporal", "test_spatial"):
            p = V5_DIR / "processed" / f"{split}.parquet"
            df = pd.read_parquet(p, columns=["meter_id", "event_timestamp", "feeder_id", "derived_load_kW"])
            df["day"] = pd.to_datetime(df["event_timestamp"], utc=True).dt.strftime("%Y-%m-%d")
            parts.append(df.groupby(["day", "feeder_id", "event_timestamp"])["derived_load_kW"].sum().reset_index())
        allp = pd.concat(parts, ignore_index=True)
        # Splits partition meters, so sum the parts per minute before averaging over the day.
        per_min = allp.groupby(["day", "feeder_id", "event_timestamp"])["derived_load_kW"].sum().reset_index()
        out = per_min.groupby(["day", "feeder_id"])["derived_load_kW"].mean().reset_index()
        out = out.rename(columns={"derived_load_kW": "load_kW"})
        out.to_parquet(cache, index=False)
        return out
