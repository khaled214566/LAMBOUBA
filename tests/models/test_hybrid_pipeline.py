"""
Integration tests for HybridXGBoostDetector:
- Single-pass fit/predict on sampled real Parquet data
- Hierarchical consistency (pred_label_25 always belongs to pred_label_tier1)
- Exclusion of meter_id / record_id / cusum_any_alert from XGBoost features
- Save / Load roundtrip parity
"""

import numpy as np
import pandas as pd
import pytest

from src.data.config import PROCESSED_DATA_DIR, TIER1_TARGET_MAP
from src.models.xgboost_hybrid import HybridXGBoostDetector, NON_FEATURE_COLS


@pytest.fixture(scope="module")
def sampled_splits():
    """Load small stratified-like slice from train and val Parquet files."""
    df_train = pd.read_parquet(PROCESSED_DATA_DIR / "train.parquet").iloc[:6000].copy()
    df_val = pd.read_parquet(PROCESSED_DATA_DIR / "val.parquet").iloc[:2000].copy()
    # Filter val to classes seen in the 6000-row train slice for unit test stability
    seen_classes = set(df_train["label_25"].unique())
    df_val = df_val[df_val["label_25"].isin(seen_classes)].reset_index(drop=True)
    return df_train, df_val


def test_hybrid_detector_fit_predict_and_consistency(sampled_splits, tmp_path):
    df_train, df_val = sampled_splits

    detector = HybridXGBoostDetector(n_estimators=20, max_depth=4)
    detector.fit(df_train, df_val=df_val, early_stopping_rounds=10, tune_cusum_h=True)

    # Verify non-feature columns are strictly excluded
    assert len(NON_FEATURE_COLS.intersection(set(detector.feature_cols_))) == 0
    assert "is_missing_telemetry" in detector.feature_cols_
    for c_feat in detector.cusum.get_feature_names():
        assert c_feat in detector.feature_cols_

    preds = detector.predict(df_val)
    assert len(preds) == len(df_val)
    assert set(preds.columns) == {
        "pred_label_tier1",
        "pred_label_25",
        "tier1_confidence",
        "label_25_confidence",
        "cusum_any_alert",
    }

    # Verify strict hierarchical consistency between pred_label_25 and pred_label_tier1
    mapped_tier1 = preds["pred_label_25"].map(TIER1_TARGET_MAP)
    assert (mapped_tier1 == preds["pred_label_tier1"]).all()

    # Save & Load roundtrip parity
    save_dir = tmp_path / "hybrid_bundle"
    detector.save(save_dir)
    loaded = HybridXGBoostDetector.load(save_dir)
    preds_loaded = loaded.predict(df_val)

    assert (preds["pred_label_25"] == preds_loaded["pred_label_25"]).all()
    assert (preds["pred_label_tier1"] == preds_loaded["pred_label_tier1"]).all()
    np.testing.assert_allclose(preds["tier1_confidence"], preds_loaded["tier1_confidence"])
