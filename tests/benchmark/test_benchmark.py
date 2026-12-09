"""Unit tests for the benchmark harness (synthetic data, no model files needed)."""

import numpy as np
import pandas as pd
import pytest

from src.benchmark.data import gather_windows, is_sorted, meter_start_index, stratified_subsample
from src.benchmark.metrics import (
    apply_temperature,
    binary_detection,
    fit_temperature,
    hierarchical_predictions,
    meter_bootstrap,
    threshold_for_far,
)
from src.benchmark.rules import rule_labels


def test_stratified_subsample_caps_and_restores_tempered_mix():
    y = np.array([0] * 1000 + [1] * 100 + [2] * 10)
    idx, w = stratified_subsample(y, cap_per_class=50, n_classes=3, weight_alpha=0.5, seed=0)
    kept = np.bincount(y[idx], minlength=3)
    assert kept.tolist() == [50, 50, 10]
    assert np.all(np.diff(idx) > 0)
    # Effective class mass ∝ n_full * balanced**alpha = n_full * (N/(K n_full))**0.5 ∝ sqrt(n_full)
    mass = np.bincount(y[idx], weights=w, minlength=3)
    expected = np.sqrt([1000, 100, 10])
    np.testing.assert_allclose(mass / mass.sum(), expected / expected.sum(), rtol=1e-6)
    assert w.mean() == pytest.approx(1.0, rel=1e-5)


def test_windows_are_causal_and_never_cross_meters():
    meters = np.array(["a"] * 5 + ["b"] * 4, dtype=object)
    channels = np.arange(9, dtype=np.float32)[:, None]
    starts = meter_start_index(meters)
    win = gather_windows(channels, starts, np.arange(9), window=3)[:, :, 0]
    assert win[:, -1].tolist() == list(range(9))  # last step is the row itself
    assert win[5].tolist() == [5, 5, 5]  # first row of meter b: edge padded, never reads meter a
    assert win[7].tolist() == [5, 6, 7]
    assert np.all(win <= np.arange(9)[:, None])  # nothing from the future


def test_is_sorted():
    df = pd.DataFrame({"meter_id": ["a", "a", "b"], "event_timestamp": ["t1", "t2", "t0"]})
    assert is_sorted(df)
    assert not is_sorted(df.iloc[[1, 0, 2]])


def test_hierarchy_picks_group_first_then_class_inside_it():
    classes = ["normal", "normal_export_q2", "tamper_magnetic", "tamper_io_swap", "power_cut"]
    # 'normal' is the single most likely class, but the FALSIFICATION group wins (0.3 + 0.3)
    probs = np.array([[0.35, 0.0, 0.3, 0.3, 0.05]])
    out = hierarchical_predictions(probs, classes)
    assert out["pred_label_tier1"].iloc[0] == "FALSIFICATION_ATTACK"
    assert out["pred_label_25"].iloc[0] in {"tamper_magnetic", "tamper_io_swap"}
    assert out["tier1_confidence"].iloc[0] == pytest.approx(0.6)
    assert out["p_normal"].iloc[0] == pytest.approx(0.35)


def test_temperature_roundtrip():
    rng = np.random.default_rng(0)
    logits = rng.normal(size=(2000, 4)) * 3
    y = logits.argmax(1)
    probs = np.exp(logits) / np.exp(logits).sum(1, keepdims=True)
    t = fit_temperature(probs, y)
    assert 0.3 <= t <= 4.1
    np.testing.assert_allclose(apply_temperature(probs, 1.0), probs)
    np.testing.assert_allclose(apply_temperature(probs, t).sum(1), 1.0)


def test_meter_bootstrap_identical_models_have_zero_delta():
    rng = np.random.default_rng(1)
    meters = np.repeat(np.arange(20), 50)
    y = rng.integers(0, 3, size=len(meters))
    pred = np.where(rng.random(len(y)) < 0.8, y, (y + 1) % 3)
    res = meter_bootstrap(meters, y, {"ref": pred, "same": pred.copy(), "perfect": y}, 3, reference="ref", n_boot=200)
    assert res["same"]["delta_vs_ref"] == 0.0
    assert res["same"]["delta_ci_low"] == 0.0 and res["same"]["delta_ci_high"] == 0.0
    assert res["perfect"]["macro_f1"] == 1.0
    assert res["perfect"]["delta_ci_low"] > 0
    assert res["ref"]["ci_low"] <= res["ref"]["macro_f1"] <= res["ref"]["ci_high"]


def test_binary_detection_episode_rule_and_far():
    meta = pd.DataFrame(
        {
            "meter_id": ["m"] * 12,
            "label_25": ["normal"] * 4 + ["tamper_magnetic"] * 4 + ["normal"] * 4,
            "label_tier1": ["NORMAL"] * 4 + ["FALSIFICATION_ATTACK"] * 4 + ["NORMAL"] * 4,
        }
    )
    flag = np.array([0, 0, 0, 1] + [1, 0, 1, 0] + [0] * 4, dtype=bool)
    out = binary_detection(meta, flag.astype(float), flag)
    assert out["episode_recall"] == 1.0  # 2 of 5 rule holds inside the anomaly
    assert out["row_recall"] == 0.5
    assert out["row_far"] == pytest.approx(1 / 8)
    assert out["auroc"] is not None


def test_threshold_for_far():
    s = np.arange(1000, dtype=float)
    thr = threshold_for_far(s, 0.01)
    assert np.mean(s > thr) == pytest.approx(0.01, abs=0.002)


def _row(**kw):
    base = {
        "voltage_V": 230.0, "frequency_Hz": 50.0, "abs_freq_dev_Hz": 0.0, "neutral_current_A": 3.0,
        "derived_phase_current_A": 3.0, "derived_load_kW": 0.6, "derived_export_kW": 0.0,
        "derived_power_factor": 0.95, "derived_q1_kvar": 0.2, "derived_q2_kvar": 0.0,
        "derived_q3_kvar": 0.0, "derived_q4_kvar": 0.0, "auto_diagnostic": "OK", "breaker_state": "CLOSED",
        "residual_power_kW_ewma_pos": 0.0, "residual_power_kW_ewma_neg": 0.0,
        "residual_power_kW_monitoring_score": 0.0,
    }
    for f in ["mains_power_cut", "magnetic_field_detected", "terminal_cover_opened", "top_cover_opened", "io_swap",
              "phase_neutral_swap", "neutral_disturbance", "power_factor_variation_detected"]:
        base[f] = 0
    base.update(kw)
    return base


@pytest.mark.parametrize(
    "kw,label",
    [
        ({}, "normal"),
        ({"voltage_V": np.nan}, "missing_data"),
        ({"voltage_V": 0.0, "frequency_Hz": 0.0, "breaker_state": "OPEN"}, "power_cut"),
        ({"voltage_V": 0.0, "auto_diagnostic": "ERROR"}, "device_fault"),
        ({"voltage_V": 0.0}, "dropout"),
        ({"voltage_V": 900.0}, "random_corruption"),
        ({"voltage_V": 260.0}, "overvoltage"),
        ({"voltage_V": 190.0}, "undervoltage"),
        ({"magnetic_field_detected": 1}, "tamper_magnetic"),
        ({"top_cover_opened": 1}, "tamper_top_cover"),
        ({"neutral_current_A": 78.0}, "overcurrent"),
        ({"derived_export_kW": 1.5, "derived_q2_kvar": 0.3}, "normal_export_q2"),
        ({"derived_q4_kvar": 0.3, "derived_q1_kvar": 0.0}, "normal_capacitive_q4"),
    ],
)
def test_physics_rules(kw, label):
    X = pd.DataFrame([_row(**kw)])
    assert rule_labels(X, ewma_h=2.5)[0] == label
