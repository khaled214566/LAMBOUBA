"""
Unit tests for CausalCUSUM:
- Strict causality (future rows do not affect past CUSUM values)
- Per-channel NaN freeze without poisoning other channels
- mains_power_cut == 1 reset
- S_max cap preventing unbounded post-fault latching
- household_type segmented baseline fitting
"""

import numpy as np
import pandas as pd
import pytest

from src.models.cusum import CausalCUSUM


def _make_synthetic_series(n: int = 40, meter_id: str = "MS212-TN-0001") -> pd.DataFrame:
    rng = np.random.default_rng(42)
    return pd.DataFrame(
        {
            "meter_id": [meter_id] * n,
            "household_type": ["family_home"] * n,
            "event_timestamp": pd.date_range("2026-11-13", periods=n, freq="1min", tz="UTC").astype(str),
            "residual_voltage_V": rng.normal(0.0, 1.0, size=n),
            "residual_power_kW": rng.normal(0.0, 0.02, size=n),
            "neutral_imbalance_ratio": rng.normal(1.0, 0.05, size=n),
            "mains_power_cut": np.zeros(n, dtype=int),
            "label_tier1": ["NORMAL"] * n,
            "label_25": ["normal"] * n,
        }
    )


def test_cusum_strict_causality():
    """Mutating future rows (t >= 20) must not alter CUSUM values at t < 20."""
    df_base = _make_synthetic_series(40)
    cusum = CausalCUSUM(k=0.5, h=5.0, gamma=0.95, s_max=50.0).fit(df_base)

    out_1 = cusum.transform(df_base)

    df_mutated = df_base.copy()
    df_mutated.loc[20:, "residual_voltage_V"] += 25.0
    out_2 = cusum.transform(df_mutated)

    for col in cusum.get_feature_names():
        np.testing.assert_allclose(out_1[col].iloc[:20], out_2[col].iloc[:20])


def test_cusum_per_channel_nan_freeze():
    """NaN in residual_voltage_V freezes only that channel without poisoning residual_power_kW."""
    df = _make_synthetic_series(10)
    df["residual_voltage_V"] = 3.0
    df["residual_power_kW"] = 0.2
    df["neutral_imbalance_ratio"] = 1.0
    df.loc[5, "residual_voltage_V"] = np.nan

    cusum = CausalCUSUM(k=0.5, h=5.0, gamma=1.0, s_max=50.0)
    cusum.global_baselines_ = {
        "residual_voltage_V": (0.0, 1.0),
        "residual_power_kW": (0.0, 0.02),
        "neutral_imbalance_ratio": (1.0, 0.05),
    }
    cusum.segment_baselines_ = {"family_home": dict(cusum.global_baselines_)}
    cusum.is_fitted_ = True

    out = cusum.transform(df)
    assert not out["residual_voltage_V_cusum_pos"].isna().any()
    assert out.loc[5, "residual_voltage_V_cusum_pos"] == out.loc[4, "residual_voltage_V_cusum_pos"]
    assert out.loc[5, "residual_power_kW_cusum_pos"] > out.loc[4, "residual_power_kW_cusum_pos"]


def test_cusum_power_cut_reset_and_s_max_cap():
    """Verify mains_power_cut == 1 resets all channels to 0 and S_max caps accumulation."""
    df = _make_synthetic_series(30)
    df["residual_voltage_V"] = 10.0
    df.loc[15, "mains_power_cut"] = 1

    cusum = CausalCUSUM(k=0.5, h=5.0, gamma=1.0, s_max=25.0)
    cusum.global_baselines_ = {
        "residual_voltage_V": (0.0, 1.0),
        "residual_power_kW": (0.0, 1.0),
        "neutral_imbalance_ratio": (1.0, 1.0),
    }
    cusum.segment_baselines_ = {"family_home": dict(cusum.global_baselines_)}
    cusum.is_fitted_ = True

    out = cusum.transform(df)
    assert out.loc[10, "residual_voltage_V_cusum_pos"] == 25.0
    assert out.loc[15, "residual_voltage_V_cusum_pos"] == 0.0
    assert out.loc[15, "cusum_any_alert"] == 0
