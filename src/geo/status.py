"""
EnergyMind Tunisia — Operational Status for the Map
===================================================
Joins detector output to the geographic layers so the interface shows real
detections rather than decoration.

Everything here comes from a trained detector's own predictions on held-out
data: the classification, its Tier-1 group, and the model's own confidence.
Nothing is invented — if a field is unavailable it is omitted rather than
filled in.

One operational day is exported so that all 50 meters appear on a common
timeline: ``test_temporal`` supplies the 40 training meters for 2026-11-19 and
``test_spatial`` supplies the 10 held-out meters for the same date. The
held-out meters are flagged ``unseen_in_training`` because the model's accuracy
on them is materially lower, and an operator should know which readings come
from a meter the model has never been fitted to.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from src.data.config import TIER1_TARGET_MAP
from src.models.episode_eval import first_confirmation_index, segment_episodes

logger = logging.getLogger(__name__)

# The operational day exported for the map.
OPERATIONAL_DATE = "2026-11-19"

# Severity ranking for the map's colour encoding. Only applied when the
# detector's own Tier-1 output justifies it.
TIER1_SEVERITY: Dict[str, str] = {
    "NORMAL": "healthy",
    "DATA_QUALITY_ISSUE": "unknown",
    "EQUIPMENT_FAULT": "warning",
    "GENUINE_GRID_EVENT": "warning",
    "FALSIFICATION_ATTACK": "critical",
}
SEVERITY_ORDER = {"healthy": 0, "unknown": 1, "warning": 2, "critical": 3}


def _confidence_cols(preds: pd.DataFrame) -> Dict[str, Optional[str]]:
    return {
        "tier1": "tier1_confidence" if "tier1_confidence" in preds.columns else None,
        "label25": "label_25_confidence" if "label_25_confidence" in preds.columns else None,
    }


def build_frame(
    df_eval: pd.DataFrame,
    preds: pd.DataFrame,
    unseen_in_training: bool,
) -> pd.DataFrame:
    """Narrow, sorted frame combining ground truth and prediction for one split."""
    conf = _confidence_cols(preds)
    out = pd.DataFrame({
        "meter_id": df_eval["meter_id"].to_numpy(),
        "event_timestamp": pd.to_datetime(df_eval["event_timestamp"].to_numpy(), utc=True),
        "label_25": df_eval["label_25"].astype(str).to_numpy(),
        "label_tier1": df_eval["label_tier1"].astype(str).to_numpy(),
        "pred_label_25": preds["pred_label_25"].astype(str).to_numpy(),
        "pred_label_tier1": preds["pred_label_tier1"].astype(str).to_numpy(),
        "unseen_in_training": unseen_in_training,
    })
    out["tier1_confidence"] = (
        preds[conf["tier1"]].to_numpy() if conf["tier1"] else np.nan
    )
    out["label_25_confidence"] = (
        preds[conf["label25"]].to_numpy() if conf["label25"] else np.nan
    )
    return out.sort_values(["meter_id", "event_timestamp"], kind="mergesort").reset_index(drop=True)


def restrict_to_day(df: pd.DataFrame, date: str = OPERATIONAL_DATE) -> pd.DataFrame:
    day = pd.Timestamp(date, tz="UTC")
    mask = (df["event_timestamp"] >= day) & (df["event_timestamp"] < day + pd.Timedelta(days=1))
    return df.loc[mask].reset_index(drop=True)


def detected_episodes(
    df: pd.DataFrame,
    k: int = 2,
    n: int = 5,
) -> List[Dict[str, Any]]:
    """
    Anomaly episodes with the detector's verdict on each.

    An episode is a run of consecutive minutes on one meter sharing one
    ground-truth class. ``detected`` applies the same k-of-n confirmation rule
    the evaluation harness uses, so what the map shows and what the metrics
    report are the same thing.
    """
    work = df.copy()
    work["episode"] = segment_episodes(work["meter_id"], work["label_25"])

    episodes: List[Dict[str, Any]] = []
    for _, ep in work.groupby("episode", sort=True):
        true_25 = ep["label_25"].iloc[0]
        true_t1 = ep["label_tier1"].iloc[0]
        if true_t1 == "NORMAL":
            continue

        hits = (ep["pred_label_25"] == true_25).to_numpy()
        idx = first_confirmation_index(hits, k=k, n=n)
        detected = idx is not None
        delay = (
            float((ep["event_timestamp"].iloc[idx] - ep["event_timestamp"].iloc[0]).total_seconds() / 60.0)
            if detected else None
        )

        # The detector's modal verdict over the episode, with its mean
        # confidence for that verdict only.
        modal = ep["pred_label_25"].mode()
        pred_25 = str(modal.iloc[0]) if len(modal) else str(ep["pred_label_25"].iloc[0])
        pred_t1 = TIER1_TARGET_MAP.get(pred_25, "NORMAL")
        same = ep["pred_label_25"] == pred_25
        conf = ep.loc[same, "label_25_confidence"]
        mean_conf = float(conf.mean()) if conf.notna().any() else None

        episodes.append({
            "meter_id": str(ep["meter_id"].iloc[0]),
            "start": ep["event_timestamp"].iloc[0].isoformat(),
            "end": ep["event_timestamp"].iloc[-1].isoformat(),
            "duration_min": int(len(ep)),
            "true_label_25": true_25,
            "true_label_tier1": true_t1,
            "pred_label_25": pred_25,
            "pred_label_tier1": pred_t1,
            "confidence": round(mean_conf, 4) if mean_conf is not None else None,
            "detected": detected,
            "detection_delay_min": delay,
            "severity": TIER1_SEVERITY.get(pred_t1, "unknown"),
            "unseen_in_training": bool(ep["unseen_in_training"].iloc[0]),
            "review_status": "pending" if detected else "missed",
        })

    episodes.sort(key=lambda e: (e["start"], e["meter_id"]))
    return episodes


def meter_status(df: pd.DataFrame, episodes: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Per-meter rollup for the map's colour encoding and inspector panel."""
    by_meter: Dict[str, Dict[str, Any]] = {}

    for meter_id, g in df.groupby("meter_id", sort=True):
        last = g.iloc[-1]
        pred_t1 = str(last["pred_label_tier1"])
        counts = g["pred_label_tier1"].value_counts().to_dict()
        by_meter[str(meter_id)] = {
            "meter_id": str(meter_id),
            "latest_timestamp": last["event_timestamp"].isoformat(),
            "latest_pred_label_25": str(last["pred_label_25"]),
            "latest_pred_label_tier1": pred_t1,
            "latest_confidence": (
                round(float(last["tier1_confidence"]), 4)
                if pd.notna(last["tier1_confidence"]) else None
            ),
            "severity": TIER1_SEVERITY.get(pred_t1, "unknown"),
            "rows": int(len(g)),
            "pred_tier1_counts": {str(k): int(v) for k, v in counts.items()},
            "unseen_in_training": bool(last["unseen_in_training"]),
            "anomaly_minutes": int((g["pred_label_tier1"] != "NORMAL").sum()),
        }

    # Worst episode severity seen during the day drives the day-level badge.
    for ep in episodes:
        m = by_meter.get(ep["meter_id"])
        if m is None:
            continue
        worst = m.setdefault("worst_severity", "healthy")
        if SEVERITY_ORDER.get(ep["severity"], 0) > SEVERITY_ORDER.get(worst, 0):
            m["worst_severity"] = ep["severity"]
        m["episode_count"] = m.get("episode_count", 0) + 1

    for m in by_meter.values():
        m.setdefault("worst_severity", "healthy")
        m.setdefault("episode_count", 0)

    return by_meter


def timeline(df: pd.DataFrame, bucket_minutes: int = 30) -> List[Dict[str, Any]]:
    """Neighborhood-wide predicted Tier-1 counts per time bucket."""
    work = df.copy()
    work["bucket"] = work["event_timestamp"].dt.floor(f"{bucket_minutes}min")
    out: List[Dict[str, Any]] = []
    for bucket, g in work.groupby("bucket", sort=True):
        counts = g["pred_label_tier1"].value_counts().to_dict()
        out.append({
            "t": bucket.isoformat(),
            "total": int(len(g)),
            "counts": {str(k): int(v) for k, v in counts.items()},
            "anomalous": int((g["pred_label_tier1"] != "NORMAL").sum()),
        })
    return out
