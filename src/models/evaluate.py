"""
EnergyMind Tunisia — Spatio-Temporal Evaluation Module
======================================================
Evaluates Tier-1 Macro-F1, present-class Tier-2 Macro-F1, per-class recall
for drift/bias/tamper/grid faults, NORMAL false-alarm rate (FAR), and
standalone CUSUM drift recall.
"""

from typing import Any, Dict, List
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

from src.models.cusum import DRIFT_BIAS_CLASSES

KEY_CLASSES_TO_REPORT: List[str] = [
    "meter_drift",
    "constant_bias",
    "energy_power_mismatch",
    "tamper_magnetic",
    "overvoltage",
    "undervoltage",
    "power_cut",
]


def evaluate_split(
    df_eval: pd.DataFrame,
    preds_df: pd.DataFrame,
    split_name: str,
) -> Dict[str, Any]:
    """
    Computes comprehensive classification and drift-detection metrics for a split.
    Handles 23/25 class coverage in 1-day temporal splits cleanly.
    """
    y_true_t1 = df_eval["label_tier1"].astype(str).to_numpy()
    y_pred_t1 = preds_df["pred_label_tier1"].astype(str).to_numpy()

    y_true_25 = df_eval["label_25"].astype(str).to_numpy()
    y_pred_25 = preds_df["pred_label_25"].astype(str).to_numpy()

    present_25 = sorted(np.unique(y_true_25).tolist())

    tier1_acc = float(accuracy_score(y_true_t1, y_pred_t1))
    tier1_macro_f1 = float(f1_score(y_true_t1, y_pred_t1, average="macro", zero_division=0))

    tier2_acc = float(accuracy_score(y_true_25, y_pred_25))
    tier2_macro_f1 = float(
        f1_score(y_true_25, y_pred_25, labels=present_25, average="macro", zero_division=0)
    )

    # False Alarm Rate on NORMAL
    normal_mask = y_true_t1 == "NORMAL"
    normal_far = float(np.mean(y_pred_t1[normal_mask] != "NORMAL")) if np.any(normal_mask) else 0.0

    # Per-class recall for key drift, tamper, and grid classes
    key_recalls: Dict[str, Any] = {}
    for cls in KEY_CLASSES_TO_REPORT:
        mask = y_true_25 == cls
        if not np.any(mask):
            key_recalls[cls] = None  # Absent in this split (e.g., overvoltage in val/test_temporal)
        else:
            key_recalls[cls] = float(np.mean(y_pred_25[mask] == cls))

    # Standalone monitor drift/bias recall & FAR (supports ewma_any_alert or cusum_any_alert)
    alert_col = "ewma_any_alert" if "ewma_any_alert" in preds_df.columns else "cusum_any_alert"
    mon_alert = preds_df[alert_col].to_numpy() == 1
    drift_mask = np.isin(y_true_25, list(DRIFT_BIAS_CLASSES))
    mon_drift_recall = float(np.mean(mon_alert[drift_mask])) if np.any(drift_mask) else 0.0
    mon_normal_far = float(np.mean(mon_alert[normal_mask])) if np.any(normal_mask) else 0.0

    return {
        "split": split_name,
        "rows": int(len(df_eval)),
        "present_classes_25": len(present_25),
        "tier1_accuracy": round(tier1_acc, 4),
        "tier1_macro_f1": round(tier1_macro_f1, 4),
        "tier2_accuracy": round(tier2_acc, 4),
        "tier2_macro_f1_present": round(tier2_macro_f1, 4),
        "normal_false_alarm_rate": round(normal_far, 4),
        "key_class_recalls": {
            k: (round(v, 4) if v is not None else "ABSENT_IN_SPLIT") for k, v in key_recalls.items()
        },
        "standalone_monitor": {
            "drift_bias_recall": round(mon_drift_recall, 4),
            "normal_false_alarm_rate": round(mon_normal_far, 4),
        },
    }
