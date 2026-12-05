"""
EnergyMind Tunisia — Hybrid XGBoost + Causal EWMA Detector
==========================================================
Owns CausalEWMAMonitor and XGBClassifier to jointly classify instantaneous faults
and persistent drift/bias anomalies with consistent hierarchical predictions.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import LabelEncoder
from sklearn.utils.class_weight import compute_sample_weight
import xgboost as xgb

from src.data.config import TIER1_TARGET_MAP
from src.models.ewma_monitor import CausalEWMAMonitor

NON_FEATURE_COLS = {
    "record_id",
    "meter_id",
    "event_timestamp",
    "feeder_id",
    "phase",
    "distance_from_transformer_m",
    "day_of_week",
    "quality_flags",
    "label_25",
    "label_tier1",
    "cusum_any_alert",
    "ewma_any_alert",
}

CATEGORICAL_COLS = [
    "household_type",
    "breaker_state",
    "auto_diagnostic",
]


class HybridXGBoostDetector:
    """
    Hybrid classifier combining CausalCUSUM features with XGBoost multi-class softprob.
    Guarantees consistent Tier-1 and Tier-2 predictions by summing subclass
    probabilities per TIER1_TARGET_MAP and selecting label_25 within the winning tier.
    """

    def __init__(
        self,
        ewma_lam: float = 0.30,
        ewma_h: float = 2.5205,
        ewma_z_clip: float = 4.0,
        weight_alpha: float = 0.5,
        n_estimators: int = 300,
        max_depth: int = 6,
        learning_rate: float = 0.08,
        random_state: int = 42,
    ):
        self.ewma = CausalEWMAMonitor(lam=ewma_lam, h=ewma_h, z_clip=ewma_z_clip, use_pre_normalized=False)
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

    def _prepare_features(self, df_with_cusum: pd.DataFrame, fit_schema: bool = False) -> pd.DataFrame:
        """
        Prepares feature matrix X strictly excluding IDs, targets, and thresholded cusum_any_alert.
        """
        work = df_with_cusum.copy()
        work["is_missing_telemetry"] = work["voltage_V"].isna().astype(np.int8)

        if fit_schema:
            self.feature_cols_ = [c for c in work.columns if c not in NON_FEATURE_COLS]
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

    @staticmethod
    def _apply_temperature(probs: np.ndarray, temperature: float) -> np.ndarray:
        if abs(temperature - 1.0) < 1e-6:
            return probs
        logits = np.log(np.clip(probs, 1e-12, 1.0)) / float(temperature)
        logits -= np.max(logits, axis=1, keepdims=True)
        exp_l = np.exp(logits)
        return exp_l / np.sum(exp_l, axis=1, keepdims=True)

    @classmethod
    def _fit_temperature(cls, probs_val: np.ndarray, y_val: np.ndarray) -> float:
        """Finds scalar temperature T > 0 minimizing validation NLL via two-stage grid search."""
        row_idx = np.arange(len(y_val))
        best_t = 1.0
        best_nll = float("inf")
        for t in np.linspace(0.5, 4.0, 71):
            p_cal = cls._apply_temperature(probs_val, float(t))
            nll = float(-np.mean(np.log(np.clip(p_cal[row_idx, y_val], 1e-12, 1.0))))
            if nll < best_nll:
                best_nll = nll
                best_t = float(t)
        for t in np.linspace(max(0.3, best_t - 0.1), best_t + 0.1, 41):
            p_cal = cls._apply_temperature(probs_val, float(t))
            nll = float(-np.mean(np.log(np.clip(p_cal[row_idx, y_val], 1e-12, 1.0))))
            if nll < best_nll:
                best_nll = nll
                best_t = float(t)
        return best_t

    def fit(
        self,
        df_train: pd.DataFrame,
        df_val: Optional[pd.DataFrame] = None,
        early_stopping_rounds: int = 30,
        tune_ewma: bool = True,
    ) -> "HybridXGBoostDetector":
        """
        Fits CausalEWMAMonitor on df_train, tunes EWMA (lam, h) on df_val (if provided),
        and trains 25-class XGBClassifier with tempered balanced sample weights.
        """
        # 1. Fit CausalEWMAMonitor strictly on train
        self.ewma.fit(df_train)
        if df_val is not None and tune_ewma:
            self.ewma.tune_parameters(df_val, max_normal_far=0.02)

        train_ewma = self.ewma.transform(df_train)
        X_train = self._prepare_features(train_ewma, fit_schema=True)
        y_train_raw = df_train["label_25"].astype(str).to_numpy()
        y_train = self.label_encoder.fit_transform(y_train_raw)
        n_classes = len(self.label_encoder.classes_)

        # Tempered balanced sample weights: w_i^alpha
        raw_weights = compute_sample_weight("balanced", y_train)
        sample_weights = np.power(raw_weights, self.weight_alpha)

        eval_set = None
        if df_val is not None:
            val_ewma = self.ewma.transform(df_val)
            X_val = self._prepare_features(val_ewma, fit_schema=False)
            y_val = self.label_encoder.transform(df_val["label_25"].astype(str).to_numpy())
            eval_set = [(X_val, y_val)]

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
            early_stopping_rounds=early_stopping_rounds if eval_set is not None else None,
            random_state=self.random_state,
            n_jobs=-1,
        )

        self.model.fit(
            X_train,
            y_train,
            sample_weight=sample_weights,
            eval_set=eval_set,
            verbose=False,
        )

        # Post-hoc temperature scaling on validation set to calibrate softprob outputs
        self.temperature_ = 1.0
        if df_val is not None:
            raw_val_probs = self.model.predict_proba(X_val)
            self.temperature_ = self._fit_temperature(raw_val_probs, y_val)

        return self

    def predict_proba(self, df: pd.DataFrame) -> Tuple[np.ndarray, pd.DataFrame, np.ndarray]:
        """
        Returns (probs_25, tier1_probs_df, cusum_any_alert).
        """
        if self.model is None:
            raise RuntimeError("HybridXGBoostDetector must be fitted before calling predict_proba().")

        df_ewma = self.ewma.transform(df)
        X = self._prepare_features(df_ewma, fit_schema=False)
        probs_25 = self._apply_temperature(self.model.predict_proba(X), self.temperature_)

        classes_25 = self.label_encoder.classes_
        tier1_probs = np.zeros((len(df), len(self.tier1_classes_)), dtype=np.float64)
        tier1_idx_map = {t: i for i, t in enumerate(self.tier1_classes_)}

        for j, cls_name in enumerate(classes_25):
            t1_name = TIER1_TARGET_MAP.get(cls_name, "UNKNOWN")
            if t1_name in tier1_idx_map:
                tier1_probs[:, tier1_idx_map[t1_name]] += probs_25[:, j]

        tier1_df = pd.DataFrame(tier1_probs, columns=self.tier1_classes_, index=df.index)
        return probs_25, tier1_df, df_ewma["ewma_any_alert"].to_numpy()

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Returns unified DataFrame with consistent pred_label_tier1, pred_label_25,
        confidence, and standalone ewma_any_alert.
        """
        probs_25, tier1_df, ewma_alert = self.predict_proba(df)
        classes_25 = self.label_encoder.classes_

        # 1. Select winning Tier-1 class from summed probabilities
        t1_vals = tier1_df.to_numpy()
        t1_best_idx = np.argmax(t1_vals, axis=1)
        pred_tier1 = np.array([self.tier1_classes_[i] for i in t1_best_idx])
        tier1_conf = t1_vals[np.arange(len(df)), t1_best_idx]

        # 2. Select highest-probability label_25 INSIDE the winning Tier-1 class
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

        return pd.DataFrame(
            {
                "pred_label_tier1": pred_tier1,
                "pred_label_25": pred_25,
                "tier1_confidence": tier1_conf,
                "label_25_confidence": conf_25,
                "ewma_any_alert": ewma_alert,
            },
            index=df.index,
        )

    def save(self, dir_path: Path) -> Path:
        """Saves XGBoost model and CausalEWMAMonitor/encoder metadata to dir_path."""
        if self.model is None:
            raise RuntimeError("Cannot save an unfitted HybridXGBoostDetector.")
        out_dir = Path(dir_path)
        out_dir.mkdir(parents=True, exist_ok=True)

        self.model.save_model(out_dir / "xgb_model.json")
        state = {
            "ewma": self.ewma,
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
    def load(cls, dir_path: Path) -> "HybridXGBoostDetector":
        """Loads a saved HybridXGBoostDetector bundle from dir_path."""
        in_dir = Path(dir_path)
        state = joblib.load(in_dir / "detector_state.joblib")
        ewma_obj = state.get("ewma") or state.get("monitor")
        obj = cls(
            ewma_lam=ewma_obj.lam,
            ewma_h=ewma_obj.h,
            ewma_z_clip=ewma_obj.z_clip,
            weight_alpha=state["weight_alpha"],
        )
        obj.ewma = ewma_obj
        obj.feature_cols_ = state["feature_cols_"]
        obj.categorical_vocab_ = state["categorical_vocab_"]
        obj.label_encoder = state["label_encoder"]
        obj.tier1_classes_ = state["tier1_classes_"]
        obj.temperature_ = float(state.get("temperature_", 1.0))

        obj.model = xgb.XGBClassifier()
        obj.model.load_model(in_dir / "xgb_model.json")
        return obj
