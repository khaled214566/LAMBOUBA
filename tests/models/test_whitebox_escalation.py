"""Tests for the 4 white-box escalation architectures and two-tier technician report."""

from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from src.data.config import MODELS_DIR
from src.models.technician_report import (
    generate_technician_report,
    render_report_html,
    render_report_markdown,
)
from src.models.whitebox_escalation_core import (
    EscalationConfig,
    WhiteBoxEscalatedDetector,
)
from src.models.whitebox_escalators import (
    CalibratedScorecardEscalator,
    PhysicsEwmaRuleEngine,
    PrototypeCaseMatcherEscalator,
    ShallowDecisionTreeEscalator,
)
from src.models.xgboost_hybrid import HybridXGBoostDetector


def _make_synthetic_meter_df(n_rows: int = 30) -> pd.DataFrame:
    ts = pd.date_range("2026-11-20T10:00:00Z", periods=n_rows, freq="1min")
    df = pd.DataFrame(
        {
            "record_id": [f"R-{i}" for i in range(n_rows)],
            "meter_id": ["MS212-TN-0008"] * n_rows,
            "event_timestamp": ts,
            "feeder_id": ["F1"] * n_rows,
            "phase": ["A"] * n_rows,
            "distance_from_transformer_m": [120.0] * n_rows,
            "household_type": ["residential"] * n_rows,
            "active_import_kWh": np.linspace(100.0, 102.0, n_rows),
            "active_export_kWh": np.zeros(n_rows),
            "reactive_Q1_kvarh": np.linspace(10.0, 10.2, n_rows),
            "reactive_Q2_kvarh": np.zeros(n_rows),
            "reactive_Q3_kvarh": np.zeros(n_rows),
            "reactive_Q4_kvarh": np.zeros(n_rows),
            "tariff_register": ["T1"] * n_rows,
            "voltage_V": np.full(n_rows, 230.0),
            "frequency_Hz": np.full(n_rows, 50.0),
            "neutral_current_A": np.full(n_rows, 5.0),
            "voltage_interruptions": np.zeros(n_rows, dtype=int),
            "voltage_restorations": np.zeros(n_rows, dtype=int),
            "power_factor_variation_detected": np.zeros(n_rows, dtype=int),
            "magnetic_field_detected": np.zeros(n_rows, dtype=int),
            "top_cover_opened": [0] * (n_rows - 3) + [1, 1, 1],
            "terminal_cover_opened": np.zeros(n_rows, dtype=int),
            "io_swap": np.zeros(n_rows, dtype=int),
            "phase_neutral_swap": np.zeros(n_rows, dtype=int),
            "mains_power_cut": np.zeros(n_rows, dtype=int),
            "neutral_disturbance": np.zeros(n_rows, dtype=int),
            "breaker_state": ["CLOSED"] * n_rows,
            "auto_diagnostic": ["OK"] * (n_rows - 3) + ["WARNING", "WARNING", "WARNING"],
            "residual_voltage_V": np.zeros(n_rows),
            "residual_power_kW": np.linspace(0.01, 0.45, n_rows),
            "neutral_imbalance_ratio": np.full(n_rows, 0.02),
            "label_25": ["normal"] * (n_rows - 3) + ["tamper_top_cover"] * 3,
            "label_tier1": ["NORMAL"] * (n_rows - 3) + ["FALSIFICATION_ATTACK"] * 3,
        }
    )
    return df


@pytest.mark.parametrize(
    "esc_cls",
    [
        PhysicsEwmaRuleEngine,
        ShallowDecisionTreeEscalator,
        CalibratedScorecardEscalator,
        PrototypeCaseMatcherEscalator,
    ],
)
def test_whitebox_escalator_end_to_end_and_report(esc_cls):
    det = HybridXGBoostDetector.load(MODELS_DIR / "hybrid_xgb_ewma")
    # Build minimal synthetic episode table matching B_ewma columns
    # Use real B_ewma only for feature schema if available; construct synthetic feature rows
    from src.models.whitebox_escalation_core import WINDOW_FEATURE_NAMES

    rng = np.random.default_rng(42)
    n_ep = 60
    X_ep = pd.DataFrame(rng.normal(0.0, 0.3, size=(n_ep, len(WINDOW_FEATURE_NAMES))), columns=list(WINDOW_FEATURE_NAMES))
    y_ep = np.array(["normal"] * 30 + ["meter_drift"] * 15 + ["tamper_top_cover"] * 15, dtype=object)
    X_ep.loc[30:44, "ewma_pwr_score"] = 3.5
    X_ep.loc[30:44, "ewma_pwr_slope_15m"] = 0.25
    X_ep.loc[45:59, "flag_top_cover_any_15m"] = 1.0

    bp_val = pd.DataFrame(
        {
            "pred_label_25": y_ep,
            "pred_label_tier1": ["NORMAL"] * 30 + ["DATA_QUALITY_ISSUE"] * 15 + ["FALSIFICATION_ATTACK"] * 15,
            "tier1_confidence": [0.95] * n_ep,
            "label_25_confidence": [0.92] * n_ep,
            "ewma_any_alert": [0] * 30 + [1] * 30,
        }
    )

    esc = esc_cls()
    esc.fit(X_ep, y_ep, X_ep, y_ep, bp_val, ewma_h=det.ewma.h, ewma_lam=det.ewma.lam)
    assert len(esc.get_thresholds()) >= 1

    decision = esc.predict_episode(
        feat_row=X_ep.iloc[35],
        base_label_25="normal",
        base_label_tier1="NORMAL",
        base_t1_conf=0.72,
        base_25_conf=0.68,
        triggers=["low_confidence", "ewma_disagreement"],
        top_shap=[{"feature": "residual_power_kW", "value": 0.42, "shap_contribution": 0.85}],
    )
    assert decision.architecture_name == esc.name
    assert len(decision.classification_trace) >= 1
    assert len(decision.thresholds_used) >= 1
    assert decision.counterfactual

    # Verify two-tier report generation
    from src.models.whitebox_escalation_core import EpisodeSummary

    ep_detail = {
        "summary": EpisodeSummary(
            episode_id="EP-TEST-00001",
            meter_id="MS212-TN-0008",
            timestamp="2026-11-20T10:15:00Z",
            final_label_25=decision.label_25,
            final_label_tier1=decision.label_tier1,
            baseline_label_25="normal",
            was_overridden=decision.label_25 != "normal",
            architecture_name=decision.architecture_name,
            confidence=decision.confidence,
            triggers=["low_confidence", "ewma_disagreement"],
            one_line_summary="Test summary",
            top_driver="residual_power_kW",
        ),
        "decision": decision,
        "window_df": _make_synthetic_meter_df(15),
        "triggers": ["low_confidence", "ewma_disagreement"],
        "baseline": {
            "pred_label_25": "normal",
            "pred_label_tier1": "NORMAL",
            "tier1_confidence": 0.72,
            "label_25_confidence": 0.68,
        },
    }

    report = generate_technician_report(ep_detail)
    assert report["llm_polished"] is False
    for key in [
        "section_1_verdict",
        "section_2_why_classified",
        "section_3_why_thresholds",
        "section_4_causal_timeline_15m",
        "section_5_counterfactual_margin",
        "section_6_field_checklist",
    ]:
        assert key in report

    md = render_report_markdown(report)
    html_out = render_report_html(report)
    assert "Technician Field Report" in md
    assert "<html" in html_out


def test_escalation_service_two_tier_and_persistence(tmp_path: Path):
    from src.models.escalation_service import EscalationService

    det = HybridXGBoostDetector.load(MODELS_DIR / "hybrid_xgb_ewma")
    esc = PhysicsEwmaRuleEngine()
    wrapper = WhiteBoxEscalatedDetector(det, esc, EscalationConfig())
    svc = EscalationService(wrapper)

    df_synth = _make_synthetic_meter_df(20)
    for col in det.feature_cols_:
        if col not in df_synth.columns and col != "is_missing_telemetry":
            df_synth[col] = 0.0
    preds_df, summaries = svc.score_batch(df_synth, compute_shap_on_anchor=True)
    assert len(preds_df) == 20
    assert len(summaries) >= 1

    ep_id = summaries[0]["episode_id"]
    rep_md = svc.generate_report(ep_id, output_format="markdown")
    assert ep_id in rep_md

    saved_path = svc.save_escalator(tmp_path / "opt1.joblib")
    reloaded = EscalationService.from_saved(MODELS_DIR / "hybrid_xgb_ewma", saved_path)
    assert reloaded.detector.escalator.name == "option_1_physics_rules"


def test_low_purity_leaf_never_claims_confirmation():
    from sklearn.tree import DecisionTreeClassifier
    from src.models.whitebox_escalators import ShallowDecisionTreeEscalator

    esc = ShallowDecisionTreeEscalator()
    esc.tree = DecisionTreeClassifier(max_depth=1).fit([[0], [0], [0], [1]], ["constant_bias", "normal", "meter_drift", "normal"])
    esc.feature_names_ = ["x"]
    esc.min_override_purity_ = 0.75
    d = esc.predict_episode(pd.Series({"x": 0.0}), "constant_bias", "DATA_QUALITY_ISSUE", 1.0, 1.0, [], [])
    assert d.decision_mode == "abstain_keep_baseline"
