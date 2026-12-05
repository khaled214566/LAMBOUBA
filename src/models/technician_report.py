"""
EnergyMind Tunisia — Two-Tier Technician Report Generator
=========================================================
Tier 1 (Always-on, 0 LLM tokens): Compact EpisodeSummary JSON.
Tier 2 (On-demand "Generate" click): Full 6-section TechnicianReport
(JSON + Markdown + HTML) with deterministic white-box evidence and optional
LLM prose polish.
"""

from __future__ import annotations

import html
from typing import Any, Callable, Dict, List, Optional

from src.models.whitebox_escalation_core import EpisodeSummary, WhiteBoxDecision

SEVERITY_BY_TIER1: Dict[str, str] = {
    "FALSIFICATION_ATTACK": "HIGH (Tamper / Fraud)",
    "EQUIPMENT_FAULT": "HIGH (Equipment Fault)",
    "GENUINE_GRID_EVENT": "MEDIUM (Grid Event)",
    "DATA_QUALITY_ISSUE": "MEDIUM (Metering / Drift)",
    "NORMAL": "LOW (Cleared / Normal)",
}

MS212_FIELD_CHECKLISTS: Dict[str, List[str]] = {
    "meter_drift": [
        "Compare MS212 instantaneous active power against clamp-on reference meter over 5 minutes.",
        "Inspect current transformer / shunt calibration drift and check firmware metrology log.",
        "Schedule bench recalibration or meter replacement if error exceeds IEC Class 1 (+/-1%).",
    ],
    "constant_bias": [
        "Verify zero-load offset with main breaker open (should read 0.00 kW).",
        "Check CT ratio / burden resistor integrity and terminal tightness.",
    ],
    "energy_power_mismatch": [
        "Compare active_import_kWh register increment against integrated load_profile_kW.",
        "Check DLMS/COSEM register rollover or clock synchronization.",
    ],
    "tamper_top_cover": [
        "Inspect ultrasonic weld seam on the MS212 top/bottom enclosure for pry marks or cracks.",
        "Verify optical/mechanical cover switch and record tamper event timestamp from meter log.",
    ],
    "tamper_terminal_cover": [
        "Inspect terminal cover seal screw and metal ferrule for tampering or broken seal.",
        "Check phase/neutral terminal block for unauthorized tap or loose bridge.",
    ],
    "tamper_magnetic": [
        "Check enclosure exterior for permanent magnets or magnetic shielding residue.",
        "Verify Hall-effect magnetic sensor status in auto_diagnostic register.",
    ],
    "tamper_io_swap": [
        "Verify supply (line-in) vs. load (line-out) wiring polarity at terminal block.",
        "Confirm active_export_kWh is not accumulating for a non-PV customer.",
    ],
    "tamper_phase_neutral_swap": [
        "Test phase and neutral conductor polarity against feeder reference.",
        "Inspect neutral_current_A vs. phase current_A balance.",
    ],
    "undervoltage": [
        "Measure supply voltage at service drop (< 207 V violates MS212 230 V - 10% band).",
        "Check feeder tap / loose neutral connection or upstream transformer sag.",
    ],
    "overvoltage": [
        "Measure supply voltage at service drop (> 253 V violates MS212 230 V + 10% band).",
        "Inspect upstream regulator or neutral-shift condition.",
    ],
    "power_cut": [
        "Confirm feeder outage status and check breaker_state / last-gasp voltage_interruptions.",
    ],
    "normal": [
        "No field dispatch required; alert cleared by white-box verification.",
    ],
}


def _default_checklist(label_25: str) -> List[str]:
    return MS212_FIELD_CHECKLISTS.get(
        label_25,
        [
            f"Inspect meter {label_25} diagnostic registers and verify terminal/enclosure integrity.",
            "Compare instantaneous V/I/PF readings against MS212 nominal limits (207-253 V, 47.5-52.5 Hz).",
        ],
    )


def generate_technician_report(
    episode_detail: Dict[str, Any],
    llm_polish_fn: Optional[Callable[[Dict[str, Any]], str]] = None,
) -> Dict[str, Any]:
    """
    Generates the full 6-section on-demand TechnicianReport from an episode_detail dict.
    Zero LLM tokens unless `llm_polish_fn` is explicitly provided on "Generate".
    """
    summary: EpisodeSummary = episode_detail["summary"]
    decision: WhiteBoxDecision = episode_detail["decision"]
    window_df = episode_detail["window_df"]
    baseline = episode_detail["baseline"]

    severity = SEVERITY_BY_TIER1.get(decision.label_tier1, "MEDIUM")

    # Section 4: Compact 15-min causal timeline rows
    timeline_rows: List[Dict[str, Any]] = []
    for _, row in window_df.tail(15).iterrows():
        timeline_rows.append(
            {
                "timestamp": str(row.get("event_timestamp", "")),
                "voltage_V": round(float(row["voltage_V"]), 2) if row.get("voltage_V") == row.get("voltage_V") else None,
                "residual_power_kW": round(float(row.get("residual_power_kW", 0.0)), 4),
                "ewma_pwr_score": round(float(row.get("residual_power_kW_monitoring_score", 0.0)), 3),
                "auto_diagnostic": str(row.get("auto_diagnostic", "OK")),
                "breaker_state": str(row.get("breaker_state", "CLOSED")),
            }
        )

    report: Dict[str, Any] = {
        "episode_id": summary.episode_id,
        "meter_id": summary.meter_id,
        "timestamp": summary.timestamp,
        "section_1_verdict": {
            "final_label_25": decision.label_25,
            "final_label_tier1": decision.label_tier1,
            "severity": severity,
            "decision_mode": decision.decision_mode,
            "confidence": round(float(decision.confidence), 4),
            "architecture_name": decision.architecture_name,
            "baseline_b_ewma": baseline,
            "triggers": episode_detail["triggers"],
        },
        "section_2_why_classified": {
            "whitebox_trace": list(decision.classification_trace),
            "tree_path_attributions": list(getattr(decision, "tree_path_attributions", [])),
            "top_shap_features": list(decision.top_shap_features),
            "domain_shap_breakdown": list(getattr(decision, "domain_shap_breakdown", [])),
            "contrastive_target": getattr(decision, "contrastive_target", None),
            "contrastive_drivers": list(getattr(decision, "contrastive_drivers", [])),
            "additivity_error": getattr(decision, "additivity_error", 0.0),
        },
        "section_3_why_thresholds": [t.to_dict() for t in decision.thresholds_used],
        "section_4_causal_timeline_15m": timeline_rows,
        "section_5_counterfactual_margin": decision.counterfactual,
        "section_6_field_checklist": _default_checklist(decision.label_25),
        "executive_note": summary.one_line_summary,
    }

    if llm_polish_fn is not None:
        try:
            polished = llm_polish_fn(report)
            if polished and polished.strip():
                report["executive_note"] = polished.strip()
                report["llm_polished"] = True
        except Exception:
            report["llm_polished"] = False
    else:
        report["llm_polished"] = False

    return report


def render_report_markdown(report: Dict[str, Any]) -> str:
    """Renders a 6-section TechnicianReport to clean, scannable Markdown."""
    s1 = report["section_1_verdict"]
    s2 = report["section_2_why_classified"]
    s3 = report["section_3_why_thresholds"]
    s4 = report["section_4_causal_timeline_15m"]
    s6 = report["section_6_field_checklist"]

    lines = [
        f"# Technician Field Report — `{report['episode_id']}`",
        f"**Meter:** `{report['meter_id']}` | **Time:** `{report['timestamp']}` | **Engine:** `{s1['architecture_name']}`",
        "",
        f"> **Executive Note:** {report['executive_note']}",
        "",
        "## 1. Verdict & Severity",
        f"- **Final Classification:** `{s1['final_label_25']}` (`{s1['final_label_tier1']}`)",
        f"- **Severity:** {s1['severity']}",
        f"- **Action:** `{s1['decision_mode']}` (confidence: `{s1['confidence']:.2f}`) | **B_ewma Baseline:** `{s1['baseline_b_ewma']['pred_label_25']}` (`{s1['baseline_b_ewma']['label_25_confidence']:.2f}`)",
        f"- **Escalation Triggers:** {', '.join(s1['triggers']) or 'none'}",
        "",
        "## 2. Why It Was Classified This Way",
        "### White-Box Decision Trace",
    ]
    for step in s2["whitebox_trace"]:
        lines.append(f"- {step}")

    if s2.get("tree_path_attributions"):
        lines.append("")
        lines.append("### Decision Tree Step-by-Step Probability Shifts")
        for st in s2["tree_path_attributions"]:
            lines.append(
                f"- Step {st['step']}: `{st['feature']}` ({st['value']} {st['condition']}) -> `{st['prob_delta']:+.4f}` class prob"
            )

    if s2.get("domain_shap_breakdown"):
        lines.append("")
        lines.append("### Physical Domain Contributions (Exact TreeSHAP)")
        for dm in s2["domain_shap_breakdown"][:4]:
            lines.append(f"- **{dm['domain']}**: `{dm['shap_sum']:+.4f}`")

    if s2["top_shap_features"]:
        lines.append("")
        lines.append("### Top XGBoost TreeSHAP Drivers")
        for sh in s2["top_shap_features"]:
            lines.append(f"- `{sh['feature']}` = `{sh['value']}` (SHAP: `{sh['shap_contribution']:+.4f}`)")

    if s2.get("contrastive_target") and s2.get("contrastive_drivers"):
        lines.append("")
        lines.append(f"### Why `{s1['final_label_25']}` Instead of `{s2['contrastive_target']}`?")
        for cd in s2["contrastive_drivers"][:3]:
            lines.append(f"- `{cd['feature']}` ({cd['domain']}): `{cd['contrastive_shap']:+.4f}`")

    lines.extend(["", "## 3. Why That Exact Threshold"])
    for thr in s3:
        far_str = f", val FAR={thr['observed_far_on_val']:.4f}" if thr["observed_far_on_val"] is not None else ""
        lines.append(
            f"- **`{thr['name']}` = `{thr['value']}`** (`{thr['source_type']}`{far_str}) — Formula: `{thr['formula']}`. {thr['justification']}"
        )

    lines.extend([
        "",
        "## 4. 15-Minute Causal Timeline",
        "| Timestamp | Voltage (V) | Power Residual (kW) | EWMA Score | Auto Diag | Breaker |",
        "|---|---:|---:|---:|---|---|",
    ])
    for row in s4[-8:]:
        v_s = f"{row['voltage_V']:.1f}" if row["voltage_V"] is not None else "NaN"
        lines.append(
            f"| {row['timestamp']} | {v_s} | {row['residual_power_kW']:+.4f} | {row['ewma_pwr_score']:.3f} | {row['auto_diagnostic']} | {row['breaker_state']} |"
        )

    lines.extend([
        "",
        "## 5. Counterfactual Margin (What Would Flip This Decision)",
        f"- {report['section_5_counterfactual_margin']}",
        "",
        "## 6. MS212 Field Action Checklist",
    ])
    for item in s6:
        lines.append(f"- [ ] {item}")

    return "\n".join(lines)


def render_report_html(report: Dict[str, Any]) -> str:
    """Renders a 6-section TechnicianReport to a self-contained HTML card."""
    s1 = report["section_1_verdict"]
    s2 = report["section_2_why_classified"]
    s3 = report["section_3_why_thresholds"]
    s4 = report["section_4_causal_timeline_15m"]
    s6 = report["section_6_field_checklist"]

    e = html.escape
    trace_html = "".join(f"<li><code>{e(str(x))}</code></li>" for x in s2["whitebox_trace"])
    tree_path_html = "".join(
        f"<li>Step {st['step']}: <code>{e(st['feature'])}</code> ({st['value']} {e(st['condition'])}) &rarr; <code>{st['prob_delta']:+.4f}</code></li>"
        for st in s2.get("tree_path_attributions", [])
    )
    dom_html = "".join(
        f"<li><b>{e(dm['domain'])}</b>: <code>{dm['shap_sum']:+.4f}</code></li>"
        for dm in s2.get("domain_shap_breakdown", [])[:4]
    )
    shap_html = "".join(
        f"<li><code>{e(str(sh['feature']))}</code> = {e(str(sh['value']))} (SHAP {sh['shap_contribution']:+.4f})</li>"
        for sh in s2["top_shap_features"]
    )
    contrast_html = "".join(
        f"<li><code>{e(cd['feature'])}</code> ({e(cd['domain'])}): <code>{cd['contrastive_shap']:+.4f}</code></li>"
        for cd in s2.get("contrastive_drivers", [])[:3]
    )
    thr_html = "".join(
        f"<li><b>{e(t['name'])}</b> = <code>{t['value']}</code> ({e(t['source_type'])}) — <code>{e(t['formula'])}</code>: {e(t['justification'])}</li>"
        for t in s3
    )
    rows_html = "".join(
        f"<tr><td>{e(r['timestamp'])}</td><td>{r['voltage_V'] if r['voltage_V'] is not None else 'NaN'}</td>"
        f"<td>{r['residual_power_kW']:+.4f}</td><td>{r['ewma_pwr_score']:.3f}</td><td>{e(r['auto_diagnostic'])}</td></tr>"
        for r in s4[-8:]
    )
    chk_html = "".join(f"<li>&#9744; {e(c)}</li>" for c in s6)

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Technician Report {e(report['episode_id'])}</title>
<style>
body {{ font-family: system-ui, -apple-system, sans-serif; background:#0f172a; color:#e2e8f0; margin:24px; line-height:1.5; }}
.card {{ max-width:920px; margin:auto; background:#1e293b; border:1px solid #334155; border-radius:12px; padding:24px; }}
.badge {{ display:inline-block; padding:4px 10px; border-radius:999px; background:#0284c7; color:#fff; font-weight:600; font-size:13px; }}
h1,h2 {{ color:#f8fafc; }} h2 {{ border-bottom:1px solid #334155; padding-bottom:4px; margin-top:20px; font-size:17px; }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }} th,td {{ padding:6px 8px; border-bottom:1px solid #334155; text-align:left; }}
code {{ background:#0f172a; padding:2px 6px; border-radius:4px; color:#38bdf8; }}
</style></head><body><div class="card">
<span class="badge">{e(s1['severity'])}</span>
<h1>{e(s1['final_label_25'])} <small>({e(s1['final_label_tier1'])})</small></h1>
<p><b>Episode:</b> <code>{e(report['episode_id'])}</code> | <b>Meter:</b> <code>{e(report['meter_id'])}</code> | <b>Time:</b> {e(report['timestamp'])}</p>
<p><b>Summary:</b> {e(report['executive_note'])}</p>
<h2>2. Why It Was Classified This Way ({e(s1['architecture_name'])})</h2>
<ul>{trace_html}</ul>
{f'<h3>Decision Tree Probability Shifts</h3><ul>{tree_path_html}</ul>' if tree_path_html else ''}
{f'<h3>Physical Domain Contributions (Exact TreeSHAP)</h3><ul>{dom_html}</ul>' if dom_html else ''}
{f'<h3>Top TreeSHAP Drivers</h3><ul>{shap_html}</ul>' if shap_html else ''}
{f'<h3>Why {e(s1["final_label_25"])} Instead of {e(str(s2.get("contrastive_target")))}?</h3><ul>{contrast_html}</ul>' if contrast_html else ''}
<h2>3. Why That Exact Threshold</h2><ul>{thr_html}</ul>
<h2>4. 15-Min Causal Timeline (Last 8 Minutes)</h2>
<table><tr><th>Time</th><th>Voltage (V)</th><th>Power Residual (kW)</th><th>EWMA Score</th><th>Diagnostic</th></tr>{rows_html}</table>
<h2>5. Counterfactual Margin</h2><p>{e(report['section_5_counterfactual_margin'])}</p>
<h2>6. MS212 Field Checklist</h2><ul style="list-style:none;padding-left:0;">{chk_html}</ul>
</div></body></html>"""
