"""
EnergyMind Tunisia — Deterministic Evidence Builders for Technician Reports
==========================================================================
Turns one escalated episode (window telemetry + white-box decision + TreeSHAP)
into plain-language, field-checkable evidence. No model calls, no tokens: each
sentence is a fixed template from ``report_knowledge`` filled with a number
measured on this episode, so every claim traces back to the data.

Builders
--------
* ``key_readings``        measured vs. expected for the physical quantities a
                          technician can check with a clamp meter
* ``decision_explanation`` who decided, and the decisive conditions in words
* ``evidence_for_against`` TreeSHAP turned into shares of the total evidence
* ``why_not_alternative``  contrastive TreeSHAP in words
* ``what_would_flip``      counterfactual boundaries in physical terms
* ``severity_assessment``  safety / revenue / customer / urgency
* ``data_checks``          physical plausibility and verdict-vs-signature checks
* ``timeline``             all minutes of the window with derived quantities
* ``narrative``            cause → evidence → impact paragraph
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from src.models.report_knowledge import (
    MS212_F_MAX,
    MS212_F_MIN,
    MS212_I_MAX,
    MS212_P_MAX_KW,
    MS212_V_MAX,
    MS212_V_MIN,
    class_knowledge,
    confidence_words,
    feature_info,
    format_value,
    t,
    tier1_text,
    urgency_text,
)

#: Frequency band a technician should treat as normal (the MS212 hardware band
#: is wider; the anomaly generator injects ±0.6–2.2 Hz).
FREQ_OK = (49.5, 50.5)
#: Healthy neutral/phase current ratio for a single-phase supply.
NEUTRAL_RATIO_OK = (0.8, 1.25)

SENSOR_FLAGS: Tuple[Tuple[str, str], ...] = (
    ("magnetic_field_detected", "flag_magnetic_any_15m"),
    ("top_cover_opened", "flag_top_cover_any_15m"),
    ("terminal_cover_opened", "flag_term_cover_any_15m"),
    ("io_swap", "flag_io_swap_any_15m"),
    ("phase_neutral_swap", "flag_pn_swap_any_15m"),
    ("neutral_disturbance", "flag_neut_dist_any_15m"),
    ("mains_power_cut", "flag_power_cut_now"),
)

ESCALATOR_KIND = {
    "option_1_physics_rules": "rule_engine",
    "option_2_decision_tree": "decision_tree",
    "option_3_risk_scorecard": "scorecard",
    "option_4_case_matcher": "case_matcher",
}


# ─────────────────────────────────────────────────────────────────────────────
# Small helpers
# ─────────────────────────────────────────────────────────────────────────────
def _L(lang: str, en: str, fr: str, ar: Optional[str] = None) -> str:
    if lang == "fr":
        return fr
    if lang == "ar":
        return ar if ar is not None else fr
    return en


def _f(v: Any) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return float("nan")
    return x


def _col(df: pd.DataFrame, name: str) -> np.ndarray:
    if name not in df.columns:
        return np.full(len(df), np.nan)
    return pd.to_numeric(df[name], errors="coerce").to_numpy(dtype=np.float64)


def _nanmean(a: np.ndarray) -> float:
    a = a[~np.isnan(a)]
    return float(a.mean()) if len(a) else float("nan")


def _fmt(v: float, unit: str = "", dec: int = 2) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    return f"{v:,.{dec}f} {unit}".strip()


def label_name(label: str, lang: str = "en") -> str:
    return class_knowledge(label).txt("name", lang)


def _hhmm(ts: Any) -> str:
    try:
        return pd.Timestamp(ts).strftime("%H:%M")
    except Exception:  # noqa: BLE001
        return str(ts)


# ─────────────────────────────────────────────────────────────────────────────
# Window quantities shared by several builders
# ─────────────────────────────────────────────────────────────────────────────
def window_quantities(window_df: pd.DataFrame) -> Dict[str, Any]:
    """Physical quantities over the 15-minute window, computed once."""
    w = window_df
    load = _col(w, "derived_load_kW")
    export = _col(w, "derived_export_kW")
    metered = np.nan_to_num(load) + np.nan_to_num(export)
    if np.all(np.isnan(load)):
        metered = np.full(len(w), np.nan)
    resid = _col(w, "residual_power_kW")
    implied = metered - resid
    volt = _col(w, "voltage_V")
    res_v = _col(w, "residual_voltage_V")
    neutral = _col(w, "neutral_current_A")
    phase = _col(w, "derived_phase_current_A")
    freq = _col(w, "frequency_Hz")
    score = _col(w, "residual_power_kW_monitoring_score")
    imp_kwh = _col(w, "active_import_kWh")
    diag = w["auto_diagnostic"].astype(str).to_numpy() if "auto_diagnostic" in w.columns else np.array(["OK"] * len(w))
    ts = w["event_timestamp"].to_numpy() if "event_timestamp" in w.columns else np.arange(len(w))

    flags_active: List[str] = []
    for raw, _ in SENSOR_FLAGS:
        if raw in w.columns and np.any(pd.to_numeric(w[raw], errors="coerce").fillna(0).to_numpy() > 0):
            flags_active.append(raw)

    reg_delta = float(imp_kwh[-1] - imp_kwh[0]) if len(imp_kwh) >= 2 and not np.isnan(imp_kwh[[0, -1]]).any() else float("nan")
    minutes = max(len(w) - 1, 1)
    integ = _nanmean(np.nan_to_num(load)[1:]) * minutes / 60.0 if len(w) >= 2 else float("nan")

    return {
        "n": len(w),
        "ts": ts,
        "metered": metered,
        "implied": implied,
        "resid": resid,
        "volt": volt,
        "expected_v": volt - res_v,
        "neutral": neutral,
        "phase": phase,
        "freq": freq,
        "score": score,
        "diag": diag,
        "flags_active": flags_active,
        "metered_mean": _nanmean(metered),
        "implied_mean": _nanmean(implied),
        "gap_mean": _nanmean(resid),
        "gap_last": float(resid[-1]) if len(resid) else float("nan"),
        "volt_now": float(volt[-1]) if len(volt) else float("nan"),
        "volt_min": float(np.nanmin(volt)) if np.any(~np.isnan(volt)) else float("nan"),
        "volt_max": float(np.nanmax(volt)) if np.any(~np.isnan(volt)) else float("nan"),
        "expected_v_mean": _nanmean(volt - res_v),
        "neutral_mean": _nanmean(neutral),
        "phase_mean": _nanmean(phase),
        "current_max": float(np.nanmax(np.concatenate([neutral, phase]))) if np.any(~np.isnan(np.concatenate([neutral, phase]))) else float("nan"),
        "freq_now": float(freq[-1]) if len(freq) else float("nan"),
        "score_now": float(score[-1]) if len(score) else float("nan"),
        "diag_not_ok": int(np.sum(diag != "OK")),
        "missing_v": int(np.sum(np.isnan(volt))),
        "reg_delta_kwh": reg_delta,
        "integrated_kwh": integ,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 1. Key readings: measured vs. expected
# ─────────────────────────────────────────────────────────────────────────────
def key_readings(q: Dict[str, Any], feat_row: pd.Series, ewma_h: float, label: str, lang: str = "en") -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []

    def add(key: str, reading: str, measured: str, expected: str, abnormal: Optional[bool], note: str = "") -> None:
        rows.append({
            "key": key,
            "reading": reading,
            "measured": measured,
            "expected": expected,
            "status": "info" if abnormal is None else ("abnormal" if abnormal else "ok"),
            "note": note,
        })

    v = q["volt_now"]
    v_exp = q["expected_v_mean"]
    exp_txt = f"{MS212_V_MIN:.0f}–{MS212_V_MAX:.0f} V"
    if not math.isnan(v_exp):
        exp_txt += _L(lang, f" (≈{v_exp:.0f} V for this distance and load)", f" (≈{v_exp:.0f} V pour cette distance et charge)",
                      f" (≈{v_exp:.0f} فولت لهذه المسافة والحمل)")
    add("voltage", feature_info("voltage_V").name(lang), _fmt(v, "V", 1), exp_txt,
        None if math.isnan(v) else not (MS212_V_MIN <= v <= MS212_V_MAX))

    m, i, g = q["metered_mean"], q["implied_mean"], q["gap_mean"]
    if not math.isnan(m) and not math.isnan(i):
        pct = (m - i) / max(abs(i), 0.05) * 100.0
        abnormal = abs(g) > 0.1 and abs(pct) > 10.0
        note = _L(lang, f"gap {g:+.2f} kW ({pct:+.0f} %)", f"écart {g:+.2f} kW ({pct:+.0f} %)", f"الفرق {g:+.2f} ك.و ({pct:+.0f} %)")
        add("power_balance",
            _L(lang, "Metered power (15-min avg)", "Puissance comptée (moy. 15 min)", "القدرة المقاسة (متوسط 15 دقيقة)"),
            _fmt(m, "kW"),
            _L(lang, f"{i:.2f} kW, implied by the neutral current", f"{i:.2f} kW, déduits du courant de neutre",
               f"{i:.2f} ك.و مستنتجة من تيار المحايد"),
            abnormal, note)

    nm, pm = q["neutral_mean"], q["phase_mean"]
    if not math.isnan(nm) and not math.isnan(pm):
        ratio = nm / max(pm, 0.1)
        add("neutral_ratio",
            _L(lang, "Neutral vs. phase current", "Courant neutre vs. phase", "تيار المحايد مقابل الطور"),
            _L(lang, f"{nm:.1f} A vs. {pm:.1f} A (×{ratio:.2f})", f"{nm:.1f} A vs. {pm:.1f} A (×{ratio:.2f})", f"{nm:.1f} أ مقابل {pm:.1f} أ (×{ratio:.2f})"),
            _L(lang, f"about equal (×{NEUTRAL_RATIO_OK[0]}–{NEUTRAL_RATIO_OK[1]})", f"à peu près égaux (×{NEUTRAL_RATIO_OK[0]}–{NEUTRAL_RATIO_OK[1]})",
               f"متساويان تقريبا (×{NEUTRAL_RATIO_OK[0]}–{NEUTRAL_RATIO_OK[1]})"),
            pm >= 0.5 and not (NEUTRAL_RATIO_OK[0] <= ratio <= NEUTRAL_RATIO_OK[1]),
            _L(lang, "phase current too small to judge", "courant de phase trop faible pour conclure", "تيار الطور ضعيف جدا للحكم") if pm < 0.5 else "")

    cmax = q["current_max"]
    if not math.isnan(cmax):
        add("current_rating", _L(lang, "Highest current in window", "Courant maximal sur la fenêtre", "أعلى تيار في النافذة"),
            _fmt(cmax, "A", 1), f"≤ {MS212_I_MAX:.0f} A (MS212 5(60) A)", cmax > MS212_I_MAX)

    f = q["freq_now"]
    if not math.isnan(f):
        add("frequency", feature_info("frequency_Hz").name(lang), _fmt(f, "Hz"), f"{FREQ_OK[0]}–{FREQ_OK[1]} Hz",
            f > 1.0 and not (FREQ_OK[0] <= f <= FREQ_OK[1]))

    sc = _f(feat_row.get("ewma_pwr_score", q["score_now"]))
    if not math.isnan(sc) and not math.isnan(ewma_h):
        add("persistence", feature_info("ewma_pwr_score").name(lang), _fmt(sc, "σ"),
            _L(lang, f"below {ewma_h:.2f} σ (alarm line)", f"sous {ewma_h:.2f} σ (seuil d'alarme)", f"أقل من {ewma_h:.2f} (حد الإنذار)"),
            sc > ewma_h)
    slope = _f(feat_row.get("ewma_pwr_slope_15m"))
    if label in ("meter_drift", "constant_bias") and not math.isnan(slope):
        add("growth", feature_info("ewma_pwr_slope_15m").name(lang), _fmt(slope, "σ/min", 3),
            _L(lang, "rising = drift, flat = fixed offset", "hausse = dérive, plat = biais fixe", "صعود = انحراف تدريجي، ثابت = انحراف ثابت"), None)

    flags = q["flags_active"]
    add("sensors", _L(lang, "Meter tamper / event sensors", "Capteurs de fraude / événements", "حساسات التلاعب والأحداث"),
        ", ".join(feature_info(fl).name(lang) for fl in flags) if flags else t("none_found", lang),
        _L(lang, "none active", "aucun actif", "لا شيء"), bool(flags))

    add("diagnostic", feature_info("auto_diagnostic").name(lang),
        _L(lang, f"{q['diag_not_ok']} of {q['n']} minutes not OK", f"{q['diag_not_ok']} min sur {q['n']} non OK", f"{q['diag_not_ok']} من {q['n']} دقيقة غير سليمة"),
        _L(lang, "all OK", "toutes OK", "كلها سليمة"), q["diag_not_ok"] > 0)

    rd, ik = q["reg_delta_kwh"], q["integrated_kwh"]
    if label == "energy_power_mismatch" and not math.isnan(rd) and not math.isnan(ik) and ik > 0.005:
        add("register", _L(lang, "Energy register advance", "Avance du registre d'énergie", "تقدم سجل الطاقة"),
            _fmt(rd, "kWh", 3),
            _L(lang, f"{ik:.3f} kWh from measured power × time", f"{ik:.3f} kWh d'après puissance × durée", f"{ik:.3f} ك.و.س من القدرة × الزمن"),
            abs(rd - ik) / ik > 0.2)

    # Abnormal rows first, then the rest in fixed order
    rows.sort(key=lambda r: {"abnormal": 0, "ok": 1, "info": 2}[r["status"]])
    return rows


# ─────────────────────────────────────────────────────────────────────────────
# 2. Who decided, and the decisive conditions in words
# ─────────────────────────────────────────────────────────────────────────────
_OP_WORDS = {
    ">": ("above", "au-dessus de", "أعلى من"),
    ">=": ("at or above", "au moins égal à", "يساوي أو أعلى من"),
    "<": ("below", "en dessous de", "أقل من"),
    "<=": ("at or below", "au plus égal à", "يساوي أو أقل من"),
}

RULE_HEADLINES: Dict[str, Tuple[str, str, str]] = {
    "rule_1a": ("The main-cover switch reported an opening while the AI model saw normal consumption.",
                "Le contact du capot principal a signalé une ouverture alors que le modèle IA voyait une consommation normale.",
                "أبلغ مفتاح الغطاء الرئيسي عن فتح بينما رأى النموذج استهلاكا طبيعيا."),
    "rule_1b": ("The terminal-cover switch reported an opening while the AI model saw normal consumption.",
                "Le contact du cache-bornes a signalé une ouverture alors que le modèle IA voyait une consommation normale.",
                "أبلغ مفتاح غطاء الأطراف عن فتح بينما رأى النموذج استهلاكا طبيعيا."),
    "rule_2a": ("Readings looked normal to the AI model, but the power gap kept growing steadily: the pattern of a drifting meter.",
                "Le modèle IA voyait des mesures normales, mais l'écart de puissance augmentait régulièrement : signature d'une dérive.",
                "بدت القراءات طبيعية للنموذج، لكن فرق القدرة استمر في الازدياد: نمط انحراف تدريجي."),
    "rule_2b": ("Readings looked normal to the AI model, but a steady, non-growing power gap persisted: the pattern of a fixed metering offset.",
                "Le modèle IA voyait des mesures normales, mais un écart de puissance stable persistait : signature d'un biais fixe.",
                "بدت القراءات طبيعية للنموذج، لكن فرقا ثابتا في القدرة استمر: نمط انحراف قياس ثابت."),
    "rule_3": ("Voltage fell below the MS212 lower limit of 207 V.", "La tension est passée sous la limite basse MS212 de 207 V.",
               "انخفض الجهد تحت الحد الأدنى 207 فولت."),
    "no_trigger": ("The AI model was confident and no sensor or drift monitor disagreed, so no verification rule was needed.",
                   "Le modèle IA était confiant et aucun capteur ni moniteur de dérive ne le contredisait : aucune vérification n'était nécessaire.",
                   "كان النموذج واثقا ولم يتعارض معه أي حساس أو مراقب انحراف، فلم تكن هناك حاجة لقاعدة تحقق."),
    "rule_0": ("No verification rule contradicted the AI model, so its answer was kept.",
               "Aucune règle de vérification ne contredit le modèle IA ; sa réponse est conservée.",
               "لم تتعارض أي قاعدة تحقق مع النموذج، لذلك تم الإبقاء على إجابته."),
}


def plain_condition(c: Dict[str, Any], lang: str = "en") -> str:
    """One structured condition → one plain sentence with units."""
    feat = str(c.get("feature", ""))
    op = str(c.get("op", ""))
    info = feature_info(feat)
    name = info.name(lang)
    val = c.get("value")
    thr = c.get("threshold")
    v_s = format_value(feat, val, lang)
    thr_s = format_value(feat, thr, lang) if thr is not None else ""

    if feat == "b_is_normal" and op == "==":
        return _L(lang, "The AI model's first answer was 'normal'.", "La première réponse du modèle IA était « normal ».",
                  "كانت الإجابة الأولى للنموذج «طبيعي».")
    if info.kind == "flag":
        return f"{name}: {v_s}."
    if op in _OP_WORDS:
        w = _OP_WORDS[op]
        words = {"fr": w[1], "ar": w[2]}.get(lang, w[0])
        return _L(lang, f"{name} was {v_s}, {words} the limit of {thr_s}.",
                  f"{name} : {v_s}, {words} la limite de {thr_s}.",
                  f"{name}: {v_s}، {words} الحد {thr_s}.")
    if op == "abs>":
        return _L(lang, f"{name} was {v_s}; its size is beyond ±{thr_s}.", f"{name} : {v_s} ; son amplitude dépasse ±{thr_s}.",
                  f"{name}: {v_s}؛ حجمه يتجاوز ±{thr_s}.")
    if op == "abs<=":
        return _L(lang, f"{name} within ±{thr_s} (it was {v_s}).", f"{name} dans ±{thr_s} (valeur {v_s}).",
                  f"{name} ضمن ±{thr_s} (كان {v_s}).")
    if op == "near":
        return _L(lang, f"{name} was {v_s}, close to the typical {thr_s} for this kind of case.",
                  f"{name} : {v_s}, proche de la valeur typique {thr_s} pour ce type de cas.",
                  f"{name}: {v_s}، قريب من القيمة النموذجية {thr_s} لهذا النوع.")
    if op == "points":
        pts = _f(c.get("points"))
        return _L(lang, f"{name} was {v_s} ({pts:+.2f} risk points).", f"{name} : {v_s} ({pts:+.2f} points de risque).",
                  f"{name}: {v_s} ({pts:+.2f} نقطة خطر).")
    return f"{name}: {v_s}."


def merge_conditions(conds: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    A tree may split on the same feature twice (e.g. confidence <= 0.99, then
    <= 0.76). Keep one condition per feature and direction: the tightest bound,
    which is the one that actually constrains this episode.
    """
    out: List[Dict[str, Any]] = []
    index: Dict[Tuple[str, str], int] = {}
    for c in conds:
        op = str(c.get("op", ""))
        key = (str(c.get("feature")), op)
        if op not in ("<=", "<", ">", ">=") or key not in index:
            index[key] = len(out)
            out.append(dict(c))
            continue
        prev = out[index[key]]
        thr, pthr = _f(c.get("threshold")), _f(prev.get("threshold"))
        if (op in ("<=", "<") and thr < pthr) or (op in (">", ">=") and thr > pthr):
            prev["threshold"] = c.get("threshold")
    return out


def decision_explanation(decision: Any, baseline: Dict[str, Any], lang: str = "en") -> Dict[str, Any]:
    """Who made the final call and the decisive conditions, without mixing models."""
    kind = ESCALATOR_KIND.get(decision.architecture_name, "ai_model")
    esc_name = t(kind, lang)
    ai_name = t("ai_model", lang)
    b_lbl = str(baseline.get("pred_label_25", ""))
    b_conf = _f(baseline.get("label_25_confidence"))
    b_txt = f"{label_name(b_lbl, lang)} ({b_conf * 100:.0f} %)" if not math.isnan(b_conf) else label_name(b_lbl, lang)

    if decision.architecture_name == "b_ewma_only":
        decided_by = ai_name
        headline = _L(lang, f"The AI model answered {b_txt}.", f"Le modèle IA a répondu {b_txt}.", f"أجاب النموذج {b_txt}.")
    elif decision.decision_mode == "override":
        decided_by = esc_name
        headline = _L(lang,
                      f"The AI model first answered {b_txt}. The {esc_name.lower()} overruled it.",
                      f"Le modèle IA a d'abord répondu {b_txt}. Correction par : {esc_name.lower()}.",
                      f"أجاب النموذج أولا: {b_txt}. ثم صححته {esc_name}.")
    elif decision.decision_mode == "confirm":
        decided_by = f"{ai_name} + {esc_name}"
        headline = _L(lang, f"The AI model answered {b_txt} and the {esc_name.lower()} confirmed it.",
                      f"Le modèle IA a répondu {b_txt}, confirmé par : {esc_name.lower()}.",
                      f"أجاب النموذج {b_txt} وأكدته {esc_name}.")
    else:
        decided_by = ai_name
        headline = _L(lang, f"The AI model answered {b_txt}. The {esc_name.lower()} leaned elsewhere but was not sure enough to change it.",
                      f"Le modèle IA a répondu {b_txt}. La vérification ({esc_name.lower()}) penchait autrement sans être assez sûre pour corriger.",
                      f"أجاب النموذج {b_txt}. مالت {esc_name} لرأي آخر دون ثقة كافية لتغييره.")

    rid = getattr(decision, "rule_id", None) or ""
    rule_line = ""
    if rid in RULE_HEADLINES:
        en, fr, ar = RULE_HEADLINES[rid]
        rule_line = _L(lang, en, fr, ar)
    elif rid.startswith("leaf_"):
        n_split = sum(1 for c in decision.conditions if c.get("role") == "split")
        rule_line = _L(lang, f"The verification tree checked {n_split} readings, in this order:",
                       f"L'arbre de vérification a contrôlé {n_split} mesures, dans cet ordre :",
                       f"فحصت شجرة التحقق {n_split} قراءات بهذا الترتيب:")
    elif rid.startswith("scorecard_"):
        rule_line = _L(lang, "The risk scorecard added up these readings:", "La grille de score a additionné ces mesures :",
                       "جمعت بطاقة المخاطر هذه القراءات:")
    elif rid.startswith("prototype_"):
        cls = rid[len("prototype_"):]
        rule_line = _L(lang, f"This episode looks most like typical '{label_name(cls, lang)}' cases:",
                       f"Cet épisode ressemble le plus aux cas typiques « {label_name(cls, lang)} » :",
                       f"تشبه هذه الحالة أكثر الحالات النموذجية «{label_name(cls, lang)}»:")

    steps = [plain_condition(c, lang) for c in merge_conditions(getattr(decision, "conditions", []) or [])]
    return {"decided_by": decided_by, "headline": headline, "rule_line": rule_line, "steps": steps,
            "ai_first_answer": b_lbl, "ai_first_confidence": None if math.isnan(b_conf) else round(b_conf, 4)}


# ─────────────────────────────────────────────────────────────────────────────
# 3. TreeSHAP → evidence for / against
# ─────────────────────────────────────────────────────────────────────────────
def evidence_for_against(decision: Any, lang: str = "en", top: int = 5) -> Dict[str, Any]:
    """Shares of total |SHAP| for the final class, split by direction."""
    def conv(items: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out = []
        for e in list(items)[:top]:
            out.append({
                "feature": e["feature"],
                "name": feature_info(e["feature"]).name(lang),
                "value": format_value(e["feature"], e.get("value"), lang),
                "share": float(e.get("share", 0.0)),
            })
        return out

    ev_for = conv(getattr(decision, "evidence_for", []) or [])
    ev_against = conv(getattr(decision, "evidence_against", []) or [])
    if not ev_for and not ev_against and decision.top_shap_features:
        # Older decisions: only the top-|phi| list exists. Derive shares from it.
        tot = sum(abs(_f(s["shap_contribution"])) for s in decision.top_shap_features) or 1.0
        for s in decision.top_shap_features:
            item = {"feature": s["feature"], "name": feature_info(s["feature"]).name(lang),
                    "value": format_value(s["feature"], s.get("value"), lang),
                    "share": abs(_f(s["shap_contribution"])) / tot}
            (ev_for if _f(s["shap_contribution"]) > 0 else ev_against).append(item)
    return {
        "for": ev_for,
        "against": ev_against,
        "share_for": round(sum(e["share"] for e in ev_for), 4),
        "share_against": round(sum(e["share"] for e in ev_against), 4),
        "explains": label_name(decision.label_25, lang),
        "overruled_note": _L(
            lang,
            "The AI model did not choose this verdict, so much of its evidence points elsewhere. The decision rests on the verification steps above; this section shows what the AI model saw.",
            "Le modèle IA n'a pas choisi ce verdict : une grande part de ses éléments pointe ailleurs. La décision repose sur les vérifications ci-dessus ; cette section montre ce que voyait le modèle IA.",
            "لم يختر النموذج هذا الحكم، لذا تشير معظم أدلته إلى اتجاه آخر. يعتمد القرار على خطوات التحقق أعلاه.",
        ) if decision.decision_mode == "override" else "",
    }


def why_not_alternative(decision: Any, lang: str = "en", top: int = 3) -> Optional[Dict[str, Any]]:
    alt = getattr(decision, "contrastive_target", None)
    drivers = getattr(decision, "contrastive_drivers", []) or []
    if not alt or not drivers:
        return None
    verdict = label_name(decision.label_25, lang)
    alt_name = label_name(alt, lang)
    lines = []
    for d in drivers[:top]:
        name = feature_info(d["feature"]).name(lang)
        favoured = verdict if _f(d["contrastive_shap"]) > 0 else alt_name
        lines.append(_L(lang, f"{name} pointed to {favoured}.", f"{name} orientait vers {favoured}.", f"{name} أشار إلى {favoured}."))
    return {
        "alternative": alt,
        "alternative_name": alt_name,
        "intro": _L(lang, f"The closest alternative was {alt_name}. The readings that separated the two most:",
                    f"L'alternative la plus proche était {alt_name}. Les mesures qui les ont le plus départagées :",
                    f"أقرب بديل كان {alt_name}. القراءات التي فرقت بينهما أكثر:"),
        "lines": lines,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 4. Counterfactual in physical terms
# ─────────────────────────────────────────────────────────────────────────────
def what_would_flip(decision: Any, lang: str = "en") -> List[str]:
    out: List[str] = []
    verdict = label_name(decision.label_25, lang)
    for c in getattr(decision, "counterfactual_conditions", []) or []:
        feat = str(c.get("feature", ""))
        op = str(c.get("op", ""))
        if feat == "scorecard_probability":
            out.append(_L(lang, f"The risk score was {c['value'] * 100:.0f} %; below {c['threshold'] * 100:.0f} % the AI answer would have been kept.",
                          f"Le score de risque était de {c['value'] * 100:.0f} % ; sous {c['threshold'] * 100:.0f} % la réponse IA aurait été conservée.",
                          f"كانت درجة الخطر {c['value'] * 100:.0f} %؛ تحت {c['threshold'] * 100:.0f} % كانت إجابة النموذج ستبقى."))
            continue
        if feat == "prototype_margin_ratio":
            ru = label_name(str(c.get("runner_up", "")), lang)
            out.append(_L(lang, f"The episode was {c['value']:.2f}× closer to this pattern than to {ru}; below {c['threshold']:.2f}× the AI answer would have been kept.",
                          f"L'épisode était {c['value']:.2f}× plus proche de ce motif que de {ru} ; sous {c['threshold']:.2f}× la réponse IA aurait été conservée.",
                          f"كانت الحالة أقرب {c['value']:.2f}× لهذا النمط من {ru}؛ تحت {c['threshold']:.2f}× كانت إجابة النموذج ستبقى."))
            continue
        info = feature_info(feat)
        name = info.name(lang)
        v_s = format_value(feat, c.get("value"), lang)
        thr_s = format_value(feat, c.get("threshold"), lang)
        if info.kind == "flag":
            out.append(_L(lang, f"Without the signal '{name}', the verdict would not be {verdict}.",
                          f"Sans le signal « {name} », le verdict ne serait pas {verdict}.",
                          f"بدون إشارة «{name}» لن يكون الحكم {verdict}."))
        elif op in ("abs<=",):
            out.append(_L(lang, f"If {name} had stayed within ±{thr_s} (it was {v_s}), the verdict would not be {verdict}.",
                          f"Si {name} était resté dans ±{thr_s} (valeur {v_s}), le verdict ne serait pas {verdict}.",
                          f"لو بقي {name} ضمن ±{thr_s} (كان {v_s})، لما كان الحكم {verdict}."))
        elif op in _OP_WORDS:
            w = _OP_WORDS[op]
            words = {"fr": w[1], "ar": w[2]}.get(lang, w[0])
            out.append(_L(lang, f"If {name} had been {words} {thr_s} (it was {v_s}), the verdict would change.",
                          f"Si {name} avait été {words} {thr_s} (valeur {v_s}), le verdict changerait.",
                          f"لو كان {name} {words} {thr_s} (كان {v_s})، لتغير الحكم."))
    if not out and getattr(decision, "counterfactual", ""):
        out.append(str(decision.counterfactual))
    return out


# ─────────────────────────────────────────────────────────────────────────────
# 5. Severity: safety / revenue / customer / urgency
# ─────────────────────────────────────────────────────────────────────────────
_LEVEL_ORDER = ["none", "low", "medium", "high"]
_URG_ORDER = ["none", "routine", "within_week", "within_72h", "within_24h", "immediate"]


def _raise(level: str, to: str, order: List[str]) -> str:
    return to if order.index(to) > order.index(level) else level


def severity_assessment(label: str, q: Dict[str, Any], confidence: float, lang: str = "en") -> Dict[str, Any]:
    kn = class_knowledge(label)
    safety, revenue, customer, urgency = kn.safety, kn.revenue, kn.customer, kn.urgency
    reasons: List[str] = []

    cmax = q.get("current_max", float("nan"))
    if not math.isnan(cmax) and cmax > MS212_I_MAX:
        safety = _raise(safety, "high", _LEVEL_ORDER)
        urgency = _raise(urgency, "within_24h", _URG_ORDER)
        reasons.append(_L(lang, f"current reached {cmax:.0f} A, above the 60 A meter rating",
                          f"le courant a atteint {cmax:.0f} A, au-delà des 60 A du compteur", f"بلغ التيار {cmax:.0f} أ فوق 60 أ"))
    vmax = q.get("volt_max", float("nan"))
    if not math.isnan(vmax) and MS212_V_MAX < vmax < 400:
        safety = _raise(safety, "medium", _LEVEL_ORDER)
        reasons.append(_L(lang, f"voltage reached {vmax:.0f} V", f"la tension a atteint {vmax:.0f} V", f"بلغ الجهد {vmax:.0f} فولت"))

    estimate: Optional[Dict[str, Any]] = None
    g = q.get("gap_mean", float("nan"))
    if label in ("constant_bias", "meter_drift") and not math.isnan(g) and abs(g) > 0.05:
        kwh_day = abs(g) * 24.0
        direction = "under_billed" if g < 0 else "over_billed"
        estimate = {"kwh_per_day": round(kwh_day, 1), "direction": direction,
                    "basis": _L(lang, "15-min average power gap × 24 h (assumes the gap persists)",
                                "écart moyen sur 15 min × 24 h (si l'écart persiste)", "متوسط الفرق × 24 ساعة (إذا استمر)")}
    elif label == "energy_power_mismatch":
        rd, ik = q.get("reg_delta_kwh", float("nan")), q.get("integrated_kwh", float("nan"))
        if not math.isnan(rd) and not math.isnan(ik) and ik > rd:
            minutes = max(q["n"] - 1, 1)
            estimate = {"kwh_per_day": round((ik - rd) * 1440.0 / minutes, 1), "direction": "under_billed",
                        "basis": _L(lang, "register shortfall over the window, scaled to 24 h",
                                    "déficit du registre sur la fenêtre, ramené à 24 h", "نقص السجل خلال النافذة مضروبا لـ24 ساعة")}

    if estimate is not None:
        if estimate["direction"] == "under_billed":
            revenue = _raise(revenue, "high" if estimate["kwh_per_day"] >= 10 else "medium", _LEVEL_ORDER)
        else:
            customer = _raise(customer, "medium", _LEVEL_ORDER)

    theft_note = None
    if kn.revenue_from_power_gap and estimate is None and label not in ("constant_bias", "meter_drift", "energy_power_mismatch"):
        theft_note = _L(lang, "Unbilled energy cannot be measured from this meter alone, because its sensors are being fooled. Compare with the customer's billing history.",
                        "L'énergie non facturée ne peut pas être mesurée par ce seul compteur, ses capteurs étant faussés. Comparer à l'historique de facturation.",
                        "لا يمكن قياس الطاقة غير المفوترة من هذا العداد وحده لأن حساساته مخدوعة. قارن بسجل الفوترة.")

    if label.startswith("normal") and q.get("flags_active"):
        urgency = _raise(urgency, "routine", _URG_ORDER)
        reasons.append(_L(lang, "a meter tamper/event sensor fired in the window", "un capteur de fraude/événement s'est déclenché dans la fenêtre",
                          "انطلق حساس تلاعب/حدث في النافذة"))

    if confidence < 0.6 and urgency in ("immediate", "within_24h"):
        reasons.append(_L(lang, "low confidence: confirm remotely before dispatch", "confiance faible : confirmer à distance avant envoi",
                          "ثقة منخفضة: تأكد عن بعد قبل الإرسال"))

    return {
        "safety": safety, "revenue": revenue, "customer": customer, "urgency": urgency,
        "urgency_text": urgency_text(urgency, lang),
        "revenue_estimate": estimate, "theft_note": theft_note, "raised_because": reasons,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 6. Data checks: plausibility and verdict-vs-signature
# ─────────────────────────────────────────────────────────────────────────────
def data_checks(label: str, q: Dict[str, Any], decision: Any, baseline: Dict[str, Any], lang: str = "en") -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    verdict = label_name(label, lang)

    def warn(en: str, fr: str, ar: Optional[str] = None) -> None:
        out.append({"level": "warning", "text": _L(lang, en, fr, ar)})

    def info(en: str, fr: str, ar: Optional[str] = None) -> None:
        out.append({"level": "info", "text": _L(lang, en, fr, ar)})

    cmax = q["current_max"]
    if not math.isnan(cmax) and cmax > MS212_I_MAX and label not in ("overcurrent", "neutral_current_imbalance"):
        warn(f"A current of {cmax:.0f} A exceeds the meter's 60 A rating. That fits overcurrent or a neutral fault better than {verdict}. Check before acting on this report.",
             f"Un courant de {cmax:.0f} A dépasse les 60 A du compteur. Cela correspond mieux à une surintensité ou un défaut de neutre qu'à {verdict}. Vérifier avant d'agir.",
             f"تيار {cmax:.0f} أ يتجاوز 60 أ. هذا يناسب التيار الزائد أو عطل المحايد أكثر من {verdict}. تحقق قبل التصرف.")
    g = q["gap_mean"]
    if not math.isnan(g) and abs(g) > MS212_P_MAX_KW:
        warn(f"The average power gap ({g:+.1f} kW) is larger than an MS212 can physically pass ({MS212_P_MAX_KW} kW): the neutral-current reading itself is suspect.",
             f"L'écart moyen ({g:+.1f} kW) dépasse ce qu'un MS212 peut physiquement passer ({MS212_P_MAX_KW} kW) : la mesure du neutre elle-même est douteuse.",
             f"متوسط الفرق ({g:+.1f} ك.و) أكبر مما يمر فيزيائيا عبر العداد ({MS212_P_MAX_KW} ك.و): قراءة المحايد مشكوك فيها.")
    vmax = q["volt_max"]
    if not math.isnan(vmax) and vmax > 400 and label != "random_corruption":
        warn(f"A voltage of {vmax:.0f} V is physically impossible on a 230 V supply: corrupted data in the window.",
             f"Une tension de {vmax:.0f} V est impossible sur un réseau 230 V : données corrompues dans la fenêtre.",
             f"جهد {vmax:.0f} فولت مستحيل على شبكة 230 فولت: بيانات تالفة.")
    if q["missing_v"] > 0 and label != "missing_data":
        info(f"{q['missing_v']} of {q['n']} minutes have no voltage reading.", f"{q['missing_v']} min sur {q['n']} sans mesure de tension.",
             f"{q['missing_v']} من {q['n']} دقيقة بدون قراءة جهد.")

    # Did the condition stop before the anchor minute?
    gl = q["gap_last"]
    if not math.isnan(g) and not math.isnan(gl) and abs(g) > 0.2 and abs(gl) < 0.1 * abs(g) and q["n"] > 1:
        info(f"The power gap was {g:+.2f} kW on average but the last reading is back to {gl:+.2f} kW: the condition stopped at {_hhmm(q['ts'][-1])}. The verdict describes the minutes before.",
             f"L'écart moyen était de {g:+.2f} kW mais la dernière mesure est revenue à {gl:+.2f} kW : la condition a cessé à {_hhmm(q['ts'][-1])}. Le verdict décrit les minutes précédentes.",
             f"كان متوسط الفرق {g:+.2f} ك.و لكن آخر قراءة عادت إلى {gl:+.2f}: توقفت الحالة عند {_hhmm(q['ts'][-1])}.")

    # Verdict-vs-signature checks
    flags = set(q["flags_active"])
    sig_missing = {
        "tamper_top_cover": "top_cover_opened" not in flags,
        "tamper_terminal_cover": "terminal_cover_opened" not in flags,
        "power_cut": not (q["volt_min"] < 50 or "mains_power_cut" in flags) if not math.isnan(q["volt_min"]) else False,
        "undervoltage": not math.isnan(q["volt_min"]) and q["volt_min"] >= MS212_V_MIN,
        "overvoltage": not math.isnan(q["volt_max"]) and q["volt_max"] <= MS212_V_MAX,
        "frequency_deviation": not math.isnan(q["freq_now"]) and FREQ_OK[0] <= q["freq_now"] <= FREQ_OK[1],
        "overcurrent": not math.isnan(cmax) and cmax <= MS212_I_MAX,
    }
    if sig_missing.get(label):
        warn(f"The usual signature of {verdict} is not visible in this window. Treat the verdict as a lead to verify, not a finding.",
             f"La signature habituelle de {verdict} n'apparaît pas dans cette fenêtre. Traiter le verdict comme une piste à vérifier.",
             f"البصمة المعتادة لـ{verdict} غير ظاهرة في هذه النافذة. اعتبر الحكم فرضية للتحقق.")

    # A normal verdict must not hide abnormal evidence in the same window
    if label.startswith("normal"):
        odd: List[str] = []
        if flags:
            odd.append(", ".join(feature_info(f).name(lang) for f in sorted(flags)))
        if not math.isnan(g) and abs(g) > 0.1 and not math.isnan(q["implied_mean"]) and abs(g) / max(abs(q["implied_mean"]), 0.05) > 0.10:
            odd.append(_L(lang, f"power gap {g:+.2f} kW", f"écart de puissance {g:+.2f} kW", f"فرق القدرة {g:+.2f} ك.و"))
        if q["diag_not_ok"] > 0:
            odd.append(_L(lang, f"{q['diag_not_ok']} min of diagnostic warnings", f"{q['diag_not_ok']} min d'alertes diagnostic",
                          f"{q['diag_not_ok']} دقيقة إنذار تشخيص"))
        if odd:
            warn(f"The verdict is normal for this minute, but the last 15 minutes show: {'; '.join(odd)}. An episode may have just ended or be starting; review the meter's episodes before closing.",
                 f"Le verdict est normal pour cette minute, mais les 15 dernières minutes montrent : {'; '.join(odd)}. Un épisode vient peut-être de finir ou commence ; revoir les épisodes du compteur avant clôture.",
                 f"الحكم طبيعي لهذه الدقيقة، لكن آخر 15 دقيقة تظهر: {'; '.join(odd)}. راجع حالات العداد قبل الإغلاق.")

    b_conf = _f(baseline.get("label_25_confidence"))
    if decision.decision_mode == "override" and not math.isnan(b_conf) and b_conf >= 0.95:
        info(f"The AI model was {b_conf * 100:.0f} % sure of {label_name(str(baseline.get('pred_label_25')), lang)} before it was overruled.",
             f"Le modèle IA était sûr à {b_conf * 100:.0f} % de {label_name(str(baseline.get('pred_label_25')), lang)} avant d'être corrigé.",
             f"كان النموذج متأكدا بنسبة {b_conf * 100:.0f} % قبل تصحيحه.")
    return out


# ─────────────────────────────────────────────────────────────────────────────
# 7. Timeline and narrative
# ─────────────────────────────────────────────────────────────────────────────
def timeline(q: Dict[str, Any], window_df: pd.DataFrame, ewma_h: float) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    flag_cols = [raw for raw, _ in SENSOR_FLAGS if raw in window_df.columns]
    flag_arr = {c: pd.to_numeric(window_df[c], errors="coerce").fillna(0).to_numpy() for c in flag_cols}
    for k in range(q["n"]):
        v = q["volt"][k]
        rows.append({
            "time": _hhmm(q["ts"][k]),
            "timestamp": str(q["ts"][k]),
            "voltage_V": None if math.isnan(v) else round(float(v), 1),
            "metered_kW": None if math.isnan(q["metered"][k]) else round(float(q["metered"][k]), 3),
            "implied_kW": None if math.isnan(q["implied"][k]) else round(float(q["implied"][k]), 3),
            "gap_kW": None if math.isnan(q["resid"][k]) else round(float(q["resid"][k]), 3),
            "neutral_A": None if math.isnan(q["neutral"][k]) else round(float(q["neutral"][k]), 2),
            "score": None if math.isnan(q["score"][k]) else round(float(q["score"][k]), 2),
            "score_alarm": bool(not math.isnan(q["score"][k]) and not math.isnan(ewma_h) and q["score"][k] > ewma_h),
            "voltage_abnormal": bool(not math.isnan(v) and not (MS212_V_MIN <= v <= MS212_V_MAX)),
            "diagnostic": str(q["diag"][k]),
            "flags": [c for c in flag_cols if flag_arr[c][k] > 0],
        })
    return rows


_SPARK = "▁▂▃▄▅▆▇█"


def sparkline(values: Sequence[Optional[float]]) -> str:
    vals = [v for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))]
    if not vals:
        return ""
    lo, hi = min(vals), max(vals)
    span = hi - lo if hi > lo else 1.0
    out = []
    for v in values:
        if v is None or (isinstance(v, float) and math.isnan(v)):
            out.append(" ")
        else:
            out.append(_SPARK[int(round((v - lo) / span * (len(_SPARK) - 1)))])
    return "".join(out)


def narrative(label: str, readings: List[Dict[str, Any]], lang: str = "en") -> Dict[str, str]:
    kn = class_knowledge(label)
    abnormal = [r for r in readings if r["status"] == "abnormal"][:2]
    if abnormal:
        parts = [f"{r['reading'].lower() if lang != 'ar' else r['reading']}: {r['measured']} ({t('expected', lang)} {r['expected']})" for r in abnormal]
        if label.startswith("normal"):
            lead = _L(lang, "However, within the last 15 minutes: ", "Cependant, sur les 15 dernières minutes : ", "لكن خلال آخر 15 دقيقة: ")
        else:
            lead = _L(lang, "On this meter, ", "Sur ce compteur, ", "على هذا العداد، ")
        ev = lead + "; ".join(parts) + "."
    else:
        ev = _L(lang, "On this meter, the key readings are within their normal ranges.",
                "Sur ce compteur, les mesures clés sont dans leurs plages normales.",
                "على هذا العداد، القراءات الأساسية ضمن نطاقها الطبيعي.")
    return {
        "cause": kn.txt("cause", lang),
        "signature": kn.txt("signature", lang),
        "evidence": ev,
        "impact": kn.txt("impact", lang),
    }


def summary_line(meter_id: str, label: str, tier1: str, confidence: float, urgency: str, lang: str = "en") -> str:
    return _L(
        lang,
        f"{meter_id}: {label_name(label, lang)} ({tier1_text(tier1, lang)}), {confidence_words(confidence, lang).lower()} ({confidence * 100:.0f} %). Visit: {urgency_text(urgency, lang).lower()}.",
        f"{meter_id} : {label_name(label, lang)} ({tier1_text(tier1, lang)}), {confidence_words(confidence, lang).lower()} ({confidence * 100:.0f} %). Intervention : {urgency_text(urgency, lang).lower()}.",
        f"{meter_id}: {label_name(label, lang)} ({tier1_text(tier1, lang)})، {confidence_words(confidence, lang)} ({confidence * 100:.0f} %). الزيارة: {urgency_text(urgency, lang)}.",
    )
