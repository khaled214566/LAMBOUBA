"""
EnergyMind Tunisia — Causal Two-Sided EWMA Monitor (Experimental)
=================================================================
Smooths standardized residuals or normalized Kalman innovations per meter and
channel using two-sided positive/negative Exponentially Weighted Moving Averages
(EWMA) with validation-based smoothing (lambda) and threshold (L / h) tuning.
"""

from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

from src.models.cusum import DRIFT_BIAS_CLASSES

DEFAULT_EWMA_CHANNELS: List[str] = [
    "residual_voltage_V",
    "residual_power_kW",
    "neutral_imbalance_ratio",
]

DEFAULT_EWMA_ALERT_CHANNELS: List[str] = [
    "residual_power_kW",
    "neutral_imbalance_ratio",
]


class CausalEWMAMonitor:
    """
    Causal two-sided EWMA monitor over standardized inputs z_t:
        E^+_t = max(0.0, lambda * z_t  + (1 - lambda) * E^+_{t-1})
        E^-_t = max(0.0, lambda * (-z_t) + (1 - lambda) * E^-_{t-1})
        score_t = max(E^+_t, E^-_t)

    Can operate either directly on raw residual channels (standardized via fitted
    NORMAL baselines) or on pre-normalized Kalman innovations (*_normalized_innovation).
    """

    def __init__(
        self,
        channels: Optional[List[str]] = None,
        alert_channels: Optional[List[str]] = None,
        lam: float = 0.10,
        h: float = 0.80,
        z_clip: float = 4.0,
        use_pre_normalized: bool = False,
        input_suffix: str = "_normalized_innovation",
    ):
        self.channels = list(channels) if channels is not None else list(DEFAULT_EWMA_CHANNELS)
        if alert_channels is not None:
            self.alert_channels = list(alert_channels)
        else:
            self.alert_channels = [c for c in DEFAULT_EWMA_ALERT_CHANNELS if c in self.channels] or list(self.channels)

        self.lam = float(lam)
        self.h = float(h)
        self.z_clip = float(z_clip)
        self.use_pre_normalized = bool(use_pre_normalized)
        self.input_suffix = str(input_suffix)

        self.global_baselines_: Dict[str, Tuple[float, float]] = {}
        self.segment_baselines_: Dict[str, Dict[str, Tuple[float, float]]] = {}
        self.is_fitted_: bool = False

    @staticmethod
    def _robust_center_scale(vals: np.ndarray) -> Tuple[float, float]:
        if len(vals) == 0:
            return (0.0, 1.0)
        med = float(np.median(vals))
        mad = float(np.median(np.abs(vals - med)))
        scale = 1.4826 * mad
        if scale < 1e-6:
            scale = float(np.std(vals))
        if scale < 1e-6:
            scale = 1.0
        return (med, scale)

    def fit(self, df_train: pd.DataFrame) -> "CausalEWMAMonitor":
        """Fits NORMAL baselines when operating directly on raw residual channels."""
        if self.use_pre_normalized:
            self.is_fitted_ = True
            return self

        if "label_tier1" in df_train.columns:
            normal_df = df_train[df_train["label_tier1"] == "NORMAL"]
        elif "label_25" in df_train.columns:
            normal_df = df_train[df_train["label_25"] == "normal"]
        else:
            normal_df = df_train

        if len(normal_df) == 0:
            normal_df = df_train

        self.global_baselines_ = {}
        for col in self.channels:
            vals = pd.to_numeric(normal_df[col], errors="coerce").dropna().to_numpy(dtype=np.float64)
            self.global_baselines_[col] = self._robust_center_scale(vals)

        self.segment_baselines_ = {}
        if "household_type" in normal_df.columns:
            for ht, grp in normal_df.groupby("household_type"):
                ht_key = str(ht)
                self.segment_baselines_[ht_key] = {}
                for col in self.channels:
                    vals = pd.to_numeric(grp[col], errors="coerce").dropna().to_numpy(dtype=np.float64)
                    if len(vals) >= 10:
                        self.segment_baselines_[ht_key][col] = self._robust_center_scale(vals)
                    else:
                        self.segment_baselines_[ht_key][col] = self.global_baselines_[col]

        self.is_fitted_ = True
        return self

    def get_feature_names(self) -> List[str]:
        cols: List[str] = []
        for c in self.channels:
            cols.extend([f"{c}_ewma_pos", f"{c}_ewma_neg", f"{c}_monitoring_score"])
        return cols

    def _compute_z_scores(self, df: pd.DataFrame, col: str, sort_idx: np.ndarray) -> np.ndarray:
        if self.use_pre_normalized:
            src_col = f"{col}{self.input_suffix}"
            z_vals = pd.to_numeric(df[src_col], errors="coerce").to_numpy(dtype=np.float64)[sort_idx]
            return np.clip(z_vals, -self.z_clip, self.z_clip)

        raw_vals = pd.to_numeric(df[col], errors="coerce").to_numpy(dtype=np.float64)[sort_idx]
        z_vals = np.empty(len(raw_vals), dtype=np.float64)

        if "household_type" in df.columns and self.segment_baselines_:
            ht_arr = df["household_type"].astype(str).to_numpy()[sort_idx]
            med_g, sc_g = self.global_baselines_[col]
            z_vals[:] = (raw_vals - med_g) / sc_g
            for ht_key, seg_dict in self.segment_baselines_.items():
                mask = ht_arr == ht_key
                if np.any(mask):
                    med_s, sc_s = seg_dict[col]
                    z_vals[mask] = (raw_vals[mask] - med_s) / sc_s
        else:
            med_g, sc_g = self.global_baselines_[col]
            z_vals[:] = (raw_vals - med_g) / sc_g

        return np.clip(z_vals, -self.z_clip, self.z_clip)

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Computes causal per-meter two-sided EWMA features and independent alert flag."""
        if not self.is_fitted_:
            raise RuntimeError("CausalEWMAMonitor must be fitted before calling transform().")

        out = df.copy()
        n_rows = len(out)
        if n_rows == 0:
            for col in self.get_feature_names():
                out[col] = np.array([], dtype=np.float64)
            out["ewma_any_alert"] = np.array([], dtype=np.int64)
            return out

        orig_pos = np.arange(n_rows)
        sort_cols = ["meter_id", "event_timestamp"] if "event_timestamp" in out.columns else ["meter_id"]
        sort_idx = out.assign(_orig_pos=orig_pos).sort_values(sort_cols, kind="mergesort")["_orig_pos"].to_numpy()

        meter_ids = out["meter_id"].to_numpy()[sort_idx]
        meter_change = np.empty(n_rows, dtype=bool)
        meter_change[0] = True
        if n_rows > 1:
            meter_change[1:] = meter_ids[1:] != meter_ids[:-1]

        lam = self.lam
        one_minus_lam = 1.0 - lam
        h = self.h
        any_alert_sorted = np.zeros(n_rows, dtype=np.int64)

        for col in self.channels:
            z_vals = self._compute_z_scores(out, col, sort_idx)
            is_nan = np.isnan(z_vals)

            e_pos = np.zeros(n_rows, dtype=np.float64)
            e_neg = np.zeros(n_rows, dtype=np.float64)
            score = np.zeros(n_rows, dtype=np.float64)

            ep = 0.0
            en = 0.0
            is_alert_ch = col in self.alert_channels

            for i in range(n_rows):
                if meter_change[i]:
                    ep = 0.0
                    en = 0.0
                elif not is_nan[i]:
                    z = z_vals[i]
                    ep = lam * z + one_minus_lam * ep
                    if ep < 0.0:
                        ep = 0.0
                    en = lam * (-z) + one_minus_lam * en
                    if en < 0.0:
                        en = 0.0

                sc = ep if ep >= en else en
                e_pos[i] = ep
                e_neg[i] = en
                score[i] = sc
                if is_alert_ch and sc > h:
                    any_alert_sorted[i] = 1

            pos_orig = np.empty(n_rows, dtype=np.float64)
            neg_orig = np.empty(n_rows, dtype=np.float64)
            sc_orig = np.empty(n_rows, dtype=np.float64)
            pos_orig[sort_idx] = e_pos
            neg_orig[sort_idx] = e_neg
            sc_orig[sort_idx] = score

            out[f"{col}_ewma_pos"] = pos_orig
            out[f"{col}_ewma_neg"] = neg_orig
            out[f"{col}_monitoring_score"] = sc_orig

        alert_orig = np.empty(n_rows, dtype=np.int64)
        alert_orig[sort_idx] = any_alert_sorted
        out["ewma_any_alert"] = alert_orig
        return out

    def tune_parameters(
        self,
        df_val: pd.DataFrame,
        lam_candidates: Optional[List[float]] = None,
        l_multipliers: Optional[List[float]] = None,
        max_normal_far: float = 0.02,
    ) -> Dict[str, float]:
        """
        Tunes (lam, h) on df_val where h = L * sqrt(lam / (2 - lam)) to maximize
        DRIFT_BIAS_CLASSES F1 while respecting max_normal_far.
        """
        if lam_candidates is None:
            lam_candidates = [0.05, 0.10, 0.20, 0.30]
        if l_multipliers is None:
            l_multipliers = [1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 6.0]

        is_drift = df_val["label_25"].isin(DRIFT_BIAS_CLASSES).to_numpy()
        is_normal = (df_val["label_tier1"] == "NORMAL").to_numpy()
        n_norm = max(int(np.sum(is_normal)), 1)

        score_cols = [f"{c}_monitoring_score" for c in self.alert_channels]

        best_lam = self.lam
        best_h = self.h
        best_f1 = -1.0
        best_metrics: Dict[str, float] = {}

        for lam_val in lam_candidates:
            self.lam = float(lam_val)
            transformed = self.transform(df_val)
            max_score = transformed[score_cols].max(axis=1).to_numpy()
            ewma_sigma = np.sqrt(lam_val / (2.0 - lam_val))

            for mult in l_multipliers:
                h_val = float(mult * ewma_sigma)
                pred = max_score > h_val
                tp = int(np.sum(pred & is_drift))
                fp = int(np.sum(pred & is_normal))
                fn = int(np.sum((~pred) & is_drift))

                far = fp / n_norm
                prec = tp / max(tp + fp, 1)
                rec = tp / max(tp + fn, 1)
                f1 = (2 * prec * rec) / max(prec + rec, 1e-9)

                if far <= max_normal_far and f1 > best_f1:
                    best_f1 = f1
                    best_lam = float(lam_val)
                    best_h = h_val
                    best_metrics = {
                        "lam": best_lam,
                        "L": float(mult),
                        "h": round(best_h, 4),
                        "drift_f1": round(f1, 4),
                        "drift_recall": round(rec, 4),
                        "drift_precision": round(prec, 4),
                        "normal_far": round(far, 4),
                    }

        if best_f1 < 0.0:
            best_lam = float(lam_candidates[0])
            ewma_sigma = np.sqrt(best_lam / (2.0 - best_lam))
            best_h = float(max(l_multipliers) * ewma_sigma)
            best_metrics = {"lam": best_lam, "h": round(best_h, 4), "drift_f1": 0.0, "normal_far": 1.0}

        self.lam = best_lam
        self.h = best_h
        return best_metrics
