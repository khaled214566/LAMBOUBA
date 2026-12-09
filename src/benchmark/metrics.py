"""
Scoring for the benchmark.

* ``hierarchical_predictions`` turns any 25-class probability matrix into the
  same Tier-1 / Tier-2 decision the deployed detector makes (sum class
  probabilities per group, pick the best group, then the best class inside it).
* ``score_split`` reuses the project's own row-level, episode-level and
  calibration metrics, so every number is comparable with PROJECT_STATUS.md.
* ``meter_bootstrap`` gives cluster-bootstrap confidence intervals (resampling
  whole meters, because rows of one meter are not independent) for macro-F1
  and for the paired difference against the reference model.
* ``binary_detection`` scores "is anything wrong?" so supervised and
  unsupervised detectors can be compared on one footing.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from src.benchmark.data import NORMAL_TIER1, tier1_of
from src.models.episode_eval import evaluate_episodes, first_confirmation_index, segment_episodes
from src.models.evaluate import evaluate_split
from src.models.generate_charts import compute_per_class_df
from src.models.train_hybrid_kalman_ewma import compute_ece

HARD_CLASSES = [
    "meter_drift",
    "constant_bias",
    "tamper_top_cover",
    "tamper_terminal_cover",
    "normal_export_q2",
    "normal_export_q3",
    "energy_power_mismatch",
    "neutral_disturbance",
]


def apply_temperature(probs: np.ndarray, temperature: float) -> np.ndarray:
    if abs(temperature - 1.0) < 1e-6:
        return probs
    logits = np.log(np.clip(probs, 1e-12, 1.0)) / float(temperature)
    logits -= logits.max(axis=1, keepdims=True)
    e = np.exp(logits)
    return e / e.sum(axis=1, keepdims=True)


def fit_temperature(probs_val: np.ndarray, y_val: np.ndarray) -> float:
    """Scalar temperature minimising validation NLL (coarse then fine grid)."""
    rows = np.arange(len(y_val))

    def nll(t: float) -> float:
        p = apply_temperature(probs_val, t)
        return float(-np.mean(np.log(np.clip(p[rows, y_val], 1e-12, 1.0))))

    grid = np.linspace(0.5, 4.0, 36)
    best = min(grid, key=nll)
    fine = np.linspace(max(0.3, best - 0.1), best + 0.1, 21)
    return float(min(fine, key=nll))


def hierarchical_predictions(probs: np.ndarray, classes: Sequence[str], ewma_alert: Optional[np.ndarray] = None) -> pd.DataFrame:
    classes = np.asarray(classes, dtype=object)
    t1_of_class = tier1_of(classes)
    groups = sorted(set(t1_of_class.tolist()))
    t1_probs = np.stack([probs[:, t1_of_class == g].sum(axis=1) for g in groups], axis=1)
    best_g = t1_probs.argmax(axis=1)
    pred_t1 = np.asarray(groups, dtype=object)[best_g]
    t1_conf = t1_probs[np.arange(len(probs)), best_g]

    masked = np.where(t1_of_class[None, :] == pred_t1[:, None], probs, -1.0)
    best_c = masked.argmax(axis=1)
    out = pd.DataFrame(
        {
            "pred_label_tier1": pred_t1,
            "pred_label_25": classes[best_c],
            "tier1_confidence": t1_conf,
            "label_25_confidence": probs[np.arange(len(probs)), best_c],
            "p_normal": t1_probs[:, groups.index(NORMAL_TIER1)] if NORMAL_TIER1 in groups else np.zeros(len(probs)),
        }
    )
    out["ewma_any_alert"] = ewma_alert if ewma_alert is not None else 0
    return out


def score_split(meta: pd.DataFrame, preds: pd.DataFrame, split_name: str, calibrated: bool = True) -> Dict[str, Any]:
    """Row-level + episode-level + calibration metrics using the project's code."""
    preds = preds.reset_index(drop=True)
    meta = meta.reset_index(drop=True)
    row = evaluate_split(meta, preds, split_name)
    row.pop("standalone_monitor", None)  # identical for every model (deployed EWMA)
    per_class = compute_per_class_df(meta, preds, split_name)
    ep = evaluate_episodes(meta, preds, split_name)
    row["ece_tier1"] = (
        compute_ece(
            meta["label_tier1"].astype(str).to_numpy(),
            preds["pred_label_tier1"].astype(str).to_numpy(),
            preds["tier1_confidence"].to_numpy(),
        )
        if calibrated
        else None
    )
    row["per_class_f1"] = {r["scenario"]: r[f"{split_name}_f1_pct"] for r in per_class.to_dict("records")}
    row["per_class_recall"] = {r["scenario"]: r[f"{split_name}_recall_pct"] for r in per_class.to_dict("records")}
    row["per_class_precision"] = {r["scenario"]: r[f"{split_name}_precision_pct"] for r in per_class.to_dict("records")}
    row["episodes"] = {
        "macro_episode_recall": ep["macro_episode_recall"],
        "false_alerts_per_meter_day": ep["false_alerts_per_meter_day"],
        "anomaly_episodes_total": ep["anomaly_episodes_total"],
        "per_class": {
            c: {k: v[k] for k in ("episode_recall", "median_delay_min", "p95_delay_min")}
            for c, v in ep["per_class"].items()
        },
    }
    return row


# ── Cluster bootstrap over meters ─────────────────────────────────────────────


def _per_meter_confusion(meter_ids: np.ndarray, y_true: np.ndarray, y_pred: np.ndarray, k: int) -> np.ndarray:
    _, m_idx = np.unique(meter_ids, return_inverse=True)
    n_m = int(m_idx.max()) + 1
    cm = np.zeros((n_m, k, k), dtype=np.int64)
    np.add.at(cm, (m_idx, y_true, y_pred), 1)
    return cm


def _macro_f1_from_cm(cm: np.ndarray) -> np.ndarray:
    """cm: (B, k, k) → (B,) macro-F1 over classes present in each resample."""
    tp = np.diagonal(cm, axis1=1, axis2=2).astype(np.float64)
    support = cm.sum(axis=2)
    predicted = cm.sum(axis=1)
    denom = support + predicted
    f1 = np.where(denom > 0, 2 * tp / np.maximum(denom, 1), 0.0)
    present = support > 0
    return (f1 * present).sum(axis=1) / np.maximum(present.sum(axis=1), 1)


def meter_bootstrap(
    meter_ids: np.ndarray,
    y_true: np.ndarray,
    preds: Dict[str, np.ndarray],
    n_classes: int,
    reference: Optional[str],
    n_boot: int = 1000,
    seed: int = 7,
) -> Dict[str, Dict[str, float]]:
    """
    95% percentile CIs for Tier-2 macro-F1 per model and, when ``reference`` is
    given, for the paired difference (model − reference). The same meter
    resamples are used for every model, so differences are paired.
    """
    rng = np.random.default_rng(seed)
    cms = {name: _per_meter_confusion(meter_ids, y_true, p, n_classes) for name, p in preds.items()}
    n_m = next(iter(cms.values())).shape[0]
    weights = rng.multinomial(n_m, np.full(n_m, 1.0 / n_m), size=n_boot)  # (B, M)

    samples = {name: _macro_f1_from_cm(np.tensordot(weights, cm, axes=(1, 0))) for name, cm in cms.items()}
    out: Dict[str, Dict[str, float]] = {}
    for name, s in samples.items():
        point = float(_macro_f1_from_cm(cms[name].sum(axis=0, keepdims=True))[0])
        res = {"macro_f1": round(point, 4), "ci_low": round(float(np.percentile(s, 2.5)), 4), "ci_high": round(float(np.percentile(s, 97.5)), 4)}
        if reference is not None and reference in samples and name != reference:
            d = s - samples[reference]
            res.update(
                {
                    "delta_vs_ref": round(point - float(_macro_f1_from_cm(cms[reference].sum(axis=0, keepdims=True))[0]), 4),
                    "delta_ci_low": round(float(np.percentile(d, 2.5)), 4),
                    "delta_ci_high": round(float(np.percentile(d, 97.5)), 4),
                    "p_better": round(float(np.mean(d > 0)), 3),
                }
            )
        out[name] = res
    return out


# ── Binary detection (anything wrong?) ────────────────────────────────────────


def threshold_for_far(scores_normal: np.ndarray, target_far: float) -> float:
    """Score threshold whose false-alarm rate on NORMAL rows equals ``target_far``."""
    return float(np.quantile(scores_normal, 1.0 - target_far))


def binary_detection(
    meta: pd.DataFrame,
    score: np.ndarray,
    flag: np.ndarray,
    k: int = 2,
    n: int = 5,
) -> Dict[str, Any]:
    """
    Row AUROC, row recall / FAR, and episode recall with the operator rule
    (an episode counts when ``k`` of ``n`` consecutive rows are flagged).
    Also reports recall per Tier-1 group so one can see *what* a detector finds.
    """
    t1 = meta["label_tier1"].astype(str).to_numpy()
    is_anom = t1 != NORMAL_TIER1
    flag = np.asarray(flag, dtype=bool)
    score = np.nan_to_num(np.asarray(score, dtype=np.float64), nan=0.0)

    episodes = segment_episodes(meta["meter_id"].to_numpy(), meta["label_25"].astype(str).to_numpy())
    anom_eps = np.unique(episodes[is_anom])
    starts = np.searchsorted(episodes, anom_eps, side="left")
    ends = np.searchsorted(episodes, anom_eps, side="right")
    detected = np.array([first_confirmation_index(flag[s:e], k=k, n=n) is not None for s, e in zip(starts, ends)])
    ep_group = t1[starts]

    per_group = {}
    for g in sorted(set(t1[is_anom].tolist())):
        gm = is_anom & (t1 == g)
        per_group[g] = {
            "row_recall": round(float(flag[gm].mean()), 4),
            "episode_recall": round(float(detected[ep_group == g].mean()), 4),
        }

    return {
        "auroc": round(float(roc_auc_score(is_anom, score)), 4) if 0 < is_anom.sum() < len(is_anom) else None,
        "row_recall": round(float(flag[is_anom].mean()), 4),
        "row_far": round(float(flag[~is_anom].mean()), 4),
        "episode_recall": round(float(detected.mean()), 4) if len(detected) else None,
        "per_group": per_group,
    }
