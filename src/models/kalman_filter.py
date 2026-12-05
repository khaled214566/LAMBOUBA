"""
EnergyMind Tunisia — Causal Multi-Channel Kalman Filter (Experimental)
======================================================================
Implements a causal 2-state local-level + slowly varying bias Kalman Filter
per meter and monitored channel, segmented by household_type, with configurable
process/observation noise, NaN prediction-only handling, and state persistence.
"""

from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

DEFAULT_KALMAN_CHANNELS: List[str] = [
    "residual_voltage_V",
    "residual_power_kW",
    "neutral_imbalance_ratio",
]


class CausalKalmanFilter:
    """
    Causal 2-state (local level + slowly varying bias) Kalman Filter per meter & channel.

    State vector x_t = [level_t, bias_t]^T:
        x_{t|t-1} = A x_{t-1|t-1},   A = [[1, 1], [0, rho]]
        y_t       = H x_t + v_t,     H = [1, 0],  v_t ~ N(0, R)
        P_{t|t-1} = A P_{t-1|t-1} A^T + Q,  Q = diag(q_level * R, q_bias * R)

    Small q_level and q_bias keep the Kalman gain low so persistent drift/bias
    is exposed in the innovation e_t = y_t - H x_{t|t-1} rather than absorbed.
    """

    def __init__(
        self,
        channels: Optional[List[str]] = None,
        q_level_ratio: float = 1e-4,
        q_bias_ratio: float = 1e-6,
        bias_decay: float = 0.995,
        init_var_mult: float = 0.01,
        z_clip: float = 4.0,
        freeze_on_power_cut: bool = True,
    ):
        self.channels = list(channels) if channels is not None else list(DEFAULT_KALMAN_CHANNELS)
        self.q_level_ratio = float(q_level_ratio)
        self.q_bias_ratio = float(q_bias_ratio)
        self.bias_decay = float(bias_decay)
        self.init_var_mult = float(init_var_mult)
        self.z_clip = float(z_clip)
        self.freeze_on_power_cut = bool(freeze_on_power_cut)

        # (median, robust_scale) fitted strictly on NORMAL rows in df_train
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

    def fit(self, df_train: pd.DataFrame) -> "CausalKalmanFilter":
        """Fits observation center and noise scale R = scale^2 strictly on NORMAL train rows."""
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
            cols.extend(
                [
                    f"{c}_kalman_pred",
                    f"{c}_innovation",
                    f"{c}_normalized_innovation",
                    f"{c}_innovation_variance",
                ]
            )
        return cols

    def _resolve_baselines(self, df: pd.DataFrame, col: str, sort_idx: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Returns per-row (mu0, sigma0) arrays in sorted order."""
        n_rows = len(sort_idx)
        med_g, sc_g = self.global_baselines_[col]
        mu0 = np.full(n_rows, med_g, dtype=np.float64)
        sc0 = np.full(n_rows, sc_g, dtype=np.float64)

        if "household_type" in df.columns and self.segment_baselines_:
            ht_arr = df["household_type"].astype(str).to_numpy()[sort_idx]
            for ht_key, seg_dict in self.segment_baselines_.items():
                mask = ht_arr == ht_key
                if np.any(mask):
                    med_s, sc_s = seg_dict[col]
                    mu0[mask] = med_s
                    sc0[mask] = sc_s

        return mu0, sc0

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Runs causal sequential Kalman filtering per meter and channel, preserving row order.
        """
        if not self.is_fitted_:
            raise RuntimeError("CausalKalmanFilter must be fitted before calling transform().")

        out = df.copy()
        n_rows = len(out)
        if n_rows == 0:
            for col in self.get_feature_names():
                out[col] = np.array([], dtype=np.float64)
            return out

        orig_pos = np.arange(n_rows)
        sort_cols = ["meter_id", "event_timestamp"] if "event_timestamp" in out.columns else ["meter_id"]
        sort_idx = out.assign(_orig_pos=orig_pos).sort_values(sort_cols, kind="mergesort")["_orig_pos"].to_numpy()

        meter_ids = out["meter_id"].to_numpy()[sort_idx]
        if self.freeze_on_power_cut and "mains_power_cut" in out.columns:
            power_cut = pd.to_numeric(out["mains_power_cut"], errors="coerce").fillna(0).to_numpy()[sort_idx] == 1
        else:
            power_cut = np.zeros(n_rows, dtype=bool)

        meter_change = np.empty(n_rows, dtype=bool)
        meter_change[0] = True
        if n_rows > 1:
            meter_change[1:] = meter_ids[1:] != meter_ids[:-1]

        rho = self.bias_decay
        q_lvl_r = self.q_level_ratio
        q_bias_r = self.q_bias_ratio
        init_mult = self.init_var_mult
        z_clip = self.z_clip

        for col in self.channels:
            y_sorted = pd.to_numeric(out[col], errors="coerce").to_numpy(dtype=np.float64)[sort_idx]
            mu0_arr, sc0_arr = self._resolve_baselines(out, col, sort_idx)

            pred_sorted = np.empty(n_rows, dtype=np.float64)
            innov_sorted = np.empty(n_rows, dtype=np.float64)
            norm_innov_sorted = np.empty(n_rows, dtype=np.float64)
            innov_var_sorted = np.empty(n_rows, dtype=np.float64)

            # Scalarized 2x2 Kalman state for fast O(N) execution
            x0 = 0.0  # level
            x1 = 0.0  # slowly varying bias
            p00 = 1.0
            p01 = 0.0
            p11 = 0.1

            for i in range(n_rows):
                r_var = sc0_arr[i] * sc0_arr[i]
                q0 = q_lvl_r * r_var
                q1 = q_bias_r * r_var

                if meter_change[i]:
                    x0 = mu0_arr[i]
                    x1 = 0.0
                    p00 = init_mult * r_var
                    p01 = 0.0
                    p11 = 1e-5 * r_var

                # 1. Predict: x_{t|t-1} = A x_{t-1|t-1}, P_{t|t-1} = A P A^T + Q
                x0_pred = x0 + x1
                x1_pred = rho * x1

                pp00 = p00 + 2.0 * p01 + p11 + q0
                pp01 = rho * (p01 + p11)
                pp11 = (rho * rho) * p11 + q1

                # Innovation variance S_t = H P_{t|t-1} H^T + R = pp00 + R
                s_var = pp00 + r_var
                if s_var < 1e-12:
                    s_var = 1e-12

                pred_sorted[i] = x0_pred
                innov_var_sorted[i] = s_var

                y_val = y_sorted[i]
                if np.isnan(y_val) or power_cut[i]:
                    # Missing observation or power cut: prediction-only / freeze without inventing data
                    innov_sorted[i] = np.nan
                    norm_innov_sorted[i] = np.nan
                    if not power_cut[i]:
                        # Propagate state during missing telemetry without inventing measurement
                        x0, x1 = x0_pred, x1_pred
                        p00 = min(pp00, 100.0 * r_var)
                        p01 = pp01
                        p11 = min(pp11, 10.0 * r_var)
                else:
                    # 2. Innovation: e_t = y_t - y_hat_t
                    e_t = y_val - x0_pred
                    z_t = e_t / np.sqrt(s_var)
                    if z_t > z_clip:
                        z_t = z_clip
                    elif z_t < -z_clip:
                        z_t = -z_clip

                    innov_sorted[i] = e_t
                    norm_innov_sorted[i] = z_t

                    # 3. Update: K_t = P_{t|t-1} H^T / S_t
                    k0 = pp00 / s_var
                    k1 = pp01 / s_var

                    x0 = x0_pred + k0 * e_t
                    x1 = x1_pred + k1 * e_t

                    p00 = (1.0 - k0) * pp00
                    p01 = (1.0 - k0) * pp01
                    p11 = pp11 - k1 * pp01

            pred_orig = np.empty(n_rows, dtype=np.float64)
            innov_orig = np.empty(n_rows, dtype=np.float64)
            norm_orig = np.empty(n_rows, dtype=np.float64)
            var_orig = np.empty(n_rows, dtype=np.float64)

            pred_orig[sort_idx] = pred_sorted
            innov_orig[sort_idx] = innov_sorted
            norm_orig[sort_idx] = norm_innov_sorted
            var_orig[sort_idx] = innov_var_sorted

            out[f"{col}_kalman_pred"] = pred_orig
            out[f"{col}_innovation"] = innov_orig
            out[f"{col}_normalized_innovation"] = norm_orig
            out[f"{col}_innovation_variance"] = var_orig

        return out
