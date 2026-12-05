"""
EnergyMind Tunisia — Causal Multi-Channel CUSUM Detector
========================================================
Computes causal (past-only) two-sided leaky, capped CUSUM statistics per meter
over stationary per-meter physics residuals, segmented by household_type, with
Winsorized z-scores, per-channel NaN freeze, and mains_power_cut reset.
"""

from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

DEFAULT_CUSUM_CHANNELS: List[str] = [
    "residual_voltage_V",
    "residual_power_kW",
    "neutral_imbalance_ratio",
]

DEFAULT_ALERT_CHANNELS: List[str] = [
    "residual_power_kW",
    "neutral_imbalance_ratio",
]

DRIFT_BIAS_CLASSES = {"meter_drift", "constant_bias", "energy_power_mismatch"}


class CausalCUSUM:
    """
    Causal two-sided leaky, capped CUSUM over stationary per-meter residuals,
    segmented by household_type to eliminate static profile offsets.
    """

    def __init__(
        self,
        channels: Optional[List[str]] = None,
        alert_channels: Optional[List[str]] = None,
        k: float = 0.75,
        h: float = 8.0,
        gamma: float = 0.90,
        s_max: float = 50.0,
        z_clip: float = 4.0,
    ):
        self.channels = list(channels) if channels is not None else list(DEFAULT_CUSUM_CHANNELS)
        if alert_channels is not None:
            self.alert_channels = list(alert_channels)
        else:
            self.alert_channels = [c for c in DEFAULT_ALERT_CHANNELS if c in self.channels] or list(self.channels)
        self.k = float(k)
        self.h = float(h)
        self.gamma = float(gamma)
        self.s_max = float(s_max)
        self.z_clip = float(z_clip)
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

    def fit(self, df_train: pd.DataFrame) -> "CausalCUSUM":
        """
        Fits robust baseline center (median) and scale (1.4826 * MAD, with std fallback)
        strictly on NORMAL rows in df_train, segmented by household_type.
        """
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
        """Returns the continuous CUSUM feature column names fed to XGBoost."""
        cols: List[str] = []
        for c in self.channels:
            cols.append(f"{c}_cusum_pos")
            cols.append(f"{c}_cusum_neg")
        return cols

    def _compute_z_scores(self, df: pd.DataFrame, col: str, sort_idx: np.ndarray) -> np.ndarray:
        """Computes Winsorized z-scores using household_type segment baselines (with global fallback)."""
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
        """
        Computes causal per-meter CUSUM statistics in a single pass, preserving original row order.
        """
        if not self.is_fitted_:
            raise RuntimeError("CausalCUSUM must be fitted before calling transform().")

        out = df.copy()
        n_rows = len(out)
        if n_rows == 0:
            for col in self.get_feature_names():
                out[col] = np.array([], dtype=np.float64)
            out["cusum_any_alert"] = np.array([], dtype=np.int64)
            return out

        orig_pos = np.arange(n_rows)
        sort_cols = ["meter_id", "event_timestamp"] if "event_timestamp" in out.columns else ["meter_id"]
        sort_idx = out.assign(_orig_pos=orig_pos).sort_values(sort_cols, kind="mergesort")["_orig_pos"].to_numpy()

        meter_ids = out["meter_id"].to_numpy()[sort_idx]
        if "mains_power_cut" in out.columns:
            power_cut = pd.to_numeric(out["mains_power_cut"], errors="coerce").fillna(0).to_numpy()[sort_idx] == 1
        else:
            power_cut = np.zeros(n_rows, dtype=bool)

        meter_change = np.empty(n_rows, dtype=bool)
        meter_change[0] = True
        if n_rows > 1:
            meter_change[1:] = meter_ids[1:] != meter_ids[:-1]

        k = self.k
        gamma = self.gamma
        s_max = self.s_max
        any_alert_sorted = np.zeros(n_rows, dtype=np.int64)

        for col in self.channels:
            z_vals = self._compute_z_scores(out, col, sort_idx)
            is_nan = np.isnan(z_vals)

            s_pos = np.zeros(n_rows, dtype=np.float64)
            s_neg = np.zeros(n_rows, dtype=np.float64)

            sp = 0.0
            sn = 0.0
            for i in range(n_rows):
                if meter_change[i] or power_cut[i]:
                    sp = 0.0
                    sn = 0.0
                elif not is_nan[i]:
                    z = z_vals[i]
                    sp = gamma * sp + z - k
                    if sp < 0.0:
                        sp = 0.0
                    elif sp > s_max:
                        sp = s_max

                    sn = gamma * sn - z - k
                    if sn < 0.0:
                        sn = 0.0
                    elif sn > s_max:
                        sn = s_max

                s_pos[i] = sp
                s_neg[i] = sn
                if col in self.alert_channels and (sp > self.h or sn > self.h):
                    any_alert_sorted[i] = 1

            pos_orig = np.empty(n_rows, dtype=np.float64)
            neg_orig = np.empty(n_rows, dtype=np.float64)
            pos_orig[sort_idx] = s_pos
            neg_orig[sort_idx] = s_neg

            out[f"{col}_cusum_pos"] = pos_orig
            out[f"{col}_cusum_neg"] = neg_orig

        alert_orig = np.empty(n_rows, dtype=np.int64)
        alert_orig[sort_idx] = any_alert_sorted
        out["cusum_any_alert"] = alert_orig
        return out

    def tune_threshold(
        self,
        df_val: pd.DataFrame,
        h_candidates: Optional[List[float]] = None,
        max_normal_far: float = 0.02,
    ) -> Dict[str, float]:
        """
        Tunes standalone alert threshold h on df_val (using already-fitted k and gamma)
        to maximize F1 on drift/bias classes while respecting max_normal_far.
        """
        if h_candidates is None:
            h_candidates = [3.0, 5.0, 7.5, 10.0, 12.5, 15.0, 20.0, 25.0, 30.0]

        transformed = self.transform(df_val)
        cusum_cols = []
        for c in self.alert_channels:
            cusum_cols.append(f"{c}_cusum_pos")
            cusum_cols.append(f"{c}_cusum_neg")
        max_stat = transformed[cusum_cols].max(axis=1).to_numpy()

        is_drift = transformed["label_25"].isin(DRIFT_BIAS_CLASSES).to_numpy()
        is_normal = (transformed["label_tier1"] == "NORMAL").to_numpy()

        best_h = self.h
        best_score = -1.0
        best_metrics: Dict[str, float] = {}

        for h_val in h_candidates:
            pred = max_stat > h_val
            tp = int(np.sum(pred & is_drift))
            fp = int(np.sum(pred & is_normal))
            fn = int(np.sum((~pred) & is_drift))
            n_norm = max(int(np.sum(is_normal)), 1)

            far = fp / n_norm
            prec = tp / max(tp + fp, 1)
            rec = tp / max(tp + fn, 1)
            f1 = (2 * prec * rec) / max(prec + rec, 1e-9)

            if far <= max_normal_far and f1 > best_score:
                best_score = f1
                best_h = float(h_val)
                best_metrics = {"h": best_h, "drift_f1": f1, "drift_recall": rec, "normal_far": far}

        if best_score < 0.0:
            best_h = float(max(h_candidates))
            pred = max_stat > best_h
            far = int(np.sum(pred & is_normal)) / max(int(np.sum(is_normal)), 1)
            rec = int(np.sum(pred & is_drift)) / max(int(np.sum(is_drift)), 1)
            best_metrics = {"h": best_h, "drift_f1": 0.0, "drift_recall": rec, "normal_far": far}

        self.h = best_h
        return best_metrics
