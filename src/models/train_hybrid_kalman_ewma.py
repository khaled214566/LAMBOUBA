"""
EnergyMind Tunisia — Experimental Training & Controlled Comparison Pipeline
=========================================================================
Trains and evaluates:
  - Experiment B: CausalEWMAMonitor + 25-class XGBoost (models/hybrid_xgb_ewma/)
  - Experiment C: KalmanEWMADetector + 25-class XGBoost (models/hybrid_xgb_kalman_ewma/)
And performs an apples-to-apples comparison against:
  - Experiment A: Existing CausalCUSUM + XGBoost baseline (models/hybrid_xgb_cusum/)

Preserves the exact classification design (25 classes, TIER1_TARGET_MAP,
weight_alpha=0.5, identical XGBoost hyperparameters, val temperature scaling)
and records classification, episode-level monitoring, and compute metrics.
"""

import json
import logging
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import LabelEncoder
from sklearn.utils.class_weight import compute_sample_weight
import xgboost as xgb

from src.data.config import MODELS_DIR, TIER1_TARGET_MAP
from src.data.loader import NeighborhoodDataLoader
from src.models.cusum import DRIFT_BIAS_CLASSES
from src.models.evaluate import evaluate_split
from src.models.ewma_monitor import CausalEWMAMonitor
from src.models.kalman_ewma import KalmanEWMADetector
from src.models.xgboost_hybrid import CATEGORICAL_COLS, HybridXGBoostDetector, NON_FEATURE_COLS

logger = logging.getLogger(__name__)

EXTENDED_NON_FEATURE_COLS = set(NON_FEATURE_COLS) | {
    "ewma_any_alert",
    "kalman_ewma_any_alert",
}


class ExperimentalHybridDetector:
    """
    Generic hybrid wrapper pairing any causal monitor (CausalEWMAMonitor or
    KalmanEWMADetector) with the exact 25-class hierarchical XGBoost architecture.
    """

    def __init__(
        self,
        monitor: Any,
        alert_col: str,
        weight_alpha: float = 0.5,
        n_estimators: int = 300,
        max_depth: int = 6,
        learning_rate: float = 0.08,
        random_state: int = 42,
    ):
        self.monitor = monitor
        self.alert_col = alert_col
        self.weight_alpha = float(weight_alpha)
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.learning_rate = learning_rate
        self.random_state = random_state

        self.label_encoder = LabelEncoder()
        self.feature_cols_: List[str] = []
        self.categorical_vocab_: Dict[str, List[str]] = {}
        self.tier1_classes_: List[str] = sorted(list(set(TIER1_TARGET_MAP.values())))
        self.model: Optional[xgb.XGBClassifier] = None
        self.temperature_: float = 1.0

    def _prepare_features(self, df_mon: pd.DataFrame, fit_schema: bool = False) -> pd.DataFrame:
        work = df_mon.copy()
        work["is_missing_telemetry"] = work["voltage_V"].isna().astype(np.int8)

        if fit_schema:
            self.feature_cols_ = [c for c in work.columns if c not in EXTENDED_NON_FEATURE_COLS]
            self.categorical_vocab_ = {}
            for col in CATEGORICAL_COLS:
                if col in self.feature_cols_:
                    cats = sorted(work[col].dropna().astype(str).unique().tolist())
                    self.categorical_vocab_[col] = cats

        X = work[self.feature_cols_].copy()
        for col, cats in self.categorical_vocab_.items():
            if col in X.columns:
                s = X[col].astype(str)
                X[col] = pd.Categorical(s.where(s.isin(cats)), categories=cats)
        return X

    def fit(
        self,
        df_train: pd.DataFrame,
        df_val: pd.DataFrame,
        early_stopping_rounds: int = 30,
    ) -> "ExperimentalHybridDetector":
        self.monitor.fit(df_train)
        if hasattr(self.monitor, "tune_parameters"):
            tune_res = self.monitor.tune_parameters(df_val, max_normal_far=0.02)
            logger.info(f"  Validation monitor tuning: {tune_res}")

        train_mon = self.monitor.transform(df_train)
        X_train = self._prepare_features(train_mon, fit_schema=True)
        y_train = self.label_encoder.fit_transform(df_train["label_25"].astype(str).to_numpy())
        n_classes = len(self.label_encoder.classes_)

        raw_weights = compute_sample_weight("balanced", y_train)
        sample_weights = np.power(raw_weights, self.weight_alpha)

        val_mon = self.monitor.transform(df_val)
        X_val = self._prepare_features(val_mon, fit_schema=False)
        y_val = self.label_encoder.transform(df_val["label_25"].astype(str).to_numpy())

        self.model = xgb.XGBClassifier(
            objective="multi:softprob",
            num_class=n_classes,
            n_estimators=self.n_estimators,
            max_depth=self.max_depth,
            learning_rate=self.learning_rate,
            subsample=0.8,
            colsample_bytree=0.8,
            tree_method="hist",
            enable_categorical=True,
            eval_metric="mlogloss",
            early_stopping_rounds=early_stopping_rounds,
            random_state=self.random_state,
            n_jobs=-1,
        )
        self.model.fit(
            X_train,
            y_train,
            sample_weight=sample_weights,
            eval_set=[(X_val, y_val)],
            verbose=False,
        )

        raw_val_probs = self.model.predict_proba(X_val)
        self.temperature_ = HybridXGBoostDetector._fit_temperature(raw_val_probs, y_val)
        return self

    def predict_with_timing(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, float]]:
        t0 = time.perf_counter()
        df_mon = self.monitor.transform(df)
        t_mon = time.perf_counter() - t0

        t1 = time.perf_counter()
        X = self._prepare_features(df_mon, fit_schema=False)
        probs_25 = HybridXGBoostDetector._apply_temperature(
            self.model.predict_proba(X), self.temperature_
        )
        t_xgb = time.perf_counter() - t1

        classes_25 = self.label_encoder.classes_
        tier1_probs = np.zeros((len(df), len(self.tier1_classes_)), dtype=np.float64)
        tier1_idx_map = {t: i for i, t in enumerate(self.tier1_classes_)}
        for j, cls_name in enumerate(classes_25):
            t1_name = TIER1_TARGET_MAP.get(cls_name, "UNKNOWN")
            if t1_name in tier1_idx_map:
                tier1_probs[:, tier1_idx_map[t1_name]] += probs_25[:, j]

        t1_best_idx = np.argmax(tier1_probs, axis=1)
        pred_tier1 = np.array([self.tier1_classes_[i] for i in t1_best_idx])
        tier1_conf = tier1_probs[np.arange(len(df)), t1_best_idx]

        pred_25 = np.empty(len(df), dtype=object)
        conf_25 = np.zeros(len(df), dtype=np.float64)
        for t1_name in self.tier1_classes_:
            row_mask = pred_tier1 == t1_name
            if not np.any(row_mask):
                continue
            col_indices = [j for j, c in enumerate(classes_25) if TIER1_TARGET_MAP.get(c) == t1_name]
            sub_probs = probs_25[row_mask][:, col_indices]
            best_sub_idx = np.argmax(sub_probs, axis=1)
            pred_25[row_mask] = [classes_25[col_indices[k]] for k in best_sub_idx]
            conf_25[row_mask] = sub_probs[np.arange(len(best_sub_idx)), best_sub_idx]

        preds_df = pd.DataFrame(
            {
                "pred_label_tier1": pred_tier1,
                "pred_label_25": pred_25,
                "tier1_confidence": tier1_conf,
                "label_25_confidence": conf_25,
                "cusum_any_alert": df_mon[self.alert_col].to_numpy(dtype=np.int64),
            },
            index=df.index,
        )
        timing = {
            "monitor_ms_per_1k": round((t_mon / max(len(df), 1)) * 1000.0 * 1000.0, 3),
            "xgb_ms_per_1k": round((t_xgb / max(len(df), 1)) * 1000.0 * 1000.0, 3),
            "total_inference_s": round(t_mon + t_xgb, 3),
        }
        return preds_df, df_mon, timing

    def save(self, dir_path: Path) -> Path:
        out_dir = Path(dir_path)
        out_dir.mkdir(parents=True, exist_ok=True)
        self.model.save_model(out_dir / "xgb_model.json")
        state = {
            "monitor": self.monitor,
            "alert_col": self.alert_col,
            "weight_alpha": self.weight_alpha,
            "feature_cols_": self.feature_cols_,
            "categorical_vocab_": self.categorical_vocab_,
            "label_encoder": self.label_encoder,
            "tier1_classes_": self.tier1_classes_,
            "temperature_": self.temperature_,
        }
        joblib.dump(state, out_dir / "detector_state.joblib")
        return out_dir

    @classmethod
    def load(cls, dir_path: Path) -> "ExperimentalHybridDetector":
        """
        Restores a detector saved by :meth:`save`.

        The monitor instance is pickled whole, so the restored detector carries
        the same fitted baselines and tuned alert threshold as the run that
        produced it.
        """
        in_dir = Path(dir_path)
        state = joblib.load(in_dir / "detector_state.joblib")
        obj = cls(
            monitor=state["monitor"],
            alert_col=state["alert_col"],
            weight_alpha=state["weight_alpha"],
        )
        obj.feature_cols_ = state["feature_cols_"]
        obj.categorical_vocab_ = state["categorical_vocab_"]
        obj.label_encoder = state["label_encoder"]
        obj.tier1_classes_ = state["tier1_classes_"]
        obj.temperature_ = float(state.get("temperature_", 1.0))

        obj.model = xgb.XGBClassifier()
        obj.model.load_model(in_dir / "xgb_model.json")
        return obj


def compute_ece(y_true_t1: np.ndarray, y_pred_t1: np.ndarray, conf_t1: np.ndarray, n_bins: int = 10) -> float:
    corr = (y_true_t1 == y_pred_t1).astype(np.float64)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for b0, b1 in zip(bins[:-1], bins[1:]):
        m = (conf_t1 >= b0) & (conf_t1 < b1 if b1 < 1.0 else conf_t1 <= b1)
        if np.any(m):
            ece += (np.sum(m) / len(conf_t1)) * abs(float(corr[m].mean()) - float(conf_t1[m].mean()))
    return round(float(ece), 5)


def evaluate_monitoring_episodes(df_eval: pd.DataFrame, alert_arr: np.ndarray) -> Dict[str, Any]:
    """
    Computes episode-level monitoring recall, delay (median, p95), false alerts
    per meter-day, and post-anomaly recovery time on sorted meter sequences.
    """
    work = df_eval[["meter_id", "event_timestamp", "label_tier1", "label_25"]].copy()
    work["_alert"] = alert_arr
    work = work.sort_values(["meter_id", "event_timestamp"]).reset_index(drop=True)

    # False alerts per meter-day on NORMAL rows
    norm_mask = work["label_tier1"] == "NORMAL"
    n_meters = max(int(work["meter_id"].nunique()), 1)
    # 1440 1-minute rows per meter-day
    meter_days = max(len(work) / 1440.0, 1e-6)
    # Count rising edges (0 -> 1) on NORMAL rows as false alert events
    prev_alert = work.groupby("meter_id")["_alert"].shift(1).fillna(0).to_numpy()
    rising_fa = int(np.sum(norm_mask.to_numpy() & (work["_alert"].to_numpy() == 1) & (prev_alert == 0)))
    fa_per_meter_day = round(rising_fa / meter_days, 4)

    # Recovery time: steps after any non-NORMAL episode ends until _alert returns to 0
    is_anom = work["label_tier1"] != "NORMAL"
    ep_end = is_anom & (~work.groupby("meter_id")["label_tier1"].shift(-1).ne("NORMAL").fillna(False))
    recovery_steps: List[int] = []
    alerts_np = work["_alert"].to_numpy()
    mids_np = work["meter_id"].to_numpy()
    t1_np = work["label_tier1"].to_numpy()
    for idx in np.where(ep_end.to_numpy() & (alerts_np == 1))[0]:
        steps = 0
        j = idx + 1
        while j < len(work) and mids_np[j] == mids_np[idx] and t1_np[j] == "NORMAL" and alerts_np[j] == 1:
            steps += 1
            j += 1
        recovery_steps.append(steps)

    per_class: Dict[str, Any] = {}
    for cls in sorted(DRIFT_BIAS_CLASSES):
        is_c = work["label_25"] == cls
        ep_id = (is_c != work.groupby("meter_id")["label_25"].shift(1).eq(cls).fillna(False)).cumsum()
        delays: List[int] = []
        total_eps = 0
        det_eps = 0
        for _, grp in work[is_c].groupby(["meter_id", ep_id]):
            total_eps += 1
            hits = np.where(grp["_alert"].to_numpy() == 1)[0]
            if len(hits) > 0:
                det_eps += 1
                delays.append(int(hits[0]))
        per_class[cls] = {
            "episodes_detected": det_eps,
            "episodes_total": total_eps,
            "episode_recall": round(det_eps / max(total_eps, 1), 4),
            "median_delay_min": round(float(np.median(delays)), 2) if delays else None,
            "p95_delay_min": round(float(np.percentile(delays, 95)), 2) if delays else None,
        }

    # Overall DRIFT_BIAS precision & recall (row-level)
    drift_m = work["label_25"].isin(DRIFT_BIAS_CLASSES).to_numpy()
    tp = int(np.sum((alerts_np == 1) & drift_m))
    fp_norm = int(np.sum((alerts_np == 1) & norm_mask.to_numpy()))

    return {
        "row_drift_recall": round(float(np.mean(alerts_np[drift_m] == 1)), 4) if np.any(drift_m) else 0.0,
        "row_drift_precision_vs_normal": round(tp / max(tp + fp_norm, 1), 4),
        "row_normal_far": round(float(np.mean(alerts_np[norm_mask.to_numpy()] == 1)), 4),
        "false_alerts_per_meter_day": fa_per_meter_day,
        "median_recovery_min": round(float(np.median(recovery_steps)), 2) if recovery_steps else 0.0,
        "episodes": per_class,
    }


def _git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def run_all_experiments() -> Dict[str, Any]:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    loader = NeighborhoodDataLoader()
    df_train = loader.load_processed_split("train")
    df_val = loader.load_processed_split("val")
    df_tt = loader.load_processed_split("test_temporal")
    df_ts = loader.load_processed_split("test_spatial")

    commit_hash = _git_commit()
    comparison: Dict[str, Any] = {"git_commit": commit_hash, "timestamp": datetime.now(timezone.utc).isoformat(), "experiments": {}}

    # ── Experiment A: Existing CUSUM Baseline (read-only) ─────────────────────
    #
    # This bundle is an orphan. HybridXGBoostDetector was refactored to use
    # CausalEWMAMonitor, nothing in src/ constructs CausalCUSUM any more, and
    # train_hybrid.py writes to models/hybrid_xgb_ewma. No current code path can
    # regenerate models/hybrid_xgb_cusum, so when its state file is absent the
    # comparison proceeds with B and C rather than aborting.
    a_dir = MODELS_DIR / "hybrid_xgb_cusum"
    if (a_dir / "detector_state.joblib").exists():
        logger.info("=== Experiment A: Evaluating Existing CUSUM + XGBoost Baseline ===")
        det_a = HybridXGBoostDetector.load(a_dir)
        rep_a: Dict[str, Any] = {"splits": {}}
        for name, df_sp in [("val", df_val), ("test_temporal", df_tt), ("test_spatial", df_ts)]:
            t0 = time.perf_counter()
            preds = det_a.predict(df_sp)
            dt = time.perf_counter() - t0
            m = evaluate_split(df_sp, preds, name)
            m["ece_tier1"] = compute_ece(df_sp["label_tier1"].to_numpy(), preds["pred_label_tier1"].to_numpy(), preds["tier1_confidence"].to_numpy())
            m["monitoring_episodes"] = evaluate_monitoring_episodes(df_sp, preds["cusum_any_alert"].to_numpy())
            m["total_inference_s"] = round(dt, 3)
            rep_a["splits"][name] = m
        comparison["experiments"]["A_cusum"] = rep_a
    else:
        logger.warning(
            "Skipping Experiment A: %s has no detector_state.joblib and no current "
            "code path can rebuild it (CausalCUSUM is no longer constructed anywhere).",
            a_dir,
        )
        comparison["experiments"]["A_cusum"] = {
            "status": "unreproducible",
            "reason": (
                "models/hybrid_xgb_cusum predates the refactor to CausalEWMAMonitor; "
                "no code in src/ constructs CausalCUSUM, so this bundle cannot be rebuilt."
            ),
        }

    # ── Experiment B: EWMA-only + XGBoost ─────────────────────────────────────
    logger.info("=== Experiment B: Training & Evaluating EWMA-only + XGBoost ===")
    ewma_mon = CausalEWMAMonitor(use_pre_normalized=False)
    det_b = ExperimentalHybridDetector(monitor=ewma_mon, alert_col="ewma_any_alert")
    det_b.fit(df_train, df_val)
    rep_b: Dict[str, Any] = {
        "monitor_params": {"lam": ewma_mon.lam, "h": round(ewma_mon.h, 4), "z_clip": ewma_mon.z_clip},
        "temperature": round(det_b.temperature_, 4),
        "splits": {},
    }
    for name, df_sp in [("val", df_val), ("test_temporal", df_tt), ("test_spatial", df_ts)]:
        preds, _, timing = det_b.predict_with_timing(df_sp)
        m = evaluate_split(df_sp, preds, name)
        m["ece_tier1"] = compute_ece(df_sp["label_tier1"].to_numpy(), preds["pred_label_tier1"].to_numpy(), preds["tier1_confidence"].to_numpy())
        m["monitoring_episodes"] = evaluate_monitoring_episodes(df_sp, preds["cusum_any_alert"].to_numpy())
        m["timing"] = timing
        rep_b["splits"][name] = m
    out_b = det_b.save(MODELS_DIR / "hybrid_xgb_ewma")
    with open(out_b / "eval_report.json", "w", encoding="utf-8") as f:
        json.dump(rep_b, f, indent=2)
    comparison["experiments"]["B_ewma"] = rep_b

    # ── Experiment C: Kalman Filter + EWMA + XGBoost ──────────────────────────
    logger.info("=== Experiment C: Training & Evaluating Kalman Filter + EWMA + XGBoost ===")
    kf_ewma_mon = KalmanEWMADetector(q_level_ratio=1e-4, q_bias_ratio=1e-6, bias_decay=0.995, freeze_on_power_cut=True)
    det_c = ExperimentalHybridDetector(monitor=kf_ewma_mon, alert_col="kalman_ewma_any_alert")
    det_c.fit(df_train, df_val)
    rep_c: Dict[str, Any] = {
        "monitor_params": {
            "q_level_ratio": kf_ewma_mon.kalman.q_level_ratio,
            "q_bias_ratio": kf_ewma_mon.kalman.q_bias_ratio,
            "bias_decay": kf_ewma_mon.kalman.bias_decay,
            "lam": kf_ewma_mon.ewma.lam,
            "h": round(kf_ewma_mon.ewma.h, 4),
            "z_clip": kf_ewma_mon.ewma.z_clip,
        },
        "temperature": round(det_c.temperature_, 4),
        "splits": {},
    }
    for name, df_sp in [("val", df_val), ("test_temporal", df_tt), ("test_spatial", df_ts)]:
        preds, _, timing = det_c.predict_with_timing(df_sp)
        m = evaluate_split(df_sp, preds, name)
        m["ece_tier1"] = compute_ece(df_sp["label_tier1"].to_numpy(), preds["pred_label_tier1"].to_numpy(), preds["tier1_confidence"].to_numpy())
        m["monitoring_episodes"] = evaluate_monitoring_episodes(df_sp, preds["cusum_any_alert"].to_numpy())
        m["timing"] = timing
        rep_c["splits"][name] = m

    out_c = det_c.save(MODELS_DIR / "hybrid_xgb_kalman_ewma")
    with open(out_c / "eval_report.json", "w", encoding="utf-8") as f:
        json.dump(rep_c, f, indent=2)

    params_c = {
        "git_commit": commit_hash,
        "evaluated_at": comparison["timestamp"],
        "random_state": det_c.random_state,
        "weight_alpha": det_c.weight_alpha,
        "xgboost_params": {
            "n_estimators": det_c.n_estimators,
            "max_depth": det_c.max_depth,
            "learning_rate": det_c.learning_rate,
            "best_iteration": getattr(det_c.model, "best_iteration", None),
        },
        "monitor_params": rep_c["monitor_params"],
        "feature_cols": det_c.feature_cols_,
    }
    with open(out_c / "parameters.json", "w", encoding="utf-8") as f:
        json.dump(params_c, f, indent=2)

    gains = det_c.model.get_booster().get_score(importance_type="gain")
    sorted_gains = dict(sorted(gains.items(), key=lambda x: x[1], reverse=True))
    with open(out_c / "feature_importance.json", "w", encoding="utf-8") as f:
        json.dump(sorted_gains, f, indent=2)

    comparison["experiments"]["C_kalman_ewma"] = rep_c
    with open(MODELS_DIR / "hybrid_xgb_kalman_ewma" / "comparison_summary.json", "w", encoding="utf-8") as f:
        json.dump(comparison, f, indent=2)

    logger.info("All experiments (A, B, C) completed and saved.")
    return comparison


if __name__ == "__main__":
    run_all_experiments()
