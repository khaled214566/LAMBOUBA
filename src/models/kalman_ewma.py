"""
EnergyMind Tunisia — Integrated Causal Kalman Filter + EWMA Detector (Experimental)
===================================================================================
Coordinates CausalKalmanFilter and CausalEWMAMonitor to produce causal innovation,
uncertainty, EWMA monitoring features, and independent diagnostic alerts.
"""

from pathlib import Path
from typing import Dict, List, Optional
import joblib
import numpy as np
import pandas as pd

from src.models.ewma_monitor import CausalEWMAMonitor, DEFAULT_EWMA_ALERT_CHANNELS
from src.models.kalman_filter import CausalKalmanFilter, DEFAULT_KALMAN_CHANNELS


class KalmanEWMADetector:
    """
    Integrated causal Kalman Filter + two-sided EWMA monitoring detector.
    Compatible with the fit() / transform() lifecycle of CausalCUSUM.
    """

    def __init__(
        self,
        channels: Optional[List[str]] = None,
        alert_channels: Optional[List[str]] = None,
        q_level_ratio: float = 1e-4,
        q_bias_ratio: float = 1e-6,
        bias_decay: float = 0.995,
        lam: float = 0.10,
        h: float = 0.80,
        z_clip: float = 4.0,
        freeze_on_power_cut: bool = True,
        include_uncertainty_features: bool = True,
    ):
        self.channels = list(channels) if channels is not None else list(DEFAULT_KALMAN_CHANNELS)
        if alert_channels is not None:
            self.alert_channels = list(alert_channels)
        else:
            self.alert_channels = [c for c in DEFAULT_EWMA_ALERT_CHANNELS if c in self.channels] or list(self.channels)

        self.include_uncertainty_features = bool(include_uncertainty_features)

        self.kalman = CausalKalmanFilter(
            channels=self.channels,
            q_level_ratio=q_level_ratio,
            q_bias_ratio=q_bias_ratio,
            bias_decay=bias_decay,
            z_clip=z_clip,
            freeze_on_power_cut=freeze_on_power_cut,
        )
        self.ewma = CausalEWMAMonitor(
            channels=self.channels,
            alert_channels=self.alert_channels,
            lam=lam,
            h=h,
            z_clip=z_clip,
            use_pre_normalized=True,
            input_suffix="_normalized_innovation",
        )
        self.is_fitted_: bool = False

    def fit(self, df_train: pd.DataFrame) -> "KalmanEWMADetector":
        self.kalman.fit(df_train)
        self.ewma.fit(df_train)
        self.is_fitted_ = True
        return self

    def get_feature_names(self) -> List[str]:
        cols: List[str] = []
        for c in self.channels:
            cols.extend(
                [
                    f"{c}_innovation",
                    f"{c}_normalized_innovation",
                    f"{c}_ewma_pos",
                    f"{c}_ewma_neg",
                    f"{c}_monitoring_score",
                ]
            )
            if self.include_uncertainty_features:
                cols.append(f"{c}_innovation_variance")
        return cols

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        if not self.is_fitted_:
            raise RuntimeError("KalmanEWMADetector must be fitted before calling transform().")

        df_kf = self.kalman.transform(df)
        df_ewma = self.ewma.transform(df_kf)
        df_ewma["kalman_ewma_any_alert"] = df_ewma["ewma_any_alert"].to_numpy(dtype=np.int64)
        return df_ewma

    def tune_parameters(
        self,
        df_val: pd.DataFrame,
        lam_candidates: Optional[List[float]] = None,
        l_multipliers: Optional[List[float]] = None,
        max_normal_far: float = 0.02,
    ) -> Dict[str, float]:
        """Runs Kalman once on df_val, then tunes EWMA (lam, h) on normalized innovations."""
        df_kf_val = self.kalman.transform(df_val)
        return self.ewma.tune_parameters(
            df_kf_val,
            lam_candidates=lam_candidates,
            l_multipliers=l_multipliers,
            max_normal_far=max_normal_far,
        )

    def explain_events(self, df_transformed: pd.DataFrame, only_alerts: bool = True) -> pd.DataFrame:
        """
        Produces structured, interpretable diagnostic records for monitoring events.
        """
        target = df_transformed[df_transformed["kalman_ewma_any_alert"] == 1] if only_alerts else df_transformed
        rows = []
        for _, r in target.iterrows():
            # Identify channel with highest monitoring score among alert_channels
            best_ch = max(self.alert_channels, key=lambda c: float(r.get(f"{c}_monitoring_score", 0.0)))
            rows.append(
                {
                    "meter_id": r["meter_id"],
                    "event_timestamp": r["event_timestamp"],
                    "channel": best_ch,
                    "observed": float(r[best_ch]) if pd.notna(r[best_ch]) else np.nan,
                    "predicted": float(r[f"{best_ch}_kalman_pred"]),
                    "innovation": float(r[f"{best_ch}_innovation"]) if pd.notna(r[f"{best_ch}_innovation"]) else np.nan,
                    "normalized_innovation": (
                        float(r[f"{best_ch}_normalized_innovation"])
                        if pd.notna(r[f"{best_ch}_normalized_innovation"])
                        else np.nan
                    ),
                    "ewma_pos": float(r[f"{best_ch}_ewma_pos"]),
                    "ewma_neg": float(r[f"{best_ch}_ewma_neg"]),
                    "innovation_variance": float(r[f"{best_ch}_innovation_variance"]),
                    "monitoring_score": float(r[f"{best_ch}_monitoring_score"]),
                    "threshold_h": self.ewma.h,
                    "lam": self.ewma.lam,
                    "alert": int(r["kalman_ewma_any_alert"]),
                }
            )
        return pd.DataFrame(rows)

    def save(self, path: Path) -> Path:
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, out_path)
        return out_path

    @classmethod
    def load(cls, path: Path) -> "KalmanEWMADetector":
        return joblib.load(Path(path))
