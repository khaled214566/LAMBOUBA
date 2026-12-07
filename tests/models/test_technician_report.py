"""Tests for the token-free technician report layer (knowledge, evidence, rendering)."""

import numpy as np
import pandas as pd
import pytest

from src.data.config import TIER1_TARGET_MAP
from src.models.report_evidence import (
    data_checks,
    decision_explanation,
    evidence_for_against,
    key_readings,
    merge_conditions,
    plain_condition,
    severity_assessment,
    what_would_flip,
    window_quantities,
)
from src.models.report_knowledge import (
    CLASS_KNOWLEDGE,
    FEATURE_GLOSSARY,
    LANGUAGES,
    confidence_words,
    format_value,
)
from src.models.similar_cases import SimilarCaseIndex
from src.models.technician_report import (
    generate_technician_report,
    render_report_html,
    render_report_markdown,
)
from src.models.whitebox_escalation_core import (
    WINDOW_FEATURE_NAMES,
    EpisodeSummary,
    ThresholdProvenance,
    WhiteBoxDecision,
)


def _window(n=15, neutral=5.0, load=1.1, volt=228.0, resid=0.0):
    ts = pd.date_range("2026-11-26T10:00:00Z", periods=n, freq="1min")
    return pd.DataFrame({
        "meter_id": ["MS212-TN-0001"] * n,
        "event_timestamp": ts,
        "voltage_V": np.full(n, volt),
        "frequency_Hz": np.full(n, 50.0),
        "neutral_current_A": np.full(n, neutral),
        "derived_phase_current_A": np.full(n, 5.0),
        "derived_load_kW": np.full(n, load),
        "derived_export_kW": np.zeros(n),
        "residual_power_kW": np.full(n, resid),
        "residual_voltage_V": np.full(n, -1.0),
        "residual_power_kW_monitoring_score": np.linspace(1.0, 3.0, n),
        "auto_diagnostic": ["OK"] * n,
        "breaker_state": ["CLOSED"] * n,
        "top_cover_opened": [0] * (n - 2) + [1, 1],
    })


def _decision(label="constant_bias", mode="override"):
    return WhiteBoxDecision(
        label_25=label,
        label_tier1=TIER1_TARGET_MAP[label],
        confidence=0.88,
        decision_mode=mode,
        architecture_name="option_2_decision_tree",
        classification_trace=["SPLIT: ewma_pwr_score (3.0000) > 2.5000"],
        thresholds_used=[ThresholdProvenance("ewma_control_limit_h", "val_calibrated", "h = L*sqrt(...)", 2.5, 0.003, "EWMA limit")],
        counterfactual="Tightest split boundary: ewma_pwr_score crossing 2.5",
        top_shap_features=[{"feature": "residual_power_roll_mean_15m", "value": -0.3, "shap_contribution": 1.2}],
        evidence_for=[{"feature": "residual_power_roll_mean_15m", "value": -0.3, "shap_contribution": 1.2, "share": 0.4}],
        evidence_against=[{"feature": "voltage_V", "value": 228.0, "shap_contribution": -0.3, "share": 0.1}],
        contrastive_target="normal",
        contrastive_drivers=[{"feature": "residual_power_roll_mean_15m", "domain": "x", "contrastive_shap": 0.9}],
        rule_id="leaf_7",
        conditions=[
            {"feature": "b_tier1_conf", "value": 0.63, "op": "<=", "threshold": 0.99, "role": "split"},
            {"feature": "ewma_pwr_score", "value": 3.0, "op": ">", "threshold": 2.5, "role": "split"},
            {"feature": "b_tier1_conf", "value": 0.63, "op": "<=", "threshold": 0.76, "role": "split"},
            {"feature": "flag_top_cover_any_15m", "value": 1.0, "op": ">", "threshold": 0.5, "role": "split"},
        ],
        counterfactual_conditions=[{"feature": "ewma_pwr_score", "value": 3.0, "op": "<=", "threshold": 2.5, "role": "flip"}],
    )


def _detail(label="constant_bias", window=None, mode="override"):
    dec = _decision(label, mode)
    w = window if window is not None else _window(resid=-0.4)
    return {
        "summary": EpisodeSummary("EP-T-1", "MS212-TN-0001", "2026-11-26T10:14:00Z", label, dec.label_tier1, "normal",
                                  True, dec.architecture_name, 0.88, ["low_confidence"], "engine line", "x"),
        "decision": dec,
        "feat_row": pd.Series({"ewma_pwr_score": 3.0, "ewma_pwr_slope_15m": 0.01, "res_pwr_mean_15m": -0.4}),
        "window_df": w,
        "triggers": ["low_confidence"],
        "baseline": {"pred_label_25": "normal", "pred_label_tier1": "NORMAL", "tier1_confidence": 0.63, "label_25_confidence": 0.63},
        "ewma_h": 2.5,
    }


def test_knowledge_covers_every_class_and_feature():
    assert set(TIER1_TARGET_MAP) <= set(CLASS_KNOWLEDGE)
    for label, kn in CLASS_KNOWLEDGE.items():
        for lang in LANGUAGES:
            assert kn.txt("name", lang), (label, lang)
            assert kn.txt("cause", lang), (label, lang)
        assert kn.steps, label
    for f in WINDOW_FEATURE_NAMES:
        assert f in FEATURE_GLOSSARY, f


def test_format_value_units_flags_and_percent():
    assert format_value("voltage_V", 228.04) == "228.0 V"
    assert format_value("flag_top_cover_any_15m", 1.0, "fr") == "Oui"
    assert format_value("b_tier1_conf", 0.634) == "63 %"
    assert confidence_words(0.97) == "Very likely"
    assert confidence_words(0.3, "fr").startswith("Incertain")


def test_merge_and_plain_conditions_are_readable():
    merged = merge_conditions(_decision().conditions)
    conf = [c for c in merged if c["feature"] == "b_tier1_conf"]
    assert len(conf) == 1 and conf[0]["threshold"] == 0.76   # tightest bound kept
    flag_txt = plain_condition({"feature": "flag_top_cover_any_15m", "value": 1.0, "op": ">", "threshold": 0.5})
    assert flag_txt == "Main cover opened (15 min): Yes."
    txt = plain_condition({"feature": "ewma_pwr_score", "value": 3.0, "op": ">", "threshold": 2.5})
    assert "above the limit of 2.50 σ" in txt


def test_decision_explanation_names_who_decided():
    d = decision_explanation(_decision(), {"pred_label_25": "normal", "label_25_confidence": 0.63})
    assert d["decided_by"] == "Verification tree"
    assert "first answered Normal consumption (63 %)" in d["headline"]
    flips = what_would_flip(_decision())
    assert flips and "2.50 σ" in flips[0]


def test_overcurrent_signature_contradicts_metering_verdict():
    w = _window(neutral=78.0, resid=-15.6)
    q = window_quantities(w)
    checks = data_checks("constant_bias", q, _decision(), {"label_25_confidence": 0.6})
    assert any(c["level"] == "warning" and "60 A" in c["text"] for c in checks)
    assert any("larger than an MS212 can physically pass" in c["text"] for c in checks)
    sev = severity_assessment("constant_bias", q, 0.88)
    assert sev["safety"] == "high" and sev["urgency"] == "within_24h"


def test_condition_ended_is_explained_not_hidden():
    w = _window(resid=-2.0)
    w.loc[w.index[-1], "residual_power_kW"] = -0.01
    checks = data_checks("constant_bias", window_quantities(w), _decision(), {})
    assert any("stopped at 10:14" in c["text"] for c in checks)


def test_key_readings_and_revenue_estimate():
    q = window_quantities(_window(resid=-0.5))
    rows = key_readings(q, pd.Series({"ewma_pwr_score": 3.0}), 2.5, "constant_bias")
    by = {r["key"]: r for r in rows}
    assert by["power_balance"]["status"] == "abnormal"
    assert by["persistence"]["status"] == "abnormal"
    assert by["voltage"]["status"] == "ok"
    sev = severity_assessment("constant_bias", q, 0.9)
    assert sev["revenue_estimate"]["direction"] == "under_billed"
    assert sev["revenue_estimate"]["kwh_per_day"] == pytest.approx(12.0)


def test_evidence_shares():
    ev = evidence_for_against(_decision())
    assert ev["for"][0]["name"] == "Power gap, 15-min average"
    assert ev["share_for"] == pytest.approx(0.4)
    assert ev["overruled_note"]


def test_similar_case_index_roundtrip(tmp_path):
    rng = np.random.default_rng(0)
    cols = [c for c in WINDOW_FEATURE_NAMES if not c.startswith("b_")]
    X = pd.DataFrame(rng.normal(size=(60, len(cols))), columns=cols)
    y = np.array(["normal"] * 30 + ["constant_bias"] * 30, dtype=object)
    X.loc[30:, "res_pwr_mean_15m"] += 8.0
    meta = pd.DataFrame({"meter_id": ["M"] * 60, "timestamp": [str(i) for i in range(60)]})
    idx = SimilarCaseIndex().fit(X, y, meta=meta, source="test")
    path = idx.save(tmp_path / "ci.joblib")
    res = SimilarCaseIndex.load(path).query(X.iloc[45], k=5)
    assert res["label_counts"].get("constant_bias", 0) >= 4
    assert res["neighbors"][0]["meter_id"] == "M"


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_full_report_renders_in_every_language(lang):
    rep = generate_technician_report(_detail(), lang=lang)
    tech = rep["technician"]
    assert tech["verdict"]["label_25"] == "constant_bias"
    assert tech["checklist"]["steps"]
    # engineering contract preserved
    for key in ("section_1_verdict", "section_2_why_classified", "section_3_why_thresholds",
                "section_4_causal_timeline_15m", "section_5_counterfactual_margin", "section_6_field_checklist"):
        assert key in rep
    md = render_report_markdown(rep)
    html_out = render_report_html(rep)
    assert "<svg" in html_out
    assert "MS212-TN-0001" in md


def test_llm_polish_only_touches_summary():
    rep = generate_technician_report(_detail(), llm_polish_fn=lambda r: "Polished.")
    assert rep["executive_note"] == "Polished." and rep["llm_polished"] is True
    assert rep["technician"]["summary"] != "Polished."


def test_normal_verdict_with_abnormal_window_is_flagged():
    w = _window(resid=0.4)
    w["phase_neutral_swap"] = [0] * 10 + [1] * 5
    q = window_quantities(w)
    dec = _decision("normal", mode="confirm")
    checks = data_checks("normal", q, dec, {})
    assert any(c["level"] == "warning" and "verdict is normal" in c["text"] for c in checks)
    assert severity_assessment("normal", q, 0.98)["urgency"] == "routine"


# ── v5: "Likely root cause" section ─────────────────────────────────────────
from src.models.report_knowledge import t  # noqa: E402

_VERDICT = {
    "cause": "loose_terminal", "runner_up": "firmware_glitch", "confidence": 0.72, "suggested_family": None,
    "evidence": [{"tool": "asset", "fact": "installed 11 years ago"},
                 {"tool": "neighbours", "fact": "segment peers read normally"}],
    "discarded": [{"cause": "firmware_glitch", "why": "no peers on the same firmware erred"}],
    "explanation": "The fault is local to this meter.", "source": "llm",
    "cause_description": "A loose terminal heats and arcs.", "runner_up_description": "A firmware bug.",
}


def test_report_without_root_cause_unchanged():
    md = render_report_markdown(generate_technician_report(_detail()))
    assert "Likely root cause" not in md
    assert "root_cause" not in generate_technician_report(_detail())["technician"]


def test_report_with_root_cause_after_summary():
    rep = generate_technician_report(_detail(), root_cause=_VERDICT)
    md = render_report_markdown(rep)
    assert md.index("## What we saw") < md.index("## Likely root cause")
    assert "A loose terminal heats and arcs." in md and "1. asset" in md and "no peers on the same firmware" in md
    html_out = render_report_html(rep)
    assert html_out.index("What we saw") < html_out.index("Likely root cause")
    fb = render_report_markdown(generate_technician_report(_detail(), root_cause={**_VERDICT, "source": "rule_fallback"}))
    assert "Rule baseline — LLM unavailable" in fb


def test_report_root_cause_family_wrong_and_french():
    v = {**_VERDICT, "cause": "family_looks_wrong", "suggested_family": "F4", "suggested_family_name": "Supply interruption"}
    md = render_report_markdown(generate_technician_report(_detail(), lang="fr", root_cause=v))
    assert "Cause racine probable" in md and "F4" in md
    fr = render_report_html(generate_technician_report(_detail(), lang="fr", root_cause=_VERDICT))
    assert "Cause racine probable" in fr


# ── Short field report: evidence must be visible before a visit is ordered ───
def _spike_window():
    w = _window(resid=0.0)
    w["top_cover_opened"] = 0
    w.loc[w.index[-1], "residual_power_kW"] = 0.8
    return w


def test_single_odd_minute_means_monitor_not_visit():
    rep = generate_technician_report(_detail(window=_spike_window()))
    tech = rep["technician"]
    assert tech["severity"]["urgency"] == "monitor"
    assert tech["severity"]["revenue_estimate"] is None
    md = render_report_markdown(rep)
    assert "Keep monitoring" in md and "1 of 15 minutes" in md
    assert "kWh" not in md and "## On site" not in md


def test_persistent_signal_keeps_the_visit():
    w = _window(resid=-0.4)
    w["top_cover_opened"] = 0
    rep = generate_technician_report(_detail(window=w))
    assert rep["technician"]["severity"]["urgency"] != "monitor"
    md = render_report_markdown(rep)
    assert "15 of 15 minutes" in md and "## On site" in md


def test_sensor_flag_alone_is_enough_and_is_dated():
    rep = generate_technician_report(_detail("tamper_top_cover", window=_window()))
    assert rep["technician"]["severity"]["urgency"] != "monitor"
    assert "10:13–10:14" in render_report_markdown(rep)


def test_register_shortfall_is_shown_with_numbers():
    w = _window(load=1.2)
    w["top_cover_opened"] = 0
    w["active_import_kWh"] = 100 + 0.01 * np.arange(len(w))  # half of 1.2 kW per minute
    rep = generate_technician_report(_detail("energy_power_mismatch", window=w))
    md = render_report_markdown(rep)
    assert "0.010 kWh" in md and "0.020 kWh" in md


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_report_drops_internal_model_detail(lang):
    rep = generate_technician_report(_detail(), lang=lang)
    for out in (render_report_markdown(rep), render_report_html(rep)):
        for banned in ("TreeSHAP", "SPLIT:", "B_ewma", "option_2_decision_tree", "Tightest split"):
            assert banned not in out
        assert t("s_why", lang) not in out
    assert render_report_html(rep).count("<svg") == 1
    assert "<table" not in render_report_html(rep)


@pytest.mark.parametrize("label", ["constant_bias", "meter_drift", "energy_power_mismatch"])
def test_metering_faults_are_described_as_power_not_current(label):
    w = _window(resid=0.8)
    w["derived_phase_current_A"] = 13.0  # derived from the metered power, not measured
    md = render_report_markdown(generate_technician_report(_detail(label, window=w)))
    assert "Metered power does not match" in md and "A phase" not in md


def test_arabic_is_not_a_report_language():
    assert LANGUAGES == ("en", "fr")
    rep = generate_technician_report(_detail(), lang="ar")
    assert rep["technician"]["lang"] == "en"
    out = render_report_html(rep)
    assert 'dir="rtl"' not in out and not any("\u0600" <= c <= "\u06ff" for c in out)


def test_unrelated_evidence_never_orders_a_visit():
    # Overvoltage verdict, voltage normal, neutral current wrong for the whole window.
    w = _window(neutral=2.0)
    w["top_cover_opened"] = 0
    rep = generate_technician_report(_detail("overvoltage", window=w))
    assert rep["technician"]["severity"]["urgency"] == "monitor"
    md = render_report_markdown(rep)
    assert "Neutral and phase current differ" in md and "Nothing seen matches this verdict" in md


def test_voltage_in_the_wrong_direction_does_not_match():
    w = _window(volt=190.0)
    w["top_cover_opened"] = 0
    assert generate_technician_report(_detail("overvoltage", window=w))["technician"]["severity"]["urgency"] == "monitor"
    assert generate_technician_report(_detail("undervoltage", window=w))["technician"]["severity"]["urgency"] != "monitor"


def test_one_matching_minute_of_a_dangerous_fault_keeps_the_visit():
    w = _window()
    w["top_cover_opened"] = 0
    w.loc[w.index[-1], "voltage_V"] = 265.0
    assert generate_technician_report(_detail("overvoltage", window=w))["technician"]["severity"]["urgency"] != "monitor"


def test_measured_overcurrent_is_acted_on_whatever_the_verdict():
    w = _window()
    w["top_cover_opened"] = 0
    w.loc[w.index[-1], "neutral_current_A"] = 78.0
    assert generate_technician_report(_detail("meter_drift", window=w))["technician"]["severity"]["urgency"] != "monitor"
