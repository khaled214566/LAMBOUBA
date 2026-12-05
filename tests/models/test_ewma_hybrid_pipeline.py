"""
Unified Model Test Suite for CausalEWMAMonitor + HybridXGBoostDetector:
- Strict causality (future observations do not alter past EWMA outputs)
- Meter isolation and deterministic row-order invariance
- Per-channel NaN freeze without poisoning other channels
- Numerical stability on constant / zero-variance inputs
- HybridXGBoostDetector fit/predict, hierarchical consistency, feature hygiene, and save/load parity
"""

import numpy as np
import pandas as pd
import pytest

from src.data.config import PROCESSED_DATA_DIR, TIER1_TARGET_MAP
from src.models.ewma_monitor import CausalEWMAMonitor
from src.models.xgboost_hybrid import HybridXGBoostDetector, NON_FEATURE_COLS


def _make_synthetic_two_meters(n: int = 40) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    ts = pd.date_range("2026-11-13", periods=n, freq="1min", tz="UTC").astype(str)
    dfs = []
    for mid in ["MS212-TN-0001", "MS212-TN-0002"]:
        dfs.append(
            pd.DataFrame(
                {
                    "record_id": np.arange(n) + (0 if mid.endswith("1") else 1000),
                    "meter_id": [mid] * n,
                    "household_type": ["family_home"] * n,
                    "event_timestamp": ts,
                    "residual_voltage_V": rng.normal(0.0, 1.0, size=n),
                    "residual_power_kW": rng.normal(0.0, 0.025, size=n),
                    "neutral_imbalance_ratio": rng.normal(1.0, 0.03, size=n),
                    "label_tier1": ["NORMAL"] * n,
                    "label_25": ["normal"] * n,
                }
            )
        )
    return pd.concat(dfs, ignore_index=True)


def test_ewma_strict_causality():
    df = _make_synthetic_two_meters(40)
    ewma = CausalEWMAMonitor(lam=0.20, h=1.0).fit(df)
    out_1 = ewma.transform(df)

    df_mut = df.copy()
    mask_future = (df_mut["meter_id"] == "MS212-TN-0001") & (df_mut["record_id"] >= 20)
    df_mut.loc[mask_future, "residual_power_kW"] += 0.50
    out_2 = ewma.transform(df_mut)

    m1_past = (out_1["meter_id"] == "MS212-TN-0001") & (out_1["record_id"] < 20)
    for col in ewma.get_feature_names() + ["ewma_any_alert"]:
        np.testing.assert_allclose(out_1.loc[m1_past, col], out_2.loc[m1_past, col])


def test_ewma_meter_isolation_and_deterministic_ordering():
    df = _make_synthetic_two_meters(30)
    ewma = CausalEWMAMonitor(lam=0.20, h=1.0).fit(df)
    out_base = ewma.transform(df)

    df_mut = df.copy()
    df_mut.loc[df_mut["meter_id"] == "MS212-TN-0002", "residual_power_kW"] += 5.0
    out_mut = ewma.transform(df_mut)
    m1 = out_base["meter_id"] == "MS212-TN-0001"
    for col in ewma.get_feature_names():
        np.testing.assert_allclose(out_base.loc[m1, col], out_mut.loc[m1, col])

    df_shuf = df.sample(frac=1.0, random_state=7).reset_index(drop=True)
    out_shuf = ewma.transform(df_shuf).sort_values("record_id").reset_index(drop=True)
    out_sorted = out_base.sort_values("record_id").reset_index(drop=True)
    for col in ewma.get_feature_names() + ["ewma_any_alert"]:
        np.testing.assert_allclose(out_sorted[col], out_shuf[col])


def test_ewma_per_channel_nan_freeze_and_stability():
    df = _make_synthetic_two_meters(15)
    df = df[df["meter_id"] == "MS212-TN-0001"].copy().reset_index(drop=True)
    df["residual_voltage_V"] = 3.0
    df["residual_power_kW"] = 0.25
    df["neutral_imbalance_ratio"] = 1.0
    df.loc[5, "residual_voltage_V"] = np.nan

    ewma = CausalEWMAMonitor(lam=0.20, h=0.50)
    ewma.global_baselines_ = {
        "residual_voltage_V": (0.0, 1.0),
        "residual_power_kW": (0.0, 0.025),
        "neutral_imbalance_ratio": (1.0, 0.03),
    }
    ewma.segment_baselines_ = {"family_home": dict(ewma.global_baselines_)}
    ewma.is_fitted_ = True

    out = ewma.transform(df)
    for col in ewma.get_feature_names():
        assert np.isfinite(out[col]).all()
    assert out.loc[5, "residual_voltage_V_ewma_pos"] == out.loc[4, "residual_voltage_V_ewma_pos"]
    assert out.loc[5, "residual_power_kW_ewma_pos"] > out.loc[4, "residual_power_kW_ewma_pos"]


@pytest.fixture(scope="module")
def sampled_splits():
    df_train = pd.read_parquet(PROCESSED_DATA_DIR / "train.parquet").iloc[:6000].copy()
    df_val = pd.read_parquet(PROCESSED_DATA_DIR / "val.parquet").iloc[:2000].copy()
    seen_classes = set(df_train["label_25"].unique())
    df_val = df_val[df_val["label_25"].isin(seen_classes)].reset_index(drop=True)
    return df_train, df_val


def test_hybrid_ewma_detector_fit_predict_and_roundtrip(sampled_splits, tmp_path):
    df_train, df_val = sampled_splits

    detector = HybridXGBoostDetector(n_estimators=20, max_depth=4)
    detector.fit(df_train, df_val=df_val, early_stopping_rounds=10, tune_ewma=True)

    assert len(NON_FEATURE_COLS.intersection(set(detector.feature_cols_))) == 0
    assert "is_missing_telemetry" in detector.feature_cols_
    for e_feat in detector.ewma.get_feature_names():
        assert e_feat in detector.feature_cols_

    preds = detector.predict(df_val)
    assert len(preds) == len(df_val)
    assert set(preds.columns) == {
        "pred_label_tier1",
        "pred_label_25",
        "tier1_confidence",
        "label_25_confidence",
        "ewma_any_alert",
    }

    mapped_tier1 = preds["pred_label_25"].map(TIER1_TARGET_MAP)
    assert (mapped_tier1 == preds["pred_label_tier1"]).all()

    save_dir = tmp_path / "hybrid_ewma_bundle"
    detector.save(save_dir)
    loaded = HybridXGBoostDetector.load(save_dir)
    preds_loaded = loaded.predict(df_val)

    assert (preds["pred_label_25"] == preds_loaded["pred_label_25"]).all()
    assert (preds["pred_label_tier1"] == preds_loaded["pred_label_tier1"]).all()
    np.testing.assert_allclose(preds["tier1_confidence"], preds_loaded["tier1_confidence"])
