"""
EnergyMind Tunisia — Technician Report Knowledge Base
=====================================================
Fixed, reviewed text that turns model internals into language a STEG field
technician can act on. Everything here is static data: no model, no network,
no tokens. Reports are built by filling these templates with numbers measured
on the episode, so every sentence can be traced to a value in the evidence.

Contents
--------
* ``FEATURE_GLOSSARY``  — plain name, unit and meaning for every feature the
  detector (B_ewma) and the white-box escalators read.
* ``CLASS_KNOWLEDGE``   — for each of the 26 labels: plain name, cause, data
  signature, impact, severity matrix, field checklist with tools and safety.
* ``UI_TEXT``           — section titles and fixed phrases in EN / FR / AR.
* ``CONFIDENCE_BANDS``  — calibrated probability → words.

Languages: EN and FR are complete. AR covers headings, class names, feature
names, severity/urgency words, confidence bands and the summary sentence; the
longer narrative and checklist text falls back to FR, the working language of
STEG technical documents.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

LANGUAGES: Tuple[str, ...] = ("en", "fr", "ar")

# MS212 physical envelope (Sagemcom datasheet, mirrored from EscalationConfig)
MS212_V_NOMINAL = 230.0
MS212_V_MIN = 207.0
MS212_V_MAX = 253.0
MS212_F_MIN = 47.5
MS212_F_MAX = 52.5
MS212_I_MAX = 60.0
#: Largest active power a 5(60) A single-phase MS212 can physically pass.
MS212_P_MAX_KW = round(MS212_V_MAX * MS212_I_MAX / 1000.0, 1)  # 15.2 kW


# ─────────────────────────────────────────────────────────────────────────────
# Feature glossary
# ─────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class FeatureInfo:
    en: str
    fr: str
    ar: str
    unit: str = ""
    decimals: int = 2
    meaning_en: str = ""
    meaning_fr: str = ""
    #: "flag" features are 0/1 and render as Yes/No
    kind: str = "number"  # number | flag | score | category | context

    def name(self, lang: str = "en") -> str:
        return {"fr": self.fr, "ar": self.ar}.get(lang, self.en)

    def meaning(self, lang: str = "en") -> str:
        return self.meaning_fr if lang in ("fr", "ar") and self.meaning_fr else self.meaning_en


def _f(en, fr, ar, unit="", dec=2, m_en="", m_fr="", kind="number") -> FeatureInfo:
    return FeatureInfo(en, fr, ar, unit, dec, m_en, m_fr, kind)


FEATURE_GLOSSARY: Dict[str, FeatureInfo] = {
    # ── Raw MS212 measurements ───────────────────────────────────────────────
    "voltage_V": _f("Supply voltage", "Tension d'alimentation", "جهد التغذية", "V", 1,
                    "Voltage measured at the meter terminals. Normal band 207–253 V.",
                    "Tension mesurée aux bornes du compteur. Plage normale 207–253 V."),
    "frequency_Hz": _f("Grid frequency", "Fréquence réseau", "تردد الشبكة", "Hz", 2,
                       "Mains frequency. Nominal 50 Hz, MS212 band 47.5–52.5 Hz.",
                       "Fréquence du réseau. Nominale 50 Hz, plage MS212 47,5–52,5 Hz."),
    "abs_freq_dev_Hz": _f("Frequency deviation from 50 Hz", "Écart de fréquence / 50 Hz", "انحراف التردد عن 50 هرتز", "Hz", 2,
                          "How far the frequency is from 50 Hz, in either direction.",
                          "Écart absolu de la fréquence par rapport à 50 Hz."),
    "neutral_current_A": _f("Neutral current", "Courant de neutre", "تيار المحايد", "A", 2,
                            "Current returning on the neutral conductor. In a healthy single-phase supply it is close to the phase current.",
                            "Courant de retour sur le neutre. En monophasé sain, il est proche du courant de phase."),
    "derived_load_kW": _f("Metered consumption (import)", "Consommation comptée (import)", "الاستهلاك المقاس", "kW", 2,
                          "Active power the meter is registering as consumed, from the import energy register.",
                          "Puissance active enregistrée comme consommée, issue du registre d'énergie importée."),
    "derived_export_kW": _f("Metered export", "Injection comptée (export)", "الطاقة المصدرة المقاسة", "kW", 2,
                            "Active power the meter registers as sent back to the grid (solar or reversed wiring).",
                            "Puissance active enregistrée comme injectée au réseau (solaire ou câblage inversé)."),
    "derived_q1_kvar": _f("Reactive power Q1 (inductive import)", "Puissance réactive Q1 (inductif import)", "القدرة غير الفعالة Q1", "kvar", 2,
                          "Reactive power in quadrant 1, typical of motors and compressors.",
                          "Réactif quadrant 1, typique des moteurs et compresseurs."),
    "derived_q2_kvar": _f("Reactive power Q2", "Puissance réactive Q2", "القدرة غير الفعالة Q2", "kvar", 2,
                          "Reactive power in quadrant 2 (export with inductive behaviour).", "Réactif quadrant 2 (export inductif)."),
    "derived_q3_kvar": _f("Reactive power Q3", "Puissance réactive Q3", "القدرة غير الفعالة Q3", "kvar", 2,
                          "Reactive power in quadrant 3 (export with capacitive behaviour).", "Réactif quadrant 3 (export capacitif)."),
    "derived_q4_kvar": _f("Reactive power Q4 (capacitive import)", "Puissance réactive Q4 (capacitif import)", "القدرة غير الفعالة Q4", "kvar", 2,
                          "Reactive power in quadrant 4, typical of electronics and capacitor banks.", "Réactif quadrant 4, typique de l'électronique."),
    "derived_reactive_kvar": _f("Total reactive power", "Puissance réactive totale", "مجموع القدرة غير الفعالة", "kvar", 2,
                                "Sum of the four reactive quadrants.", "Somme des quatre quadrants réactifs."),
    "derived_apparent_kVA": _f("Apparent power", "Puissance apparente", "القدرة الظاهرية", "kVA", 2,
                               "Combined active and reactive power drawn.", "Puissance active et réactive combinées."),
    "derived_power_factor": _f("Power factor", "Facteur de puissance", "معامل القدرة", "", 2,
                               "Share of the current doing useful work. Healthy homes are above 0.85.",
                               "Part du courant utile. Un foyer sain est au-dessus de 0,85."),
    "derived_phase_current_A": _f("Phase current", "Courant de phase", "تيار الطور", "A", 2,
                                  "Current on the live conductor, computed from power, voltage and power factor.",
                                  "Courant sur la phase, calculé à partir de la puissance, de la tension et du cos φ."),
    "neutral_imbalance_ratio": _f("Neutral / phase current ratio", "Rapport courant neutre / phase", "نسبة تيار المحايد إلى الطور", "×", 2,
                                  "Neutral current divided by phase current. About 1 is healthy; near 0 suggests a bypassed neutral; far above 1 suggests a fault or diversion.",
                                  "Courant de neutre divisé par le courant de phase. Environ 1 = sain ; proche de 0 = neutre shunté ; très supérieur à 1 = défaut ou dérivation."),
    "residual_voltage_V": _f("Voltage gap vs. expected", "Écart de tension / attendu", "فرق الجهد عن المتوقع", "V", 1,
                             "Measured voltage minus the voltage expected from this meter's distance to the transformer and its current.",
                             "Tension mesurée moins la tension attendue selon la distance au transformateur et le courant."),
    "residual_power_kW": _f("Power gap: metered vs. neutral-implied", "Écart de puissance : compté vs. déduit du neutre", "فرق القدرة: المقاسة مقابل المستنتجة من المحايد", "kW", 2,
                            "Power the meter registers minus the power implied by the current on the neutral wire. Negative means less energy is being billed than is flowing.",
                            "Puissance comptée moins la puissance déduite du courant de neutre. Négatif = moins d'énergie facturée que d'énergie transitée."),
    "voltage_roll_mean_15m": _f("Voltage, 15-min average", "Tension, moyenne 15 min", "متوسط الجهد 15 دقيقة", "V", 1),
    "voltage_roll_std_15m": _f("Voltage variability, 15 min", "Variabilité de tension, 15 min", "تذبذب الجهد 15 دقيقة", "V", 2,
                               "How much the voltage moved over the last 15 minutes.", "Amplitude des variations de tension sur 15 min."),
    "load_roll_mean_15m": _f("Consumption, 15-min average", "Consommation, moyenne 15 min", "متوسط الاستهلاك 15 دقيقة", "kW", 2),
    "load_roll_std_15m": _f("Consumption variability, 15 min", "Variabilité de consommation, 15 min", "تذبذب الاستهلاك 15 دقيقة", "kW", 2),
    "residual_power_roll_mean_15m": _f("Power gap, 15-min average", "Écart de puissance, moyenne 15 min", "متوسط فرق القدرة 15 دقيقة", "kW", 2,
                                       "Average of the metered-vs-neutral power gap over 15 minutes. A sustained non-zero value means a persistent metering error or diversion.",
                                       "Moyenne sur 15 min de l'écart compté / neutre. Une valeur non nulle durable indique une erreur de comptage ou une dérivation."),
    "neutral_imbalance_roll_mean_15m": _f("Neutral/phase ratio, 15-min average", "Rapport neutre/phase, moyenne 15 min", "متوسط نسبة المحايد 15 دقيقة", "×", 2),
    "telecom_latency_s": _f("Communication delay", "Délai de communication", "تأخر الاتصال", "s", 0,
                            "Time between the measurement and its arrival at the head-end.", "Délai entre la mesure et sa réception au concentrateur.", "context"),
    "sin_time": _f("Time of day (cyclic)", "Heure du jour (cyclique)", "الوقت من اليوم", "", 2, kind="context"),
    "cos_time": _f("Time of day (cyclic)", "Heure du jour (cyclique)", "الوقت من اليوم", "", 2, kind="context"),
    "day_of_week": _f("Day of week", "Jour de la semaine", "يوم الأسبوع", "", 0, kind="context"),
    "is_weekend": _f("Weekend", "Week-end", "عطلة نهاية الأسبوع", "", 0, kind="flag"),
    "household_type": _f("Household type", "Type de foyer", "نوع المسكن", "", 0, kind="category"),
    "voltage_interruptions": _f("Supply interruptions counter", "Compteur de coupures", "عداد الانقطاعات", "", 0,
                                "MS212 register counting loss-of-supply events.", "Registre MS212 comptant les pertes d'alimentation."),
    "voltage_restorations": _f("Supply restorations counter", "Compteur de rétablissements", "عداد عودة التيار", "", 0),
    "power_factor_variation_detected": _f("Power-factor alarm", "Alarme facteur de puissance", "إنذار معامل القدرة", "", 0, kind="flag"),
    "magnetic_field_detected": _f("Magnetic-field sensor", "Capteur de champ magnétique", "حساس المجال المغناطيسي", "", 0,
                                  "MS212 Hall sensor triggered by a strong external magnet.", "Capteur à effet Hall MS212 déclenché par un aimant externe.", "flag"),
    "top_cover_opened": _f("Main cover opened", "Capot principal ouvert", "فتح الغطاء الرئيسي", "", 0,
                           "MS212 switch on the sealed main enclosure.", "Contact du boîtier principal scellé.", "flag"),
    "terminal_cover_opened": _f("Terminal cover opened", "Cache-bornes ouvert", "فتح غطاء الأطراف", "", 0,
                                "MS212 switch on the terminal-block cover.", "Contact du cache-bornes.", "flag"),
    "io_swap": _f("Line/load reversal sensor", "Inversion entrée/sortie", "عكس الدخل والخرج", "", 0, kind="flag"),
    "phase_neutral_swap": _f("Phase/neutral swap sensor", "Inversion phase/neutre", "عكس الطور والمحايد", "", 0, kind="flag"),
    "mains_power_cut": _f("Mains power cut", "Coupure secteur", "انقطاع التيار", "", 0, kind="flag"),
    "neutral_disturbance": _f("Neutral disturbance sensor", "Perturbation du neutre", "اضطراب المحايد", "", 0, kind="flag"),
    "breaker_state": _f("Breaker state", "État du disjoncteur", "حالة القاطع", "", 0, kind="category"),
    "auto_diagnostic": _f("Meter self-diagnostic", "Autodiagnostic compteur", "التشخيص الذاتي للعداد", "", 0, kind="category"),
    "is_missing_telemetry": _f("Telemetry missing", "Télémesure absente", "بيانات مفقودة", "", 0, kind="flag"),
    "quality_flags": _f("Data-quality bitmask", "Masque qualité données", "مؤشر جودة البيانات", "", 0, kind="category"),
    # ── EWMA drift monitor ───────────────────────────────────────────────────
    "residual_power_kW_ewma_pos": _f("Upward power-gap trend", "Tendance hausse écart puissance", "اتجاه صعود فرق القدرة", "", 2, kind="score"),
    "residual_power_kW_ewma_neg": _f("Downward power-gap trend", "Tendance baisse écart puissance", "اتجاه هبوط فرق القدرة", "", 2, kind="score"),
    "residual_power_kW_monitoring_score": _f("Power-gap persistence score", "Score de persistance écart puissance", "مؤشر استمرار فرق القدرة", "σ", 2,
                                             "How unusual and how persistent the power gap has been, in standard deviations of normal behaviour. The alarm line is about 2.5.",
                                             "Caractère inhabituel et durable de l'écart de puissance, en écarts-types du comportement normal. Seuil d'alarme ≈ 2,5.", "score"),
    "residual_voltage_V_ewma_pos": _f("Upward voltage-gap trend", "Tendance hausse écart tension", "اتجاه صعود فرق الجهد", "", 2, kind="score"),
    "residual_voltage_V_ewma_neg": _f("Downward voltage-gap trend", "Tendance baisse écart tension", "اتجاه هبوط فرق الجهد", "", 2, kind="score"),
    "residual_voltage_V_monitoring_score": _f("Voltage-gap persistence score", "Score de persistance écart tension", "مؤشر استمرار فرق الجهد", "σ", 2, kind="score"),
    "neutral_imbalance_ratio_ewma_pos": _f("Upward neutral-ratio trend", "Tendance hausse rapport neutre", "اتجاه صعود نسبة المحايد", "", 2, kind="score"),
    "neutral_imbalance_ratio_ewma_neg": _f("Downward neutral-ratio trend", "Tendance baisse rapport neutre", "اتجاه هبوط نسبة المحايد", "", 2, kind="score"),
    "neutral_imbalance_ratio_monitoring_score": _f("Neutral-ratio persistence score", "Score de persistance rapport neutre", "مؤشر استمرار نسبة المحايد", "σ", 2, kind="score"),
    # ── 15-minute escalation window features ─────────────────────────────────
    "b_tier1_conf": _f("AI confidence in category", "Confiance IA (catégorie)", "ثقة النموذج في الفئة", "%", 0, kind="context"),
    "b_label25_conf": _f("AI confidence in exact class", "Confiance IA (classe)", "ثقة النموذج في الصنف", "%", 0, kind="context"),
    "b_is_normal": _f("AI said normal", "IA : normal", "النموذج: طبيعي", "", 0, kind="flag"),
    "b_is_drift_bias": _f("AI said metering error", "IA : erreur de comptage", "النموذج: خطأ قياس", "", 0, kind="flag"),
    "b_is_cover_tamper": _f("AI said cover tamper", "IA : ouverture capot", "النموذج: فتح الغطاء", "", 0, kind="flag"),
    "ewma_any_alert": _f("Drift monitor alarm", "Alarme moniteur de dérive", "إنذار مراقب الانحراف", "", 0, kind="flag"),
    "ewma_pwr_score": _f("Power-gap persistence score", "Score de persistance écart puissance", "مؤشر استمرار فرق القدرة", "σ", 2,
                         "How unusual and persistent the power gap is, in standard deviations of normal behaviour.",
                         "Caractère inhabituel et durable de l'écart de puissance, en écarts-types.", "score"),
    "ewma_pwr_pos": _f("Upward power-gap trend", "Tendance hausse écart puissance", "اتجاه صعود فرق القدرة", "", 2, kind="score"),
    "ewma_pwr_neg": _f("Downward power-gap trend", "Tendance baisse écart puissance", "اتجاه هبوط فرق القدرة", "", 2, kind="score"),
    "ewma_pwr_slope_15m": _f("Growth rate of the power-gap score", "Vitesse de croissance du score", "معدل نمو مؤشر فرق القدرة", "σ/min", 3,
                             "How fast the persistence score is rising per minute. A rising score means a growing error (drift); flat means a fixed offset (bias).",
                             "Vitesse de hausse du score par minute. Hausse = erreur croissante (dérive) ; plat = décalage fixe (biais).", "score"),
    "ewma_neut_score": _f("Neutral-ratio persistence score", "Score de persistance rapport neutre", "مؤشر استمرار نسبة المحايد", "σ", 2, kind="score"),
    "ewma_volt_score": _f("Voltage-gap persistence score", "Score de persistance écart tension", "مؤشر استمرار فرق الجهد", "σ", 2, kind="score"),
    "res_pwr_mean_15m": _f("Power gap, 15-min average", "Écart de puissance, moyenne 15 min", "متوسط فرق القدرة 15 دقيقة", "kW", 2,
                           "Average metered-vs-neutral power gap over the window.", "Écart moyen compté / neutre sur la fenêtre."),
    "res_pwr_abs_mean_15m": _f("Power gap size, 15-min average", "Amplitude de l'écart, moyenne 15 min", "متوسط حجم فرق القدرة", "kW", 2),
    "res_pwr_slope_15m": _f("Power-gap trend per minute", "Pente de l'écart par minute", "ميل فرق القدرة في الدقيقة", "kW/min", 3),
    "res_pwr_std_15m": _f("Power-gap variability", "Variabilité de l'écart", "تذبذب فرق القدرة", "kW", 2),
    "res_volt_mean_15m": _f("Voltage gap, 15-min average", "Écart de tension, moyenne 15 min", "متوسط فرق الجهد", "V", 1),
    "neut_imb_mean_15m": _f("Neutral/phase ratio, 15-min average", "Rapport neutre/phase, moyenne 15 min", "متوسط نسبة المحايد", "×", 2),
    "voltage_V_now": _f("Supply voltage now", "Tension actuelle", "الجهد الحالي", "V", 1),
    "voltage_V_min_15m": _f("Lowest voltage, 15 min", "Tension minimale, 15 min", "أدنى جهد 15 دقيقة", "V", 1),
    "voltage_V_max_15m": _f("Highest voltage, 15 min", "Tension maximale, 15 min", "أعلى جهد 15 دقيقة", "V", 1),
    "frequency_Hz_now": _f("Grid frequency now", "Fréquence actuelle", "التردد الحالي", "Hz", 2),
    "active_import_delta_15m": _f("Energy registered in 15 min", "Énergie comptée en 15 min", "الطاقة المسجلة في 15 دقيقة", "kWh", 3),
    "flag_top_cover_any_15m": _f("Main cover opened (15 min)", "Capot principal ouvert (15 min)", "فتح الغطاء الرئيسي", "", 0, kind="flag"),
    "flag_term_cover_any_15m": _f("Terminal cover opened (15 min)", "Cache-bornes ouvert (15 min)", "فتح غطاء الأطراف", "", 0, kind="flag"),
    "flag_magnetic_any_15m": _f("Magnet detected (15 min)", "Aimant détecté (15 min)", "اكتشاف مغناطيس", "", 0, kind="flag"),
    "flag_io_swap_any_15m": _f("Line/load reversal (15 min)", "Inversion entrée/sortie (15 min)", "عكس الدخل والخرج", "", 0, kind="flag"),
    "flag_pn_swap_any_15m": _f("Phase/neutral swap (15 min)", "Inversion phase/neutre (15 min)", "عكس الطور والمحايد", "", 0, kind="flag"),
    "flag_neut_dist_any_15m": _f("Neutral disturbance (15 min)", "Perturbation neutre (15 min)", "اضطراب المحايد", "", 0, kind="flag"),
    "flag_power_cut_now": _f("Power cut now", "Coupure en cours", "انقطاع حالي", "", 0, kind="flag"),
    "diag_not_ok_now": _f("Self-diagnostic not OK now", "Autodiagnostic non OK", "التشخيص الذاتي غير سليم", "", 0, kind="flag"),
    "diag_not_ok_frac_15m": _f("Share of minutes with diagnostic warning", "Part des minutes en alerte diagnostic", "نسبة دقائق إنذار التشخيص", "%", 0, kind="number"),
}

#: Grouping used for the "evidence by area" view (plain-language domains).
DOMAIN_TEXT: Dict[str, Dict[str, str]] = {
    "Power & Load Residuals": {"en": "Power balance", "fr": "Bilan de puissance", "ar": "توازن القدرة"},
    "EWMA Drift & Persistence": {"en": "Persistence over time", "fr": "Persistance dans le temps", "ar": "الاستمرارية الزمنية"},
    "Voltage & Frequency": {"en": "Voltage & frequency", "fr": "Tension et fréquence", "ar": "الجهد والتردد"},
    "Neutral & Current": {"en": "Neutral & current", "fr": "Neutre et courant", "ar": "المحايد والتيار"},
    "Hardware Tamper & Diagnostics": {"en": "Meter sensors & diagnostics", "fr": "Capteurs et diagnostic", "ar": "حساسات العداد والتشخيص"},
    "Fast-Path Confidence Context": {"en": "AI model context", "fr": "Contexte du modèle IA", "ar": "سياق النموذج"},
    "Context & Telemetry": {"en": "Time & communication context", "fr": "Contexte horaire et télécom", "ar": "سياق الوقت والاتصال"},
}


def feature_info(name: str) -> FeatureInfo:
    """Glossary entry; unknown names get a readable fallback rather than an error."""
    if name in FEATURE_GLOSSARY:
        return FEATURE_GLOSSARY[name]
    pretty = name.replace("_", " ")
    return FeatureInfo(pretty, pretty, pretty)


def format_value(name: str, value, lang: str = "en") -> str:
    """Formats a raw feature value with its unit, or Yes/No for flags."""
    info = feature_info(name)
    if value is None:
        return "—"
    if isinstance(value, str):
        return value
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if v != v:  # NaN
        return t("missing", lang)
    if info.kind == "flag":
        return t("yes", lang) if v > 0 else t("no", lang)
    if info.unit == "%":
        return f"{v * 100:.0f} %"
    s = f"{v:,.{info.decimals}f}"
    return f"{s} {info.unit}".strip()


# ─────────────────────────────────────────────────────────────────────────────
# Class knowledge (all 26 labels in TIER1_TARGET_MAP)
# ─────────────────────────────────────────────────────────────────────────────
LEVELS = ("none", "low", "medium", "high")
URGENCY = ("none", "routine", "within_week", "within_72h", "within_24h", "immediate")


@dataclass(frozen=True)
class CheckStep:
    en: str
    fr: str
    #: Expected healthy reading, shown next to the step.
    expect_en: str = ""
    expect_fr: str = ""

    def text(self, lang: str) -> str:
        return self.fr if lang in ("fr", "ar") else self.en

    def expect(self, lang: str) -> str:
        return self.expect_fr if lang in ("fr", "ar") else self.expect_en


@dataclass(frozen=True)
class ClassKnowledge:
    name: Dict[str, str]
    cause: Dict[str, str]
    signature: Dict[str, str]
    impact: Dict[str, str]
    safety: str = "none"
    revenue: str = "none"
    customer: str = "none"
    urgency: str = "routine"
    steps: Tuple[CheckStep, ...] = ()
    tools: Dict[str, str] = field(default_factory=dict)
    safety_note: Dict[str, str] = field(default_factory=dict)
    #: Feature names whose current values are the key readings for this class
    key_readings: Tuple[str, ...] = ()
    #: True when a power gap translates into unbilled (or over-billed) energy
    revenue_from_power_gap: bool = False

    def txt(self, attr: str, lang: str) -> str:
        d: Dict[str, str] = getattr(self, attr)
        if lang in d:
            return d[lang]
        if lang == "ar" and "fr" in d:
            return d["fr"]
        return d.get("en", "")


_LIVE_WORK_EN = "Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness."
_LIVE_WORK_FR = "Travail BT sous tension : gants et outils isolés, VAT vérifié avant et après usage, ne jamais ouvrir le scellé principal sans témoin."
_TOOLS_STD_EN = "Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera"
_TOOLS_STD_FR = "Pince ampèremétrique, multimètre / VAT, sonde optique MS212 + terminal portable, kit de scellés, appareil photo"


def _k(**kw) -> ClassKnowledge:
    kw.setdefault("tools", {"en": _TOOLS_STD_EN, "fr": _TOOLS_STD_FR})
    return ClassKnowledge(**kw)


CLASS_KNOWLEDGE: Dict[str, ClassKnowledge] = {
    # ── NORMAL ───────────────────────────────────────────────────────────────
    "normal": _k(
        name={"en": "Normal consumption", "fr": "Consommation normale", "ar": "استهلاك طبيعي"},
        cause={"en": "The meter and supply behave as expected.", "fr": "Le compteur et l'alimentation se comportent normalement."},
        signature={"en": "Voltage in band, metered power consistent with the neutral current, no sensor alarms.",
                   "fr": "Tension dans la plage, puissance comptée cohérente avec le courant de neutre, aucune alarme capteur."},
        impact={"en": "None.", "fr": "Aucun."},
        urgency="none",
        steps=(CheckStep("No field visit needed. The alert was cleared by verification.", "Aucune intervention nécessaire. L'alerte a été levée par vérification."),),
        key_readings=("voltage_V_now", "res_pwr_mean_15m", "neut_imb_mean_15m"),
    ),
    "normal_export_q2": _k(
        name={"en": "Normal solar export (Q2)", "fr": "Injection solaire normale (Q2)", "ar": "تصدير شمسي طبيعي (Q2)"},
        cause={"en": "A registered PV installation is exporting energy.", "fr": "Une installation PV déclarée injecte de l'énergie."},
        signature={"en": "Export register increasing, reactive power in quadrant 2.", "fr": "Registre d'export croissant, réactif en quadrant 2."},
        impact={"en": "None, if the customer has a PV contract.", "fr": "Aucun, si le client a un contrat PV."},
        urgency="none",
        steps=(CheckStep("Confirm the customer has a declared PV contract; if not, treat as possible line/load reversal.",
                         "Vérifier que le client a un contrat PV déclaré ; sinon, traiter comme possible inversion entrée/sortie."),),
        key_readings=("voltage_V_now", "active_import_delta_15m"),
    ),
    "normal_export_q3": _k(
        name={"en": "Normal solar export (Q3)", "fr": "Injection solaire normale (Q3)", "ar": "تصدير شمسي طبيعي (Q3)"},
        cause={"en": "A registered PV inverter is exporting with capacitive behaviour.", "fr": "Un onduleur PV déclaré injecte avec un comportement capacitif."},
        signature={"en": "Export register increasing, reactive power in quadrant 3.", "fr": "Registre d'export croissant, réactif en quadrant 3."},
        impact={"en": "None, if the customer has a PV contract.", "fr": "Aucun, si le client a un contrat PV."},
        urgency="none",
        steps=(CheckStep("Confirm the declared PV contract; if none, check for line/load reversal.",
                         "Vérifier le contrat PV ; à défaut, contrôler une inversion entrée/sortie."),),
        key_readings=("voltage_V_now",),
    ),
    "normal_capacitive_q4": _k(
        name={"en": "Normal capacitive load (Q4)", "fr": "Charge capacitive normale (Q4)", "ar": "حمل سعوي طبيعي (Q4)"},
        cause={"en": "Electronic loads make the home slightly capacitive.", "fr": "Des charges électroniques rendent le foyer légèrement capacitif."},
        signature={"en": "Import with reactive power in quadrant 4.", "fr": "Import avec réactif en quadrant 4."},
        impact={"en": "None.", "fr": "Aucun."},
        urgency="none",
        steps=(CheckStep("No field visit needed.", "Aucune intervention nécessaire."),),
        key_readings=("voltage_V_now",),
    ),
    # ── FALSIFICATION / FRAUD ────────────────────────────────────────────────
    "tamper_magnetic": _k(
        name={"en": "Magnet tampering", "fr": "Fraude par aimant", "ar": "تلاعب بمغناطيس"},
        cause={"en": "A strong magnet placed on the meter saturates its current sensor so it under-reads.",
               "fr": "Un aimant puissant posé sur le compteur sature son capteur de courant, qui sous-compte."},
        signature={"en": "Metered power and current drop by 65–85 % while the home keeps consuming; the Hall sensor may trigger.",
                   "fr": "Puissance et courant comptés chutent de 65–85 % alors que le foyer consomme ; le capteur à effet Hall peut se déclencher."},
        impact={"en": "Energy theft: most of the consumption is not billed.", "fr": "Vol d'énergie : l'essentiel de la consommation n'est pas facturé."},
        safety="low", revenue="high", customer="low", urgency="within_72h",
        steps=(
            CheckStep("Inspect the meter case and surroundings for magnets, adhesive residue or shielding.",
                      "Inspecter le boîtier et ses abords : aimants, traces d'adhésif ou blindage."),
            CheckStep("Read the magnetic tamper event log with the optical probe and note the timestamps.",
                      "Lire le journal d'événements magnétiques via la sonde optique et relever les horodatages."),
            CheckStep("Clamp the live conductor and compare with the meter's instantaneous current.",
                      "Pincer la phase et comparer au courant instantané affiché.",
                      "Difference below 2 %", "Écart inférieur à 2 %"),
            CheckStep("Photograph evidence, reseal, and open a fraud file if confirmed.",
                      "Photographier, resceller et ouvrir un dossier fraude si confirmé."),
        ),
        safety_note={"en": "Do not remove a magnet with bare hands near live terminals.", "fr": "Ne pas retirer un aimant à mains nues près des bornes sous tension."},
        key_readings=("flag_magnetic_any_15m", "res_pwr_mean_15m", "neut_imb_mean_15m"),
        revenue_from_power_gap=True,
    ),
    "tamper_top_cover": _k(
        name={"en": "Main cover opened", "fr": "Ouverture du capot principal", "ar": "فتح الغطاء الرئيسي"},
        cause={"en": "The sealed main enclosure of the meter was opened, which is needed to modify its electronics.",
               "fr": "Le boîtier principal scellé a été ouvert, ce qui permet de modifier l'électronique."},
        signature={"en": "Only the cover-open switch changes; consumption can look normal.",
                   "fr": "Seul le contact d'ouverture change ; la consommation peut paraître normale."},
        impact={"en": "Suspected fraud preparation; the meter's accuracy can no longer be trusted.",
                "fr": "Préparation de fraude suspectée ; la précision du compteur n'est plus garantie."},
        safety="medium", revenue="medium", customer="low", urgency="within_72h",
        steps=(
            CheckStep("Inspect the ultrasonic weld seam of the case for pry marks or cracks.",
                      "Inspecter la soudure ultrason du boîtier : traces de levier ou fissures."),
            CheckStep("Read the cover-open event timestamp from the meter log.",
                      "Lire l'horodatage d'ouverture dans le journal du compteur."),
            CheckStep("Compare metered current with a clamp reading.", "Comparer le courant compté avec la pince.",
                      "Difference below 2 %", "Écart inférieur à 2 %"),
            CheckStep("If the seal is broken, replace the meter and send it to the lab.",
                      "Si le scellé est rompu, remplacer le compteur et l'envoyer au laboratoire."),
        ),
        safety_note={"en": _LIVE_WORK_EN, "fr": _LIVE_WORK_FR},
        key_readings=("flag_top_cover_any_15m", "res_pwr_mean_15m"),
    ),
    "tamper_terminal_cover": _k(
        name={"en": "Terminal cover opened", "fr": "Ouverture du cache-bornes", "ar": "فتح غطاء الأطراف"},
        cause={"en": "The terminal cover was removed, giving access to the wiring for a bypass or tap.",
               "fr": "Le cache-bornes a été retiré, donnant accès au câblage pour un shunt ou un piquage."},
        signature={"en": "Terminal-cover switch triggered; consumption may look normal.",
                   "fr": "Contact du cache-bornes déclenché ; la consommation peut paraître normale."},
        impact={"en": "Possible bypass of the meter; unbilled energy if a bridge was installed.",
                "fr": "Contournement possible du compteur ; énergie non facturée si un pont a été posé."},
        safety="medium", revenue="medium", customer="low", urgency="within_72h",
        steps=(
            CheckStep("Check the terminal cover seal screw and ferrule.", "Vérifier la vis de scellé et la ferrule du cache-bornes."),
            CheckStep("Look for bridges, extra conductors or loose screws on the terminal block.",
                      "Rechercher ponts, conducteurs supplémentaires ou vis desserrées sur le bornier."),
            CheckStep("Clamp the incoming and outgoing phase; both must carry the same current.",
                      "Pincer la phase amont et aval ; le courant doit être identique.", "Equal within 2 %", "Égaux à 2 % près"),
        ),
        safety_note={"en": _LIVE_WORK_EN, "fr": _LIVE_WORK_FR},
        key_readings=("flag_term_cover_any_15m", "res_pwr_mean_15m"),
    ),
    "tamper_io_swap": _k(
        name={"en": "Line/load reversal", "fr": "Inversion entrée/sortie", "ar": "عكس الدخل والخرج"},
        cause={"en": "Supply and load wires were swapped so consumption is counted as export.",
               "fr": "Arrivée et départ ont été inversés : la consommation est comptée comme injection."},
        signature={"en": "Import register stops while export grows, for a customer without solar.",
                   "fr": "Le registre d'import s'arrête et l'export augmente, chez un client sans solaire."},
        impact={"en": "Full consumption unbilled, possibly credited to the customer.", "fr": "Consommation entièrement non facturée, voire créditée."},
        safety="medium", revenue="high", customer="low", urgency="within_24h",
        steps=(
            CheckStep("Check wiring polarity on the terminal block (line in / load out).",
                      "Vérifier la polarité du câblage au bornier (arrivée / départ)."),
            CheckStep("Confirm whether the customer has a PV contract.", "Vérifier si le client a un contrat PV."),
            CheckStep("Read import and export registers and compare with the last billing.",
                      "Relever les registres import/export et comparer à la dernière facture."),
        ),
        safety_note={"en": _LIVE_WORK_EN, "fr": _LIVE_WORK_FR},
        key_readings=("flag_io_swap_any_15m", "active_import_delta_15m"),
        revenue_from_power_gap=True,
    ),
    "tamper_phase_neutral_swap": _k(
        name={"en": "Phase/neutral swap or neutral bypass", "fr": "Inversion phase/neutre ou neutre shunté", "ar": "عكس الطور والمحايد"},
        cause={"en": "Phase and neutral were swapped or the neutral was diverted to earth, so the return current bypasses the meter.",
               "fr": "Phase et neutre inversés ou neutre dévié à la terre : le courant de retour contourne le compteur."},
        signature={"en": "Neutral current collapses to almost zero while phase current stays normal.",
                   "fr": "Le courant de neutre tombe presque à zéro alors que le courant de phase reste normal."},
        impact={"en": "Energy theft and an electric-shock hazard: exposed parts may be live.",
                "fr": "Vol d'énergie et risque d'électrisation : des masses peuvent être sous tension."},
        safety="high", revenue="high", customer="medium", urgency="within_24h",
        steps=(
            CheckStep("Test phase and neutral polarity against the feeder reference before touching anything.",
                      "Tester la polarité phase/neutre par rapport à la référence réseau avant tout contact."),
            CheckStep("Clamp phase and neutral separately.", "Pincer séparément phase et neutre.",
                      "Neutral ≈ phase current", "Neutre ≈ courant de phase"),
            CheckStep("Look for a link from neutral to earth or to a water pipe.", "Rechercher une liaison neutre–terre ou neutre–canalisation."),
        ),
        safety_note={"en": "Shock hazard: metal parts may be live. Verify absence of voltage on enclosures first. " + _LIVE_WORK_EN,
                     "fr": "Risque d'électrisation : des masses peuvent être sous tension. Vérifier d'abord l'absence de tension. " + _LIVE_WORK_FR},
        key_readings=("flag_pn_swap_any_15m", "neut_imb_mean_15m"),
        revenue_from_power_gap=True,
    ),
    "tamper_multiple": _k(
        name={"en": "Combined tampering", "fr": "Fraude combinée", "ar": "تلاعب مركب"},
        cause={"en": "Several techniques at once, typically a magnet plus a neutral bypass.",
               "fr": "Plusieurs techniques simultanées, typiquement aimant + neutre shunté."},
        signature={"en": "Metered power suppressed, neutral current near zero, several tamper sensors active.",
                   "fr": "Puissance comptée réduite, neutre presque nul, plusieurs capteurs de fraude actifs."},
        impact={"en": "Organised theft with a shock hazard.", "fr": "Fraude organisée avec risque d'électrisation."},
        safety="high", revenue="high", customer="medium", urgency="within_24h",
        steps=(
            CheckStep("Visit with two agents; secure the site and photograph before touching.",
                      "Intervenir à deux agents ; sécuriser et photographier avant toute manipulation."),
            CheckStep("Check for magnets, broken terminal seal and neutral-to-earth links.",
                      "Rechercher aimants, scellé de bornier rompu et liaison neutre–terre."),
            CheckStep("Clamp phase and neutral and compare with the meter display.", "Pincer phase et neutre et comparer à l'afficheur."),
            CheckStep("Replace the meter and open a fraud file.", "Remplacer le compteur et ouvrir un dossier fraude."),
        ),
        safety_note={"en": "Shock hazard. " + _LIVE_WORK_EN, "fr": "Risque d'électrisation. " + _LIVE_WORK_FR},
        key_readings=("flag_magnetic_any_15m", "flag_term_cover_any_15m", "neut_imb_mean_15m"),
        revenue_from_power_gap=True,
    ),
    "neutral_disturbance": _k(
        name={"en": "Neutral disturbance", "fr": "Perturbation du neutre", "ar": "اضطراب المحايد"},
        cause={"en": "The neutral path is being interfered with, often a partial neutral diversion.",
               "fr": "Le chemin du neutre est perturbé, souvent une dérivation partielle du neutre."},
        signature={"en": "Neutral current low and erratic compared with phase current; neutral-disturbance sensor active.",
                   "fr": "Courant de neutre faible et erratique par rapport à la phase ; capteur de perturbation actif."},
        impact={"en": "Under-billing and possible floating-neutral overvoltage at the customer.",
                "fr": "Sous-facturation et risque de surtension par neutre flottant chez le client."},
        safety="medium", revenue="medium", customer="medium", urgency="within_72h",
        steps=(
            CheckStep("Clamp neutral and phase and compare.", "Pincer neutre et phase et comparer.", "Neutral ≈ phase", "Neutre ≈ phase"),
            CheckStep("Check neutral connections at the meter and the service drop for corrosion or looseness.",
                      "Vérifier les connexions du neutre au compteur et au branchement : corrosion, desserrage."),
        ),
        safety_note={"en": _LIVE_WORK_EN, "fr": _LIVE_WORK_FR},
        key_readings=("flag_neut_dist_any_15m", "neut_imb_mean_15m"),
        revenue_from_power_gap=True,
    ),
    # ── GENUINE GRID EVENTS ──────────────────────────────────────────────────
    "power_cut": _k(
        name={"en": "Power cut", "fr": "Coupure de courant", "ar": "انقطاع التيار"},
        cause={"en": "Supply lost upstream (feeder or transformer outage) or the breaker opened.",
               "fr": "Perte d'alimentation en amont (départ ou transformateur) ou ouverture du disjoncteur."},
        signature={"en": "Voltage, current and power at zero; power-cut flag and breaker OPEN.",
                   "fr": "Tension, courant et puissance à zéro ; drapeau coupure et disjoncteur OUVERT."},
        impact={"en": "Customer without electricity.", "fr": "Client privé d'électricité."},
        safety="medium", revenue="low", customer="high", urgency="immediate",
        steps=(
            CheckStep("Check whether neighbouring meters on the same feeder are also off (outage vs. single customer).",
                      "Vérifier si les compteurs voisins du même départ sont aussi coupés (panne réseau vs. client isolé)."),
            CheckStep("Check breaker state and the last-gasp interruption counter.", "Vérifier l'état du disjoncteur et le compteur de coupures."),
        ),
        safety_note={"en": "Treat all conductors as live: supply can return at any time.", "fr": "Considérer tous les conducteurs sous tension : le courant peut revenir à tout moment."},
        key_readings=("flag_power_cut_now", "voltage_V_now"),
    ),
    "voltage_interruption": _k(
        name={"en": "Short voltage interruption", "fr": "Interruption brève de tension", "ar": "انقطاع قصير للجهد"},
        cause={"en": "A brief loss of supply, typically a recloser operation upstream.", "fr": "Perte brève d'alimentation, typiquement un réenclenchement en amont."},
        signature={"en": "Interruption and restoration counters increase within minutes.", "fr": "Les compteurs de coupure et de rétablissement augmentent en quelques minutes."},
        impact={"en": "Brief outage; repeated events point to a weak feeder.", "fr": "Coupure brève ; des répétitions signalent un départ fragile."},
        safety="low", customer="medium", urgency="within_week",
        steps=(CheckStep("Check whether the feeder had recloser operations at the same time.", "Vérifier les réenclenchements du départ à la même heure."),),
        key_readings=("voltage_V_min_15m",),
    ),
    "undervoltage": _k(
        name={"en": "Undervoltage", "fr": "Sous-tension", "ar": "انخفاض الجهد"},
        cause={"en": "Supply voltage below 207 V: overloaded transformer, long feeder, loose connection or wrong tap.",
               "fr": "Tension inférieure à 207 V : transformateur surchargé, départ long, connexion desserrée ou mauvaise prise."},
        signature={"en": "Voltage below the 207 V limit for several minutes.", "fr": "Tension sous la limite de 207 V pendant plusieurs minutes."},
        impact={"en": "Appliances malfunction and motors overheat.", "fr": "Dysfonctionnement des appareils, échauffement des moteurs."},
        safety="low", customer="high", urgency="within_24h",
        steps=(
            CheckStep("Measure voltage at the service drop.", "Mesurer la tension au branchement.", "207–253 V", "207–253 V"),
            CheckStep("Compare with neighbours on the same feeder to separate local from network causes.",
                      "Comparer aux voisins du même départ pour distinguer cause locale et réseau."),
            CheckStep("Check transformer tap setting and neutral connections.", "Vérifier la prise du transformateur et les connexions du neutre."),
        ),
        key_readings=("voltage_V_now", "voltage_V_min_15m"),
    ),
    "overvoltage": _k(
        name={"en": "Overvoltage", "fr": "Surtension", "ar": "ارتفاع الجهد"},
        cause={"en": "Supply voltage above 253 V: wrong transformer tap, light load at night, or a broken neutral.",
               "fr": "Tension supérieure à 253 V : mauvaise prise du transformateur, faible charge nocturne ou neutre coupé."},
        signature={"en": "Voltage above the 253 V limit.", "fr": "Tension au-dessus de la limite de 253 V."},
        impact={"en": "Damage to appliances; a broken neutral is a fire risk.", "fr": "Détérioration des appareils ; un neutre coupé est un risque d'incendie."},
        safety="high", customer="high", urgency="within_24h",
        steps=(
            CheckStep("Measure voltage at the service drop.", "Mesurer la tension au branchement.", "207–253 V", "207–253 V"),
            CheckStep("Check the neutral for continuity (floating neutral).", "Contrôler la continuité du neutre (neutre flottant)."),
            CheckStep("Check transformer tap and regulator.", "Contrôler la prise du transformateur et le régleur."),
        ),
        safety_note={"en": "Floating neutral: risk of fire and shock at the customer.", "fr": "Neutre flottant : risque d'incendie et d'électrisation chez le client."},
        key_readings=("voltage_V_now", "voltage_V_max_15m"),
    ),
    "frequency_deviation": _k(
        name={"en": "Frequency deviation", "fr": "Écart de fréquence", "ar": "انحراف التردد"},
        cause={"en": "Grid frequency away from 50 Hz, a system-wide generation/load imbalance or a local islanded source.",
               "fr": "Fréquence éloignée de 50 Hz : déséquilibre production/consommation ou source locale îlotée."},
        signature={"en": "Frequency more than 0.5 Hz from 50 Hz.", "fr": "Fréquence à plus de 0,5 Hz de 50 Hz."},
        impact={"en": "Usually a network-level event; if only this meter, suspect a local generator.",
                "fr": "En général un événement réseau ; si seul ce compteur, suspecter un groupe local."},
        safety="low", customer="low", urgency="within_week",
        steps=(CheckStep("Check whether neighbouring meters see the same frequency.", "Vérifier si les compteurs voisins voient la même fréquence."),
               CheckStep("If isolated, look for a generator or inverter running in island mode.", "Si isolé, rechercher un groupe ou onduleur en îlotage.")),
        key_readings=("frequency_Hz_now",),
    ),
    # ── EQUIPMENT FAULTS ─────────────────────────────────────────────────────
    "neutral_current_imbalance": _k(
        name={"en": "Neutral current imbalance", "fr": "Déséquilibre du courant de neutre", "ar": "عدم توازن تيار المحايد"},
        cause={"en": "Much more current on the neutral than on the phase: shared neutral, wiring fault or diversion.",
               "fr": "Beaucoup plus de courant sur le neutre que sur la phase : neutre commun, défaut de câblage ou dérivation."},
        signature={"en": "Neutral current 2.5–4.5 times the phase current.", "fr": "Courant de neutre 2,5 à 4,5 fois le courant de phase."},
        impact={"en": "Overheating of the neutral conductor and wrong billing.", "fr": "Échauffement du neutre et facturation erronée."},
        safety="medium", revenue="low", customer="medium", urgency="within_72h",
        steps=(CheckStep("Clamp phase and neutral.", "Pincer phase et neutre.", "Neutral ≈ phase", "Neutre ≈ phase"),
               CheckStep("Look for a neutral shared with a neighbour.", "Rechercher un neutre partagé avec un voisin.")),
        safety_note={"en": _LIVE_WORK_EN, "fr": _LIVE_WORK_FR},
        key_readings=("neut_imb_mean_15m",),
    ),
    "overcurrent": _k(
        name={"en": "Overcurrent", "fr": "Surintensité", "ar": "تيار زائد"},
        cause={"en": "Current above the meter's 60 A rating: overload or short circuit downstream.",
               "fr": "Courant supérieur aux 60 A du compteur : surcharge ou court-circuit en aval."},
        signature={"en": "Phase current 72–85 A.", "fr": "Courant de phase 72–85 A."},
        impact={"en": "Heating of the meter and cables, fire risk.", "fr": "Échauffement du compteur et des câbles, risque d'incendie."},
        safety="high", customer="medium", urgency="within_24h",
        steps=(CheckStep("Clamp the phase current.", "Pincer le courant de phase.", "≤ 60 A", "≤ 60 A"),
               CheckStep("Check terminal block for heat damage (discoloured plastic).", "Rechercher des traces d'échauffement au bornier."),
               CheckStep("Check the customer breaker rating matches the contract.", "Vérifier que le calibre du disjoncteur correspond au contrat.")),
        safety_note={"en": "Hot terminals: use thermal camera if available. " + _LIVE_WORK_EN, "fr": "Bornes chaudes : caméra thermique si disponible. " + _LIVE_WORK_FR},
        key_readings=("neut_imb_mean_15m",),
    ),
    "poor_power_factor": _k(
        name={"en": "Poor power factor", "fr": "Mauvais facteur de puissance", "ar": "معامل قدرة ضعيف"},
        cause={"en": "Large inductive loads (motors, pumps) without compensation.", "fr": "Charges inductives importantes (moteurs, pompes) sans compensation."},
        signature={"en": "Power factor 0.45–0.60 with high reactive power.", "fr": "Facteur de puissance 0,45–0,60 avec réactif élevé."},
        impact={"en": "Extra losses on the network; possible undeclared commercial use.", "fr": "Pertes réseau supplémentaires ; usage commercial non déclaré possible."},
        safety="none", revenue="low", customer="low", urgency="within_week",
        steps=(CheckStep("Identify large motors or pumps at the premises.", "Identifier les gros moteurs ou pompes sur place."),
               CheckStep("Check the contract category matches the usage.", "Vérifier que la catégorie de contrat correspond à l'usage.")),
        key_readings=(),
    ),
    "device_fault": _k(
        name={"en": "Meter hardware fault", "fr": "Défaut matériel du compteur", "ar": "عطل في العداد"},
        cause={"en": "The meter's measuring electronics failed.", "fr": "L'électronique de mesure du compteur est défaillante."},
        signature={"en": "All measurements at zero with self-diagnostic ERROR while supply is present.",
                   "fr": "Toutes les mesures à zéro avec autodiagnostic ERREUR alors que l'alimentation est présente."},
        impact={"en": "No energy is billed until the meter is replaced.", "fr": "Aucune énergie facturée tant que le compteur n'est pas remplacé."},
        safety="low", revenue="high", customer="low", urgency="within_72h",
        steps=(CheckStep("Confirm supply is present at the terminals.", "Confirmer la présence de tension aux bornes.", "207–253 V", "207–253 V"),
               CheckStep("Read the diagnostic error code with the optical probe.", "Lire le code d'erreur via la sonde optique."),
               CheckStep("Replace the meter.", "Remplacer le compteur.")),
        safety_note={"en": _LIVE_WORK_EN, "fr": _LIVE_WORK_FR},
        key_readings=("diag_not_ok_frac_15m", "voltage_V_now"),
    ),
    # ── DATA QUALITY ─────────────────────────────────────────────────────────
    "constant_bias": _k(
        name={"en": "Constant metering offset", "fr": "Biais de comptage constant", "ar": "انحراف قياس ثابت"},
        cause={"en": "The meter over- or under-reads by a fixed percentage (calibration or current-sensor error).",
               "fr": "Le compteur sur- ou sous-compte d'un pourcentage fixe (étalonnage ou capteur de courant)."},
        signature={"en": "A steady gap between metered power and the power implied by the neutral current, not growing over time.",
                   "fr": "Écart stable entre puissance comptée et puissance déduite du neutre, sans croissance dans le temps."},
        impact={"en": "Billing is wrong by a fixed percentage: lost revenue if under-reading, customer over-billed if over-reading.",
                "fr": "Facturation erronée d'un pourcentage fixe : perte si sous-comptage, client surfacturé si sur-comptage."},
        safety="none", revenue="medium", customer="medium", urgency="within_week",
        steps=(
            CheckStep("With all loads off (main breaker open), the meter must read zero power.",
                      "Disjoncteur ouvert, le compteur doit afficher une puissance nulle.", "0.00 kW", "0,00 kW"),
            CheckStep("Clamp the live conductor under load and compare with the meter display.",
                      "Pincer la phase en charge et comparer à l'afficheur.", "Difference below 1 % (IEC class 1)", "Écart inférieur à 1 % (classe 1 CEI)"),
            CheckStep("If out of class, replace the meter and send it for bench calibration.",
                      "Si hors classe, remplacer le compteur et l'envoyer en étalonnage."),
        ),
        key_readings=("res_pwr_mean_15m", "ewma_pwr_score", "ewma_pwr_slope_15m"),
        revenue_from_power_gap=True,
    ),
    "meter_drift": _k(
        name={"en": "Progressive metering drift", "fr": "Dérive progressive du comptage", "ar": "انحراف قياس تدريجي"},
        cause={"en": "The meter's error grows over time (ageing sensor or failing calibration).",
               "fr": "L'erreur du compteur augmente avec le temps (capteur vieillissant ou étalonnage défaillant)."},
        signature={"en": "The gap between metered and neutral-implied power keeps growing minute after minute.",
                   "fr": "L'écart entre puissance comptée et puissance déduite du neutre augmente minute après minute."},
        impact={"en": "Billing error that worsens until the meter is replaced.", "fr": "Erreur de facturation qui s'aggrave jusqu'au remplacement."},
        safety="none", revenue="medium", customer="medium", urgency="within_week",
        steps=(
            CheckStep("Compare the meter's instantaneous power with a clamp reference over 5 minutes.",
                      "Comparer la puissance instantanée à une pince de référence pendant 5 minutes.", "Difference below 1 %", "Écart inférieur à 1 %"),
            CheckStep("Read the metrology log for calibration events.", "Lire le journal de métrologie (événements d'étalonnage)."),
            CheckStep("Replace and bench-test the meter if out of IEC class 1.", "Remplacer et tester au banc si hors classe 1 CEI."),
        ),
        key_readings=("res_pwr_mean_15m", "ewma_pwr_score", "ewma_pwr_slope_15m"),
        revenue_from_power_gap=True,
    ),
    "missing_data": _k(
        name={"en": "Missing telemetry", "fr": "Télémesures manquantes", "ar": "بيانات مفقودة"},
        cause={"en": "Readings did not reach the head-end: PLC/GPRS link problem.", "fr": "Les mesures n'arrivent pas au concentrateur : liaison CPL/GPRS."},
        signature={"en": "Voltage, frequency and neutral current missing while the meter is otherwise alive.",
                   "fr": "Tension, fréquence et courant de neutre absents alors que le compteur fonctionne."},
        impact={"en": "Blind spot for monitoring; billing estimated.", "fr": "Zone aveugle pour la supervision ; facturation estimée."},
        safety="none", revenue="low", customer="none", urgency="within_week",
        steps=(CheckStep("Check the data concentrator for this meter's communication status.", "Vérifier l'état de communication au concentrateur."),
               CheckStep("Check PLC signal quality or GPRS coverage at the site.", "Vérifier la qualité CPL ou la couverture GPRS sur site.")),
        tools={"en": "Concentrator access, PLC analyser / GPRS signal tester", "fr": "Accès concentrateur, analyseur CPL / testeur GPRS"},
        key_readings=(),
    ),
    "dropout": _k(
        name={"en": "Sensor dropout", "fr": "Perte des capteurs", "ar": "توقف الحساسات"},
        cause={"en": "The meter reports zero voltage and current while its breaker is closed: front-end failure.",
               "fr": "Le compteur indique tension et courant nuls alors que le disjoncteur est fermé : défaillance de l'étage de mesure."},
        signature={"en": "All channels at zero, breaker CLOSED, no power-cut flag.", "fr": "Toutes les voies à zéro, disjoncteur FERMÉ, pas de drapeau coupure."},
        impact={"en": "Consumption not measured.", "fr": "Consommation non mesurée."},
        safety="low", revenue="high", customer="none", urgency="within_72h",
        steps=(CheckStep("Measure voltage at the terminals to confirm supply is present.", "Mesurer la tension aux bornes.", "207–253 V", "207–253 V"),
               CheckStep("If supply is present and the meter reads zero, replace it.", "Si la tension est présente et le compteur affiche zéro, le remplacer.")),
        safety_note={"en": _LIVE_WORK_EN, "fr": _LIVE_WORK_FR},
        key_readings=("voltage_V_now",),
    ),
    "random_corruption": _k(
        name={"en": "Corrupted readings", "fr": "Mesures corrompues", "ar": "قراءات تالفة"},
        cause={"en": "Physically impossible values from an internal converter or memory error.",
               "fr": "Valeurs physiquement impossibles dues à une erreur du convertisseur ou de la mémoire."},
        signature={"en": "Voltage readings of 750–999 V, often with diagnostic ERROR.", "fr": "Tensions de 750 à 999 V, souvent avec autodiagnostic ERREUR."},
        impact={"en": "Data unusable; the meter may need firmware or replacement.", "fr": "Données inexploitables ; firmware ou remplacement nécessaire."},
        safety="none", revenue="low", customer="none", urgency="within_week",
        steps=(CheckStep("Measure real voltage at the terminals.", "Mesurer la tension réelle aux bornes.", "207–253 V", "207–253 V"),
               CheckStep("Read firmware version and error log; update or replace.", "Lire la version firmware et le journal ; mettre à jour ou remplacer.")),
        key_readings=("voltage_V_max_15m", "diag_not_ok_frac_15m"),
    ),
    "energy_power_mismatch": _k(
        name={"en": "Energy register mismatch", "fr": "Incohérence registre d'énergie", "ar": "عدم تطابق سجل الطاقة"},
        cause={"en": "The energy register advances more slowly than the measured power implies.",
               "fr": "Le registre d'énergie avance moins vite que ne l'implique la puissance mesurée."},
        signature={"en": "Import register increment about half of the integrated power.", "fr": "Incrément du registre import ≈ moitié de la puissance intégrée."},
        impact={"en": "About half of the energy is not billed.", "fr": "Environ la moitié de l'énergie n'est pas facturée."},
        safety="none", revenue="high", customer="low", urgency="within_72h",
        steps=(CheckStep("Read the import register twice, 15 minutes apart, and compare with clamp power × time.",
                         "Relever le registre import à 15 min d'intervalle et comparer à puissance pincée × durée."),
               CheckStep("Check meter clock synchronisation and register rollover.", "Vérifier la synchronisation horaire et le rebouclage du registre.")),
        key_readings=("active_import_delta_15m",),
        revenue_from_power_gap=True,
    ),
}


def class_knowledge(label: str) -> ClassKnowledge:
    if label in CLASS_KNOWLEDGE:
        return CLASS_KNOWLEDGE[label]
    pretty = label.replace("_", " ")
    return ClassKnowledge(
        name={"en": pretty, "fr": pretty, "ar": pretty},
        cause={"en": "No reviewed description for this class yet.", "fr": "Pas encore de description validée pour cette classe."},
        signature={"en": "", "fr": ""},
        impact={"en": "", "fr": ""},
        steps=(CheckStep("Inspect the meter's diagnostic registers and terminal/enclosure integrity.",
                         "Inspecter les registres de diagnostic et l'intégrité du bornier et du boîtier."),),
    )


# ─────────────────────────────────────────────────────────────────────────────
# Fixed UI text, confidence bands, severity vocabulary
# ─────────────────────────────────────────────────────────────────────────────
UI_TEXT: Dict[str, Dict[str, str]] = {
    "title": {"en": "Technician Field Report", "fr": "Rapport d'intervention technicien", "ar": "تقرير الفني الميداني"},
    "meter": {"en": "Meter", "fr": "Compteur", "ar": "العداد"},
    "time": {"en": "Time", "fr": "Heure", "ar": "الوقت"},
    "s_summary": {"en": "What happened", "fr": "Ce qui s'est passé", "ar": "ماذا حدث"},
    "s_why": {"en": "Why the system thinks so", "fr": "Pourquoi le système le pense", "ar": "لماذا يعتقد النظام ذلك"},
    "s_readings": {"en": "Key readings: measured vs. expected", "fr": "Mesures clés : mesuré vs. attendu", "ar": "القراءات الأساسية: المقاس مقابل المتوقع"},
    "s_evidence": {"en": "Evidence for and against", "fr": "Éléments pour et contre", "ar": "الأدلة المؤيدة والمعارضة"},
    "s_not": {"en": "Why not something else", "fr": "Pourquoi pas autre chose", "ar": "لماذا ليس شيئا آخر"},
    "s_flip": {"en": "What would change the verdict", "fr": "Ce qui changerait le verdict", "ar": "ما الذي يغير الحكم"},
    "s_timeline": {"en": "Last 15 minutes", "fr": "15 dernières minutes", "ar": "آخر 15 دقيقة"},
    "s_similar": {"en": "Similar past cases", "fr": "Cas similaires passés", "ar": "حالات مماثلة سابقة"},
    "s_checks": {"en": "Data checks", "fr": "Contrôles des données", "ar": "فحوص البيانات"},
    "s_actions": {"en": "Field checklist", "fr": "Liste d'intervention", "ar": "قائمة المهام الميدانية"},
    "s_severity": {"en": "Priority", "fr": "Priorité", "ar": "الأولوية"},
    "s_appendix": {"en": "Engineering appendix (audit trail)", "fr": "Annexe technique (traçabilité)", "ar": "ملحق هندسي (أثر التدقيق)"},
    "verdict": {"en": "Verdict", "fr": "Verdict", "ar": "الحكم"},
    "category": {"en": "Category", "fr": "Catégorie", "ar": "الفئة"},
    "confidence": {"en": "Confidence", "fr": "Confiance", "ar": "الثقة"},
    "decided_by": {"en": "Decided by", "fr": "Décidé par", "ar": "صاحب القرار"},
    "safety": {"en": "Safety risk", "fr": "Risque sécurité", "ar": "خطر السلامة"},
    "revenue": {"en": "Revenue impact", "fr": "Impact financier", "ar": "الأثر المالي"},
    "customer": {"en": "Customer impact", "fr": "Impact client", "ar": "الأثر على الزبون"},
    "urgency": {"en": "Visit", "fr": "Intervention", "ar": "الزيارة"},
    "tools": {"en": "Bring", "fr": "Matériel", "ar": "المعدات"},
    "safety_note": {"en": "Safety", "fr": "Sécurité", "ar": "السلامة"},
    "expected": {"en": "expected", "fr": "attendu", "ar": "المتوقع"},
    "measured": {"en": "Measured", "fr": "Mesuré", "ar": "المقاس"},
    "expect_col": {"en": "Expected / limit", "fr": "Attendu / limite", "ar": "المتوقع / الحد"},
    "reading": {"en": "Reading", "fr": "Mesure", "ar": "القراءة"},
    "status": {"en": "Status", "fr": "État", "ar": "الحالة"},
    "supports": {"en": "Supports the verdict", "fr": "Soutient le verdict", "ar": "يدعم الحكم"},
    "against": {"en": "Argues against", "fr": "Va contre", "ar": "يعارض الحكم"},
    "share": {"en": "share of evidence", "fr": "part des éléments", "ar": "نسبة الأدلة"},
    "yes": {"en": "Yes", "fr": "Oui", "ar": "نعم"},
    "no": {"en": "No", "fr": "Non", "ar": "لا"},
    "missing": {"en": "missing", "fr": "absent", "ar": "مفقود"},
    "ok": {"en": "OK", "fr": "OK", "ar": "سليم"},
    "abnormal": {"en": "Abnormal", "fr": "Anormal", "ar": "غير طبيعي"},
    "none_found": {"en": "None found.", "fr": "Aucun.", "ar": "لا يوجد."},
    "all_checks_ok": {"en": "All readings are physically plausible.", "fr": "Toutes les mesures sont physiquement plausibles.", "ar": "كل القراءات معقولة فيزيائيا."},
    "ai_model": {"en": "AI model (XGBoost)", "fr": "Modèle IA (XGBoost)", "ar": "نموذج الذكاء الاصطناعي"},
    "rule_engine": {"en": "Physics rules", "fr": "Règles physiques", "ar": "القواعد الفيزيائية"},
    "decision_tree": {"en": "Verification tree", "fr": "Arbre de vérification", "ar": "شجرة التحقق"},
    "scorecard": {"en": "Risk scorecard", "fr": "Grille de score", "ar": "بطاقة المخاطر"},
    "case_matcher": {"en": "Case matcher", "fr": "Comparaison de cas", "ar": "مطابقة الحالات"},
    "kwh_day": {"en": "kWh/day", "fr": "kWh/jour", "ar": "ك.و.س/يوم"},
    "s_root_cause": {"en": "Likely root cause", "fr": "Cause racine probable", "ar": "السبب الجذري المرجح"},
    "rc_runner_up": {"en": "Runner-up", "fr": "Deuxième hypothèse", "ar": "الاحتمال الثاني"},
    "rc_confidence": {"en": "Confidence", "fr": "Confiance", "ar": "الثقة"},
    "rc_trail": {"en": "How it was found", "fr": "Comment elle a été trouvée", "ar": "كيف تم التوصل إليه"},
    "rc_discarded": {"en": "Ruled out", "fr": "Écartées", "ar": "احتمالات مستبعدة"},
    "rc_translated": {"en": "Translated from the investigation's original language", "fr": "Traduit depuis la langue d'origine de l'enquête",
                      "ar": "مترجم من لغة التحقيق الأصلية"},
    "rc_source_llm": {"en": "AI investigator", "fr": "Enquêteur IA", "ar": "المحقق الذكي"},
    "rc_source_rule": {"en": "Rule baseline", "fr": "Règles de référence", "ar": "القواعد المرجعية"},
    "rc_source_fallback": {"en": "Rule baseline — LLM unavailable", "fr": "Règles de référence — IA indisponible",
                           "ar": "القواعد المرجعية — الذكاء الاصطناعي غير متاح"},
    "rc_family_wrong": {"en": "The anomaly class looks wrong; suggested family",
                        "fr": "La classe d'anomalie semble erronée ; famille suggérée",
                        "ar": "يبدو أن فئة الشذوذ خاطئة؛ العائلة المقترحة"},
}

LEVEL_TEXT: Dict[str, Dict[str, str]] = {
    "none": {"en": "None", "fr": "Aucun", "ar": "لا يوجد"},
    "low": {"en": "Low", "fr": "Faible", "ar": "منخفض"},
    "medium": {"en": "Medium", "fr": "Moyen", "ar": "متوسط"},
    "high": {"en": "High", "fr": "Élevé", "ar": "مرتفع"},
}

URGENCY_TEXT: Dict[str, Dict[str, str]] = {
    "none": {"en": "No visit needed", "fr": "Pas d'intervention", "ar": "لا حاجة للزيارة"},
    "routine": {"en": "Next routine round", "fr": "Prochaine tournée", "ar": "في الجولة القادمة"},
    "within_week": {"en": "Within a week", "fr": "Sous une semaine", "ar": "خلال أسبوع"},
    "within_72h": {"en": "Within 72 hours", "fr": "Sous 72 heures", "ar": "خلال 72 ساعة"},
    "within_24h": {"en": "Within 24 hours", "fr": "Sous 24 heures", "ar": "خلال 24 ساعة"},
    "immediate": {"en": "Immediately", "fr": "Immédiatement", "ar": "فورا"},
}

TIER1_TEXT: Dict[str, Dict[str, str]] = {
    "NORMAL": {"en": "Normal", "fr": "Normal", "ar": "طبيعي"},
    "FALSIFICATION_ATTACK": {"en": "Fraud / tampering", "fr": "Fraude / manipulation", "ar": "احتيال / تلاعب"},
    "GENUINE_GRID_EVENT": {"en": "Grid event", "fr": "Événement réseau", "ar": "حدث في الشبكة"},
    "EQUIPMENT_FAULT": {"en": "Equipment fault", "fr": "Défaut d'équipement", "ar": "عطل في المعدات"},
    "DATA_QUALITY_ISSUE": {"en": "Metering / data issue", "fr": "Problème de comptage / données", "ar": "مشكلة قياس / بيانات"},
}

#: Lower bound of each band on the calibrated probability (v4: T = 0.735).
CONFIDENCE_BANDS: Tuple[Tuple[float, Dict[str, str]], ...] = (
    (0.95, {"en": "Very likely", "fr": "Très probable", "ar": "مرجح جدا"}),
    (0.80, {"en": "Likely", "fr": "Probable", "ar": "مرجح"}),
    (0.60, {"en": "Possible, verify on site", "fr": "Possible, à vérifier sur place", "ar": "محتمل، يجب التحقق"}),
    (0.00, {"en": "Uncertain, verify before acting", "fr": "Incertain, vérifier avant d'agir", "ar": "غير مؤكد، تحقق قبل التصرف"}),
)


def t(key: str, lang: str = "en") -> str:
    d = UI_TEXT.get(key, {})
    return d.get(lang) or d.get("en") or key


def level_text(level: str, lang: str = "en") -> str:
    return LEVEL_TEXT.get(level, LEVEL_TEXT["none"]).get(lang, level)


def urgency_text(level: str, lang: str = "en") -> str:
    return URGENCY_TEXT.get(level, URGENCY_TEXT["routine"]).get(lang, level)


def tier1_text(tier1: str, lang: str = "en") -> str:
    return TIER1_TEXT.get(tier1, {}).get(lang, tier1)


def confidence_words(p: Optional[float], lang: str = "en") -> str:
    if p is None:
        return "—"
    for lo, words in CONFIDENCE_BANDS:
        if p >= lo:
            return words.get(lang, words["en"])
    return CONFIDENCE_BANDS[-1][1].get(lang, "")
