"""
EnergyMind Tunisia — Episode-Level Evaluation
=============================================
Row-level scoring treats every 1-minute reading as an independent verdict. That
is the wrong unit of account for this domain, for two measurable reasons:

1.  **Intermittent evidence.** The MS212 tamper switches are modelled as
    imperfect sensors (``AntiTheftSensorModel``): a cover tamper raises
    ``top_cover_opened`` with probability ~0.80 *per minute*, re-rolled every
    minute, and cover tampers carry no electrical signature at all. The
    row-level Bayes ceiling for ``tamper_top_cover`` recall is therefore ~0.80,
    and the deployed model already sits at it. Measured over whole episodes,
    however, **100% of tamper episodes in the dataset contain at least one
    flagged minute**, so the information needed to catch every episode is
    present — row-level scoring simply discards it.

2.  **Ramping phenomena.** ``meter_drift`` ramps as
    ``1 + drift_rate * min(1, elapsed / 30)``, so the opening minutes of an
    episode are genuinely indistinguishable from NORMAL. Penalising the model
    for those rows measures the generator's ramp, not the detector.

Operators do not consume per-minute verdicts; they consume alerts. This module
scores what they actually care about: *did we raise the alert for this event,
and how many minutes late*, plus how many false alerts a meter produces per
day. It is evaluation only — it does not retrain or modify any detector.

An episode is a maximal run of consecutive rows sharing one ``meter_id`` and
one ground-truth ``label_25``. An episode counts as detected when the
confirmation rule (``k`` correct predictions within any trailing window of
``n`` rows) first holds; the detection delay is the elapsed wall-clock time
from the episode's first row to that confirmation.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

# Tier-1 group name used for all non-anomalous operating states.
NORMAL_TIER1 = "NORMAL"

# Default confirmation rule: 2 correct predictions within any trailing 5 rows.
DEFAULT_K = 2
DEFAULT_N = 5


def segment_episodes(
    meter_ids: Sequence[Any],
    labels: Sequence[Any],
) -> np.ndarray:
    """
    Assigns a contiguous integer episode id to each row.

    A new episode starts whenever the meter changes or the ground-truth label
    changes. Rows must already be ordered by (meter_id, event_timestamp).
    """
    m = np.asarray(meter_ids, dtype=object)
    lb = np.asarray(labels, dtype=object)
    if len(m) == 0:
        return np.zeros(0, dtype=np.int64)

    boundary = np.ones(len(m), dtype=bool)
    boundary[1:] = (m[1:] != m[:-1]) | (lb[1:] != lb[:-1])
    return np.cumsum(boundary) - 1


def first_confirmation_index(
    hits: np.ndarray,
    k: int = DEFAULT_K,
    n: int = DEFAULT_N,
) -> Optional[int]:
    """
    Index of the first row at which ``k`` of the trailing ``n`` rows are hits.

    Returns None when the rule never holds. With k=1 this reduces to "the first
    correct row"; larger k trades detection delay for false-alert suppression.
    """
    h = np.asarray(hits, dtype=bool)
    if h.size == 0 or k <= 0:
        return None
    if k > n:
        raise ValueError(f"k ({k}) cannot exceed n ({n})")

    cum = np.concatenate([[0], np.cumsum(h)])
    idx = np.arange(h.size)
    lo = np.maximum(0, idx - n + 1)
    window_hits = cum[idx + 1] - cum[lo]
    confirmed = window_hits >= k
    if not confirmed.any():
        return None
    return int(np.argmax(confirmed))


def _delays_minutes(ts: pd.Series, hit_idx: int) -> float:
    """Wall-clock minutes from an episode's first row to the confirmed row."""
    return float((ts.iloc[hit_idx] - ts.iloc[0]).total_seconds() / 60.0)


def evaluate_episodes(
    df_eval: pd.DataFrame,
    preds_df: pd.DataFrame,
    split_name: str,
    k: int = DEFAULT_K,
    n: int = DEFAULT_N,
) -> Dict[str, Any]:
    """
    Scores a split at episode level and returns per-class and aggregate metrics.

    ``df_eval`` must carry ``meter_id``, ``event_timestamp``, ``label_25`` and
    ``label_tier1``; ``preds_df`` must carry ``pred_label_25`` and
    ``pred_label_tier1``, aligned row-for-row with ``df_eval``.

    Reported per anomaly class:
      * ``row_recall``        — the conventional row-level number, for contrast
      * ``episode_recall``    — fraction of episodes confirmed at class level
      * ``episode_recall_tier1`` — fraction confirmed at Tier-1 group level
      * ``median_delay_min`` / ``p95_delay_min`` — detection latency

    Reported overall:
      * ``false_alert_episodes`` and ``false_alerts_per_meter_day`` on rows whose
        ground truth is NORMAL, using the same confirmation rule
    """
    required_eval = {"meter_id", "event_timestamp", "label_25", "label_tier1"}
    missing = required_eval - set(df_eval.columns)
    if missing:
        raise KeyError(f"df_eval missing required columns: {sorted(missing)}")
    required_pred = {"pred_label_25", "pred_label_tier1"}
    missing = required_pred - set(preds_df.columns)
    if missing:
        raise KeyError(f"preds_df missing required columns: {sorted(missing)}")
    if len(df_eval) != len(preds_df):
        raise ValueError(
            f"df_eval ({len(df_eval)}) and preds_df ({len(preds_df)}) must align row-for-row"
        )

    work = pd.DataFrame(
        {
            "meter_id": df_eval["meter_id"].to_numpy(),
            "event_timestamp": pd.to_datetime(df_eval["event_timestamp"].to_numpy(), utc=True),
            "label_25": df_eval["label_25"].astype(str).to_numpy(),
            "label_tier1": df_eval["label_tier1"].astype(str).to_numpy(),
            "pred_label_25": preds_df["pred_label_25"].astype(str).to_numpy(),
            "pred_label_tier1": preds_df["pred_label_tier1"].astype(str).to_numpy(),
        }
    )
    # Episode segmentation requires chronological order within each meter.
    work = work.sort_values(["meter_id", "event_timestamp"], kind="mergesort").reset_index(drop=True)
    work["episode"] = segment_episodes(work["meter_id"], work["label_25"])

    per_class: Dict[str, Dict[str, Any]] = {}
    anomaly = work[work["label_tier1"] != NORMAL_TIER1]

    for cls, cls_rows in anomaly.groupby("label_25", sort=True):
        delays: List[float] = []
        detected = 0
        detected_t1 = 0
        episodes = 0
        for _, ep in cls_rows.groupby("episode", sort=True):
            episodes += 1
            hit_25 = (ep["pred_label_25"] == cls).to_numpy()
            idx = first_confirmation_index(hit_25, k=k, n=n)
            if idx is not None:
                detected += 1
                delays.append(_delays_minutes(ep["event_timestamp"], idx))

            true_t1 = ep["label_tier1"].iloc[0]
            hit_t1 = (ep["pred_label_tier1"] == true_t1).to_numpy()
            if first_confirmation_index(hit_t1, k=k, n=n) is not None:
                detected_t1 += 1

        per_class[str(cls)] = {
            "episodes_total": episodes,
            "episodes_detected": detected,
            "episode_recall": round(detected / episodes, 4) if episodes else 0.0,
            "episode_recall_tier1": round(detected_t1 / episodes, 4) if episodes else 0.0,
            "row_recall": round(float((cls_rows["pred_label_25"] == cls).mean()), 4),
            "median_delay_min": round(float(np.median(delays)), 2) if delays else None,
            "p95_delay_min": round(float(np.percentile(delays, 95)), 2) if delays else None,
        }

    # ── False alerts on genuinely NORMAL stretches ───────────────────────────
    normal = work[work["label_tier1"] == NORMAL_TIER1].copy()
    false_alert_episodes = 0
    normal_rows = int(len(normal))
    if normal_rows:
        # Re-segment NORMAL rows into contiguous per-meter runs: consecutive
        # normal minutes form one stretch even across different normal subclasses.
        nm = normal["meter_id"].to_numpy(dtype=object)
        ts = normal["event_timestamp"].to_numpy()
        gap = np.ones(len(normal), dtype=bool)
        if len(normal) > 1:
            same_meter = nm[1:] == nm[:-1]
            contiguous = (ts[1:] - ts[:-1]) == np.timedelta64(1, "m")
            gap[1:] = ~(same_meter & contiguous)
        normal["stretch"] = np.cumsum(gap) - 1

        for _, st in normal.groupby("stretch", sort=False):
            alarm = (st["pred_label_tier1"] != NORMAL_TIER1).to_numpy()
            if alarm.size == 0:
                continue
            cum = np.concatenate([[0], np.cumsum(alarm)])
            idx = np.arange(alarm.size)
            lo = np.maximum(0, idx - n + 1)
            confirmed = (cum[idx + 1] - cum[lo]) >= k
            if not confirmed.any():
                continue
            # Count distinct alert events: rising edges of the confirmed signal.
            rising = np.concatenate([[confirmed[0]], confirmed[1:] & ~confirmed[:-1]])
            false_alert_episodes += int(rising.sum())

    meter_days = normal_rows / 1440.0
    recalls = [v["episode_recall"] for v in per_class.values()]
    row_recalls = [v["row_recall"] for v in per_class.values()]

    return {
        "split": split_name,
        "confirmation_rule": {"k": k, "n": n},
        "rows": int(len(work)),
        "anomaly_episodes_total": int(sum(v["episodes_total"] for v in per_class.values())),
        "macro_episode_recall": round(float(np.mean(recalls)), 4) if recalls else 0.0,
        "macro_row_recall": round(float(np.mean(row_recalls)), 4) if row_recalls else 0.0,
        "false_alert_episodes": false_alert_episodes,
        "false_alerts_per_meter_day": round(false_alert_episodes / meter_days, 4) if meter_days else 0.0,
        "per_class": per_class,
    }
