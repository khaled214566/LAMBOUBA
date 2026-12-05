"""
EnergyMind Tunisia — Physics-Informed Feature Matrix
====================================================
The single implementation of the derived-feature set.

It was extracted verbatim from ``DatasetPartitioner.build_processed_ml_matrices``
so that a second dataset (a larger regenerated run, for instance) can be
partitioned without the feature definitions being copied and allowed to drift.
``partitioner.py`` now calls this module, so there is exactly one definition of
``derived_load_kW``, the residuals and the rolling windows.

Two invariants callers must respect:

* Rows must be **sorted by** ``(meter_id, record_id)``. The grouped rolling
  statistics are realigned positionally, which is only valid on sorted input.
* Rolling windows are **causal** — ``min_periods=1`` and no centring — so no
  feature can see the future of its own meter.
"""

from __future__ import annotations

from typing import List

import numpy as np
import pandas as pd

from src.data.config import TIER1_TARGET_MAP


#: The columns a processed split carries: identifiers, every feature, both targets.
FEATURE_EXPORT_COLUMNS: List[str] = [
    "record_id",
    "meter_id",
    "event_timestamp",
    "feeder_id",
    "phase",
    "distance_from_transformer_m",
    "household_type",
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
    "voltage_roll_mean_15m",
    "voltage_roll_std_15m",
    "load_roll_mean_15m",
    "load_roll_std_15m",
    "residual_power_roll_mean_15m",
    "neutral_imbalance_roll_mean_15m",
    "telecom_latency_s",
    "sin_time",
    "cos_time",
    "day_of_week",
    "is_weekend",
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
    "breaker_state",
    "auto_diagnostic",
    "quality_flags",
    "label_25",
    "label_tier1",
]


def compute_feature_matrix(df_all: pd.DataFrame) -> pd.DataFrame:
    """
    Adds every derived feature and the dual target columns, in place-ish.

    Returns the same frame, sorted by ``(meter_id, record_id)`` and extended
    with the columns listed in :data:`FEATURE_EXPORT_COLUMNS`.
    """
    # Sort deterministically by meter_id and record_id
    df_all = df_all.sort_values(["meter_id", "record_id"]).reset_index(drop=True)
    grp = df_all.groupby("meter_id")

    # 0. Actual per-meter time step in hours (handles irregular intervals / dropouts)
    ts = pd.to_datetime(df_all["event_timestamp"], format="ISO8601")
    dt_hours = (
        df_all.assign(_ts=ts)
        .groupby("meter_id")["_ts"]
        .diff()
        .dt.total_seconds()
        .div(3600.0)
        .fillna(1.0 / 60.0)
        .clip(lower=1e-4)
    )

    # 1. Active & Per-Quadrant Reactive Power deltas normalized by dt_hours
    delta_p = grp["active_import_kWh"].diff().clip(lower=0.0).fillna(0.0)
    df_all["derived_load_kW"] = delta_p / dt_hours

    delta_export = grp["active_export_kWh"].diff().clip(lower=0.0).fillna(0.0)
    df_all["derived_export_kW"] = delta_export / dt_hours

    for q_idx in (1, 2, 3, 4):
        q_col = f"reactive_Q{q_idx}_kvarh"
        delta_qi = grp[q_col].diff().clip(lower=0.0).fillna(0.0)
        df_all[f"derived_q{q_idx}_kvar"] = delta_qi / dt_hours

    df_all["derived_reactive_kvar"] = (
        df_all["derived_q1_kvar"]
        + df_all["derived_q2_kvar"]
        + df_all["derived_q3_kvar"]
        + df_all["derived_q4_kvar"]
    )

    # Net active power magnitude (import + export) for apparent power & PF
    net_active_kW = df_all["derived_load_kW"] + df_all["derived_export_kW"]
    df_all["derived_apparent_kVA"] = np.sqrt(
        net_active_kW ** 2 + df_all["derived_reactive_kvar"] ** 2
    )
    df_all["derived_power_factor"] = np.where(
        df_all["derived_apparent_kVA"] > 1e-4,
        net_active_kW / df_all["derived_apparent_kVA"],
        1.0,
    ).clip(0.0, 1.0)

    # 2. Derived Phase Current (including PV export) & Neutral Imbalance Ratio
    denom = df_all["voltage_V"].fillna(230.0) * df_all["derived_power_factor"]
    df_all["derived_phase_current_A"] = np.where(
        denom > 1.0,
        (net_active_kW * 1000.0) / denom,
        0.0,
    )
    df_all["neutral_imbalance_ratio"] = df_all["neutral_current_A"].fillna(0.0) / np.maximum(
        df_all["derived_phase_current_A"], 0.1
    )

    # 3. Physical Residuals
    # Radial line drop estimation: V_drop = (distance * 0.0003) * I_phase
    approx_v_drop = (df_all["distance_from_transformer_m"] * 0.0003) * df_all["derived_phase_current_A"]
    expected_v = 230.0 - approx_v_drop
    df_all["residual_voltage_V"] = df_all["voltage_V"].fillna(230.0) - expected_v

    # Independent power balance residual: measured net active power vs neutral-current estimate
    p_from_neutral_kW = (
        df_all["voltage_V"].fillna(230.0)
        * df_all["neutral_current_A"].fillna(0.0)
        * df_all["derived_power_factor"]
    ) / 1000.0
    df_all["residual_power_kW"] = net_active_kW - p_from_neutral_kW

    # Symmetric frequency deviation magnitude
    df_all["abs_freq_dev_Hz"] = (df_all["frequency_Hz"] - 50.0).abs()

    # 4. Multi-Scale 15-Minute Rolling Stats (15 observations per meter)
    df_all["voltage_roll_mean_15m"] = (
        grp["voltage_V"].rolling(window=15, min_periods=1).mean().reset_index(drop=True)
    )
    df_all["voltage_roll_std_15m"] = (
        grp["voltage_V"].rolling(window=15, min_periods=1).std().fillna(0.0).reset_index(drop=True)
    )
    df_all["load_roll_mean_15m"] = (
        grp["derived_load_kW"].rolling(window=15, min_periods=1).mean().reset_index(drop=True)
    )
    df_all["load_roll_std_15m"] = (
        grp["derived_load_kW"].rolling(window=15, min_periods=1).std().fillna(0.0).reset_index(drop=True)
    )
    df_all["residual_power_roll_mean_15m"] = (
        grp["residual_power_kW"].rolling(window=15, min_periods=1).mean().reset_index(drop=True)
    )
    df_all["neutral_imbalance_roll_mean_15m"] = (
        grp["neutral_imbalance_ratio"].rolling(window=15, min_periods=1).mean().reset_index(drop=True)
    )

    # 5. Cyclic Time & Latency
    hour_frac = ts.dt.hour + ts.dt.minute / 60.0
    df_all["sin_time"] = np.sin(2 * np.pi * hour_frac / 24.0)
    df_all["cos_time"] = np.cos(2 * np.pi * hour_frac / 24.0)
    df_all["day_of_week"] = ts.dt.dayofweek
    df_all["is_weekend"] = (ts.dt.dayofweek >= 5).astype(np.int8)

    # Ingestion latency in seconds
    ts_ingest = pd.to_datetime(df_all["ingest_timestamp"], format="ISO8601")
    df_all["telecom_latency_s"] = (ts_ingest - ts).dt.total_seconds().clip(lower=0.0)

    # 6. Dual Target Labels
    df_all["label_25"] = df_all["label"]
    df_all["label_tier1"] = df_all["label"].map(TIER1_TARGET_MAP).fillna("UNKNOWN")

    return df_all
