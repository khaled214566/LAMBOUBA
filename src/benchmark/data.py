"""
Shared data preparation for the benchmark.

All challengers see exactly what the deployed detector sees:

* **Tabular models** get the deployed detector's 50 features, built with the
  deployed, already-fitted ``CausalEWMAMonitor`` (fitted on train only), so the
  EWMA residual features are identical across models.
* **Sequence models** get causal windows of the last ``W`` minutes of raw
  telemetry per meter (no rolling or EWMA features): they must learn their own
  temporal aggregation.

Training budget: classical models cannot all fit 2.25 M rows in reasonable CPU
time, so every challenger trains on the *same* class-stratified subsample. The
sample weights restore the full-data class mix and then apply the deployed
recipe's tempered balancing (``w_c = balanced_c ** alpha``), so the effective
training objective matches the deployed detector's in expectation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from src.data.config import PROJECT_ROOT, TIER1_TARGET_MAP

V5_PROCESSED_DIR = PROJECT_ROOT / "data" / "v5" / "processed"
V5_MODEL_DIR = PROJECT_ROOT / "models" / "hybrid_xgb_ewma_v5"

NORMAL_TIER1 = "NORMAL"

# Raw per-minute channels given to the sequence models. Residuals are kept
# because they are per-row generator outputs available to every model at time t;
# rolling means and EWMA statistics are left out on purpose.
SEQ_NUMERIC_CHANNELS: List[str] = [
    "voltage_V",
    "frequency_Hz",
    "abs_freq_dev_Hz",
    "neutral_current_A",
    "derived_load_kW",
    "derived_export_kW",
    "derived_q1_kvar",
    "derived_q2_kvar",
    "derived_q3_kvar",
    "derived_q4_kvar",
    "derived_reactive_kvar",
    "derived_apparent_kVA",
    "derived_power_factor",
    "derived_phase_current_A",
    "neutral_imbalance_ratio",
    "residual_voltage_V",
    "residual_power_kW",
    "telecom_latency_s",
]
SEQ_BINARY_CHANNELS: List[str] = [
    "sin_time",
    "cos_time",
    "voltage_interruptions",
    "voltage_restorations",
    "power_factor_variation_detected",
    "magnetic_field_detected",
    "top_cover_opened",
    "terminal_cover_opened",
    "io_swap",
    "phase_neutral_swap",
    "mains_power_cut",
    "neutral_disturbance",
]


@dataclass
class TabularSplit:
    """One split, as frame (for GBM libraries) and as dense float matrix."""

    name: str
    meta: pd.DataFrame  # meter_id, event_timestamp, label_25, label_tier1
    X_frame: pd.DataFrame  # deployed features, categoricals as pandas Categorical
    X_dense: np.ndarray  # float32, one-hot categoricals, NaN imputed
    y: np.ndarray  # int class index into classes
    ewma_alert: np.ndarray  # deployed monitor alert (model independent)


@dataclass
class DenseEncoder:
    """One-hot + median imputation, fitted on training rows only."""

    numeric_cols: List[str] = field(default_factory=list)
    categorical_vocab: Dict[str, List[str]] = field(default_factory=dict)
    medians: Dict[str, float] = field(default_factory=dict)

    def fit(self, X: pd.DataFrame, categorical_vocab: Dict[str, List[str]]) -> "DenseEncoder":
        self.categorical_vocab = {k: list(v) for k, v in categorical_vocab.items() if k in X.columns}
        self.numeric_cols = [c for c in X.columns if c not in self.categorical_vocab]
        med = X[self.numeric_cols].median(numeric_only=True)
        self.medians = {c: float(med.get(c, 0.0)) if pd.notna(med.get(c, np.nan)) else 0.0 for c in self.numeric_cols}
        return self

    @property
    def feature_names(self) -> List[str]:
        names = list(self.numeric_cols)
        for col, cats in self.categorical_vocab.items():
            names += [f"{col}={c}" for c in cats]
        return names

    def transform(self, X: pd.DataFrame) -> np.ndarray:
        parts = [X[self.numeric_cols].astype(np.float64).fillna(self.medians).to_numpy(np.float32)]
        for col, cats in self.categorical_vocab.items():
            s = X[col].astype(str).to_numpy()
            parts.append(np.stack([(s == c) for c in cats], axis=1).astype(np.float32))
        return np.concatenate(parts, axis=1)


def tier1_of(classes: Sequence[str]) -> np.ndarray:
    return np.array([TIER1_TARGET_MAP.get(c, "UNKNOWN") for c in classes], dtype=object)


def load_split_frame(name: str, processed_dir: Path = V5_PROCESSED_DIR) -> pd.DataFrame:
    df = pd.read_parquet(processed_dir / f"{name}.parquet")
    # Episode logic and the window builder need (meter, time) order.
    if not is_sorted(df):
        df = df.sort_values(["meter_id", "event_timestamp"], kind="mergesort")
    return df.reset_index(drop=True)


def is_sorted(df: pd.DataFrame) -> bool:
    """True when rows are ordered by meter_id, then strictly by event_timestamp."""
    if len(df) < 2:
        return True
    m = df["meter_id"].astype(str).to_numpy()
    t = df["event_timestamp"].astype(str).to_numpy()
    same = m[1:] == m[:-1]
    return not (np.any(m[1:][~same] < m[:-1][~same]) or np.any(t[1:][same] <= t[:-1][same]))


def build_tabular_split(detector, df: pd.DataFrame, name: str, classes: Sequence[str], encoder: DenseEncoder) -> TabularSplit:
    """Applies the deployed EWMA monitor and feature schema to one split."""
    df_ewma = detector.ewma.transform(df)
    X = detector._prepare_features(df_ewma, fit_schema=False)
    cls_index = {c: i for i, c in enumerate(classes)}
    y = np.array([cls_index[c] for c in df["label_25"].astype(str)], dtype=np.int64)
    meta = df[["meter_id", "event_timestamp", "label_25", "label_tier1"]].copy()
    return TabularSplit(
        name=name,
        meta=meta,
        X_frame=X,
        X_dense=encoder.transform(X) if encoder.numeric_cols else np.empty((len(df), 0), np.float32),
        y=y,
        ewma_alert=df_ewma["ewma_any_alert"].to_numpy(),
    )


def stratified_subsample(
    y: np.ndarray,
    cap_per_class: int,
    n_classes: int,
    weight_alpha: float = 0.5,
    seed: int = 42,
):
    """
    Picks at most ``cap_per_class`` rows per class and returns (indices, weights).

    Weight of a kept row of class c:
        (n_c_full / n_c_kept) * (N / (K * n_c_full)) ** alpha
    i.e. undo the subsampling, then apply the deployed tempered balancing.
    Weights are rescaled to mean 1.
    """
    rng = np.random.default_rng(seed)
    counts_full = np.bincount(y, minlength=n_classes)
    present = counts_full > 0
    n_total = int(counts_full.sum())
    k_present = int(present.sum())

    keep: List[np.ndarray] = []
    for c in np.flatnonzero(present):
        idx = np.flatnonzero(y == c)
        if len(idx) > cap_per_class:
            idx = rng.choice(idx, size=cap_per_class, replace=False)
        keep.append(idx)
    idx = np.sort(np.concatenate(keep))

    counts_kept = np.bincount(y[idx], minlength=n_classes)
    with np.errstate(divide="ignore", invalid="ignore"):
        undo = np.where(counts_kept > 0, counts_full / np.maximum(counts_kept, 1), 0.0)
        balanced = np.where(counts_full > 0, n_total / (k_present * np.maximum(counts_full, 1)), 0.0)
    per_class = undo * np.power(balanced, weight_alpha)
    w = per_class[y[idx]]
    w = w / w.mean()
    return idx, w.astype(np.float32)


# ── Sequence windows ──────────────────────────────────────────────────────────


@dataclass
class SequenceScaler:
    """Robust (median / IQR) scaling fitted on NORMAL training rows."""

    center: Optional[np.ndarray] = None
    scale: Optional[np.ndarray] = None

    def fit(self, raw: np.ndarray) -> "SequenceScaler":
        self.center = np.nanmedian(raw, axis=0)
        q75, q25 = np.nanpercentile(raw, [75, 25], axis=0)
        iqr = q75 - q25
        std = np.nanstd(raw, axis=0)
        self.scale = np.where(iqr > 1e-6, iqr, np.where(std > 1e-6, std, 1.0))
        self.center = np.nan_to_num(self.center)
        return self

    def transform(self, raw: np.ndarray) -> np.ndarray:
        z = (raw - self.center) / self.scale
        z = np.clip(np.nan_to_num(z, nan=0.0), -20.0, 20.0)
        return z.astype(np.float32)


def raw_sequence_matrix(df: pd.DataFrame) -> np.ndarray:
    """Numeric channels (unscaled) for the sequence scaler."""
    return df[SEQ_NUMERIC_CHANNELS].to_numpy(np.float64)


def sequence_channels(df: pd.DataFrame, scaler: SequenceScaler) -> np.ndarray:
    """(N, C) per-row channel matrix: scaled numeric + binary/state channels."""
    num = scaler.transform(raw_sequence_matrix(df))
    binary = df[SEQ_BINARY_CHANNELS].astype(np.float32).fillna(0.0).to_numpy(np.float32)
    binary[:, 2:4] = np.clip(binary[:, 2:4], 0, 1)  # interruption counters → on/off
    extra = np.stack(
        [
            df["voltage_V"].isna().to_numpy(np.float32),
            (df["breaker_state"].astype(str) == "OPEN").to_numpy(np.float32),
            (df["auto_diagnostic"].astype(str) == "WARNING").to_numpy(np.float32),
            (df["auto_diagnostic"].astype(str) == "ERROR").to_numpy(np.float32),
            (df["auto_diagnostic"].astype(str) == "ALARM").to_numpy(np.float32),
        ],
        axis=1,
    )
    return np.concatenate([num, binary, extra], axis=1)


def meter_start_index(meter_ids: np.ndarray) -> np.ndarray:
    """For each row, the index of the first row of its meter (data sorted by meter)."""
    m = np.asarray(meter_ids, dtype=object)
    boundary = np.ones(len(m), dtype=bool)
    boundary[1:] = m[1:] != m[:-1]
    starts = np.flatnonzero(boundary)
    return starts[np.cumsum(boundary) - 1]


def gather_windows(channels: np.ndarray, starts: np.ndarray, rows: np.ndarray, window: int) -> np.ndarray:
    """
    Causal windows (len(rows), window, C): rows [t-window+1 .. t] of the same
    meter. Minutes before the meter's first row repeat that first row (edge
    padding), so no window ever reads another meter or the future.
    """
    offsets = np.arange(-window + 1, 1)
    idx = rows[:, None] + offsets[None, :]
    idx = np.maximum(idx, starts[rows][:, None])
    return channels[idx]
