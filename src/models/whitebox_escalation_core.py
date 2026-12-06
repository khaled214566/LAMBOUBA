"""
EnergyMind Tunisia — White-Box Escalation Core
==============================================
Shared contracts, dual-provenance threshold records, causal per-meter episode
routing, 15-minute causal window feature extraction, native XGBoost TreeSHAP
attributions, and unified EscalatedDetector wrapper around B_ewma.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Protocol, Sequence, Tuple

import numpy as np
import pandas as pd
import xgboost as xgb

from src.data.config import TIER1_TARGET_MAP
from src.models.xgboost_hybrid import HybridXGBoostDetector

TAMPER_FLAG_COLS: Tuple[str, ...] = (
    "magnetic_field_detected",
    "top_cover_opened",
    "terminal_cover_opened",
    "io_swap",
    "phase_neutral_swap",
    "mains_power_cut",
    "neutral_disturbance",
)

DEFAULT_TARGETED_CLASSES: Tuple[str, ...] = (
    "meter_drift",
    "constant_bias",
    "energy_power_mismatch",
    "tamper_top_cover",
    "tamper_terminal_cover",
)

# Interpretable 15-minute causal summary features shared by white-box options
WINDOW_FEATURE_NAMES: Tuple[str, ...] = (
    "b_tier1_conf",
    "b_label25_conf",
    "b_is_normal",
    "b_is_drift_bias",
    "b_is_cover_tamper",
    "ewma_any_alert",
    "ewma_pwr_score",
    "ewma_pwr_pos",
    "ewma_pwr_neg",
    "ewma_pwr_slope_15m",
    "ewma_neut_score",
    "ewma_volt_score",
    "res_pwr_mean_15m",
    "res_pwr_abs_mean_15m",
    "res_pwr_slope_15m",
    "res_pwr_std_15m",
    "res_volt_mean_15m",
    "neut_imb_mean_15m",
    "voltage_V_now",
    "voltage_V_min_15m",
    "voltage_V_max_15m",
    "frequency_Hz_now",
    "active_import_delta_15m",
    "flag_top_cover_any_15m",
    "flag_term_cover_any_15m",
    "flag_magnetic_any_15m",
    "flag_io_swap_any_15m",
    "flag_pn_swap_any_15m",
    "flag_neut_dist_any_15m",
    "flag_power_cut_now",
    "diag_not_ok_now",
    "diag_not_ok_frac_15m",
)


@dataclass
class ThresholdProvenance:
    """Explicit record explaining why a threshold has its exact numeric value."""

    name: str
    source_type: str  # "ms212_spec" | "val_calibrated" | "hybrid_spec_and_val"
    formula: str
    value: float
    observed_far_on_val: Optional[float]
    justification: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class EscalationConfig:
    """Configuration and MS212 physical bounds for white-box escalation."""

    tau_tier1: float = 0.85
    tau_25: float = 0.80
    cooldown_minutes: int = 5
    window_minutes: int = 15
    max_normal_far_budget: float = 0.005
    targeted_classes: Tuple[str, ...] = DEFAULT_TARGETED_CLASSES

    # MS212 Datasheet Physical Limits (ms212_parameters.md)
    ms212_voltage_min_v: float = 207.0   # 230 V - 10%
    ms212_voltage_max_v: float = 253.0   # 230 V + 10%
    ms212_freq_min_hz: float = 47.5      # 50 Hz - 5%
    ms212_freq_max_hz: float = 52.5      # 50 Hz + 5%
    ms212_max_current_a: float = 60.0    # 5(60) A metrological max


@dataclass
class WhiteBoxDecision:
    """Transparent classification output from any white-box escalator."""

    label_25: str
    label_tier1: str
    confidence: float
    decision_mode: str  # "override" | "confirm" | "abstain_keep_baseline"
    architecture_name: str
    classification_trace: List[str]
    thresholds_used: List[ThresholdProvenance]
    counterfactual: str
    top_shap_features: List[Dict[str, Any]] = field(default_factory=list)
    domain_shap_breakdown: List[Dict[str, Any]] = field(default_factory=list)
    contrastive_target: Optional[str] = None
    contrastive_drivers: List[Dict[str, Any]] = field(default_factory=list)
    tree_path_attributions: List[Dict[str, Any]] = field(default_factory=list)
    additivity_error: float = 0.0
    evidence_for: List[Dict[str, Any]] = field(default_factory=list)
    evidence_against: List[Dict[str, Any]] = field(default_factory=list)
    #: Machine-readable version of ``classification_trace`` so reports can
    #: phrase each step in plain language without parsing strings. Each item:
    #: {"feature", "value", "op" ("<=", ">", "==", "near", "points"),
    #:  "threshold", "role" ("rule" | "split" | "driver" | "match")}
    conditions: List[Dict[str, Any]] = field(default_factory=list)
    #: The boundaries that would flip the decision, same shape as ``conditions``.
    counterfactual_conditions: List[Dict[str, Any]] = field(default_factory=list)
    #: Short identifier of the rule or leaf that decided (e.g. "rule_2b").
    rule_id: Optional[str] = None


@dataclass
class EpisodeSummary:
    """Tier-1 always-on compact summary (0 LLM tokens)."""

    episode_id: str
    meter_id: str
    timestamp: str
    final_label_25: str
    final_label_tier1: str
    baseline_label_25: str
    was_overridden: bool
    architecture_name: str
    confidence: float
    triggers: List[str]
    one_line_summary: str
    top_driver: str
    report_ready: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class BaseWhiteBoxEscalator(Protocol):
    """Protocol implemented by all 4 testable white-box escalation architectures."""

    name: str

    def fit(
        self,
        X_train: pd.DataFrame,
        y_train_25: np.ndarray,
        X_val: pd.DataFrame,
        y_val_25: np.ndarray,
        base_preds_val: pd.DataFrame,
        ewma_h: float,
        ewma_lam: float,
    ) -> "BaseWhiteBoxEscalator":
        ...

    def predict_episode(
        self,
        feat_row: pd.Series,
        base_label_25: str,
        base_label_tier1: str,
        base_t1_conf: float,
        base_25_conf: float,
        triggers: List[str],
        top_shap: List[Dict[str, Any]],
    ) -> WhiteBoxDecision:
        ...

    def get_thresholds(self) -> List[ThresholdProvenance]:
        ...


def compute_anchor_treeshap(
    detector: HybridXGBoostDetector,
    df_ewma_row: pd.DataFrame,
    pred_label_25: str,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """
    Computes exact native XGBoost TreeSHAP attributions (pred_contribs=True)
    for a single anchor row without external shap dependency.
    """
    if detector.model is None or len(df_ewma_row) == 0:
        return []

    X_anchor = detector._prepare_features(df_ewma_row.iloc[[0]], fit_schema=False)
    booster = detector.model.get_booster()
    dmat = xgb.DMatrix(X_anchor, enable_categorical=True)
    contribs = booster.predict(dmat, pred_contribs=True)

    classes = list(detector.label_encoder.classes_)
    cls_idx = classes.index(pred_label_25) if pred_label_25 in classes else 0

    # contribs shape: (1, n_classes, n_features + 1) or (1, n_features + 1)
    if contribs.ndim == 3:
        vec = contribs[0, cls_idx, :-1]
    else:
        vec = contribs[0, :-1]

    feat_names = list(X_anchor.columns)
    order = np.argsort(np.abs(vec))[::-1][:top_k]
    out: List[Dict[str, Any]] = []
    for idx in order:
        fname = feat_names[int(idx)]
        raw_val = X_anchor.iloc[0, int(idx)]
        val_repr: Any = str(raw_val) if isinstance(raw_val, (str, pd.Categorical)) else (
            None if pd.isna(raw_val) else round(float(raw_val), 4)
        )
        out.append(
            {
                "feature": fname,
                "value": val_repr,
                "shap_contribution": round(float(vec[int(idx)]), 4),
            }
        )
    return out


def extract_causal_window_features(
    df_sorted: pd.DataFrame,
    base_preds_sorted: pd.DataFrame,
    anchor_pos: int,
    meter_start_pos: int,
    window_minutes: int = 15,
) -> pd.Series:
    """
    Extracts strictly causal [t - window_minutes + 1 .. t] summary features
    for the episode anchor at `anchor_pos` within the same meter slice.
    """
    win_start = max(meter_start_pos, anchor_pos - window_minutes + 1)
    win = df_sorted.iloc[win_start : anchor_pos + 1]
    now = df_sorted.iloc[anchor_pos]
    bp = base_preds_sorted.iloc[anchor_pos]

    def _safe_num(series: pd.Series, default: float = 0.0) -> np.ndarray:
        arr = pd.to_numeric(series, errors="coerce").to_numpy(dtype=np.float64)
        arr = arr[~np.isnan(arr)]
        return arr if len(arr) > 0 else np.array([default], dtype=np.float64)

    def _slope(arr: np.ndarray) -> float:
        if len(arr) < 2:
            return 0.0
        x = np.arange(len(arr), dtype=np.float64)
        x_c = x - x.mean()
        denom = float(np.sum(x_c * x_c))
        if denom < 1e-9:
            return 0.0
        return float(np.sum(x_c * (arr - arr.mean())) / denom)

    ewma_pwr_sc = _safe_num(win.get("residual_power_kW_monitoring_score", pd.Series([0.0])))
    ewma_pwr_pos = _safe_num(win.get("residual_power_kW_ewma_pos", pd.Series([0.0])))
    ewma_pwr_neg = _safe_num(win.get("residual_power_kW_ewma_neg", pd.Series([0.0])))
    ewma_neut_sc = _safe_num(win.get("neutral_imbalance_ratio_monitoring_score", pd.Series([0.0])))
    ewma_volt_sc = _safe_num(win.get("residual_voltage_V_monitoring_score", pd.Series([0.0])))

    res_pwr = _safe_num(win.get("residual_power_kW", pd.Series([0.0])))
    res_volt = _safe_num(win.get("residual_voltage_V", pd.Series([0.0])))
    neut_imb = _safe_num(win.get("neutral_imbalance_ratio", pd.Series([0.0])))
    volt_arr = _safe_num(win.get("voltage_V", pd.Series([230.0])), default=230.0)

    imp_arr = _safe_num(win.get("active_import_kWh", pd.Series([0.0])))
    imp_delta = float(imp_arr[-1] - imp_arr[0]) if len(imp_arr) >= 2 else 0.0

    def _flag_any(col: str) -> float:
        if col not in win.columns:
            return 0.0
        return float(np.any(pd.to_numeric(win[col], errors="coerce").fillna(0).to_numpy() > 0))

    diag_series = win["auto_diagnostic"].astype(str) if "auto_diagnostic" in win.columns else pd.Series(["OK"])
    diag_not_ok_frac = float(np.mean(diag_series != "OK"))
    diag_not_ok_now = float(str(now.get("auto_diagnostic", "OK")) != "OK")

    b_label25 = str(bp["pred_label_25"])
    b_t1 = str(bp["pred_label_tier1"])

    return pd.Series(
        {
            "b_tier1_conf": float(bp["tier1_confidence"]),
            "b_label25_conf": float(bp["label_25_confidence"]),
            "b_is_normal": float(b_t1 == "NORMAL"),
            "b_is_drift_bias": float(b_label25 in {"meter_drift", "constant_bias", "energy_power_mismatch"}),
            "b_is_cover_tamper": float(b_label25 in {"tamper_top_cover", "tamper_terminal_cover"}),
            "ewma_any_alert": float(bp["ewma_any_alert"]),
            "ewma_pwr_score": float(ewma_pwr_sc[-1]),
            "ewma_pwr_pos": float(ewma_pwr_pos[-1]),
            "ewma_pwr_neg": float(ewma_pwr_neg[-1]),
            "ewma_pwr_slope_15m": _slope(ewma_pwr_sc),
            "ewma_neut_score": float(ewma_neut_sc[-1]),
            "ewma_volt_score": float(ewma_volt_sc[-1]),
            "res_pwr_mean_15m": float(np.mean(res_pwr)),
            "res_pwr_abs_mean_15m": float(np.mean(np.abs(res_pwr))),
            "res_pwr_slope_15m": _slope(res_pwr),
            "res_pwr_std_15m": float(np.std(res_pwr)),
            "res_volt_mean_15m": float(np.mean(res_volt)),
            "neut_imb_mean_15m": float(np.mean(neut_imb)),
            "voltage_V_now": float(volt_arr[-1]),
            "voltage_V_min_15m": float(np.min(volt_arr)),
            "voltage_V_max_15m": float(np.max(volt_arr)),
            "frequency_Hz_now": float(pd.to_numeric(now.get("frequency_Hz", 50.0), errors="coerce") or 50.0),
            "active_import_delta_15m": imp_delta,
            "flag_top_cover_any_15m": _flag_any("top_cover_opened"),
            "flag_term_cover_any_15m": _flag_any("terminal_cover_opened"),
            "flag_magnetic_any_15m": _flag_any("magnetic_field_detected"),
            "flag_io_swap_any_15m": _flag_any("io_swap"),
            "flag_pn_swap_any_15m": _flag_any("phase_neutral_swap"),
            "flag_neut_dist_any_15m": _flag_any("neutral_disturbance"),
            "flag_power_cut_now": float((pd.to_numeric(now.get("mains_power_cut", 0), errors="coerce") or 0) > 0),
            "diag_not_ok_now": diag_not_ok_now,
            "diag_not_ok_frac_15m": diag_not_ok_frac,
        },
        dtype=np.float64,
    )


def evaluate_row_triggers(
    df: pd.DataFrame,
    base_preds: pd.DataFrame,
    config: EscalationConfig,
) -> List[List[str]]:
    """Evaluates multi-signal escalation triggers row-by-row."""
    t1_conf = base_preds["tier1_confidence"].to_numpy()
    l25_conf = base_preds["label_25_confidence"].to_numpy()
    pred_t1 = base_preds["pred_label_tier1"].astype(str).to_numpy()
    pred_25 = base_preds["pred_label_25"].astype(str).to_numpy()
    ewma_alert = base_preds["ewma_any_alert"].to_numpy()

    tamper_any = np.zeros(len(df), dtype=bool)
    for col in TAMPER_FLAG_COLS:
        if col in df.columns:
            tamper_any |= pd.to_numeric(df[col], errors="coerce").fillna(0).to_numpy() > 0

    diag_not_ok = (
        (df["auto_diagnostic"].astype(str).to_numpy() != "OK")
        if "auto_diagnostic" in df.columns
        else np.zeros(len(df), dtype=bool)
    )

    low_conf = (t1_conf < config.tau_tier1) | (l25_conf < config.tau_25)
    ewma_disagree = ((ewma_alert == 1) & (pred_t1 == "NORMAL")) | (
        (ewma_alert == 0) & np.isin(pred_25, ["meter_drift", "constant_bias"])
    )
    diag_disagree = (tamper_any | diag_not_ok) & (pred_t1 == "NORMAL")
    targeted = np.isin(pred_25, list(config.targeted_classes))

    triggers_list: List[List[str]] = []
    for i in range(len(df)):
        tr: List[str] = []
        if low_conf[i]:
            tr.append("low_confidence")
        if ewma_disagree[i]:
            tr.append("ewma_disagreement")
        if diag_disagree[i]:
            tr.append("diagnostic_disagreement")
        if targeted[i]:
            tr.append("targeted_class")
        triggers_list.append(tr)
    return triggers_list


class WhiteBoxEscalatedDetector:
    """
    Wraps B_ewma with causal per-meter episode grouping and a pluggable
    white-box escalation architecture.
    """

    def __init__(
        self,
        base_detector: HybridXGBoostDetector,
        escalator: BaseWhiteBoxEscalator,
        config: Optional[EscalationConfig] = None,
    ):
        self.base_detector = base_detector
        self.escalator = escalator
        self.config = config or EscalationConfig()
        self.trigger_thresholds_: List[ThresholdProvenance] = []

    def calibrate_triggers(self, df_val: pd.DataFrame, base_preds_val: pd.DataFrame) -> None:
        """Calibrates tau_tier1 and tau_25 on val to target ~1-3% uncertainty escalation."""
        is_normal = (df_val["label_tier1"].astype(str) == "NORMAL").to_numpy()
        t1_conf_norm = base_preds_val.loc[is_normal, "tier1_confidence"].to_numpy()
        l25_conf_norm = base_preds_val.loc[is_normal, "label_25_confidence"].to_numpy()

        # 1st percentile of NORMAL confidence -> escalates <=1% of confident normal rows
        tau_t1 = float(np.clip(np.quantile(t1_conf_norm, 0.015), 0.60, 0.92)) if len(t1_conf_norm) else 0.85
        tau_25 = float(np.clip(np.quantile(l25_conf_norm, 0.020), 0.55, 0.90)) if len(l25_conf_norm) else 0.80
        self.config.tau_tier1 = round(tau_t1, 4)
        self.config.tau_25 = round(tau_25, 4)

        self.trigger_thresholds_ = [
            ThresholdProvenance(
                name="tau_tier1",
                source_type="val_calibrated",
                formula="quantile(tier1_confidence | val NORMAL, q=0.015) clipped to [0.60, 0.92]",
                value=self.config.tau_tier1,
                observed_far_on_val=round(float(np.mean(t1_conf_norm < self.config.tau_tier1)), 4) if len(t1_conf_norm) else 0.0,
                justification="Escalates the lowest-confidence 1.5% of normal-predicted rows for white-box verification.",
            ),
            ThresholdProvenance(
                name="tau_25",
                source_type="val_calibrated",
                formula="quantile(label_25_confidence | val NORMAL, q=0.020) clipped to [0.55, 0.90]",
                value=self.config.tau_25,
                observed_far_on_val=round(float(np.mean(l25_conf_norm < self.config.tau_25)), 4) if len(l25_conf_norm) else 0.0,
                justification="Escalates ambiguous 25-class predictions even when Tier-1 appears confident.",
            ),
        ]

    def build_episode_feature_table(
        self,
        df: pd.DataFrame,
        max_episodes: Optional[int] = None,
    ) -> Tuple[pd.DataFrame, np.ndarray, pd.DataFrame]:
        """
        Extracts 15-min causal features and true labels for all triggered episode anchors.
        Used for training/calibrating white-box options on train/val.
        """
        df_ewma = self.base_detector.ewma.transform(df)
        base_preds = self.base_detector.predict(df)
        sort_cols = ["meter_id", "event_timestamp"] if "event_timestamp" in df.columns else ["meter_id"]
        order_idx = df.assign(_pos=np.arange(len(df))).sort_values(sort_cols, kind="mergesort")["_pos"].to_numpy()

        df_s = df_ewma.iloc[order_idx].reset_index(drop=True)
        bp_s = base_preds.iloc[order_idx].reset_index(drop=True)
        triggers_s = evaluate_row_triggers(df_s, bp_s, self.config)

        feat_rows: List[pd.Series] = []
        y_rows: List[str] = []
        bp_rows: List[pd.Series] = []
        meta_rows: List[Dict[str, str]] = []

        meter_ids = df_s["meter_id"].astype(str).to_numpy()
        timestamps = pd.to_datetime(df_s["event_timestamp"], utc=True) if "event_timestamp" in df_s.columns else None

        meter_start = 0
        last_anchor_ts = None
        last_state: Optional[Tuple[str, str, int, str]] = None

        for i in range(len(df_s)):
            if i == 0 or meter_ids[i] != meter_ids[i - 1]:
                meter_start = i
                last_anchor_ts = None
                last_state = None

            if not triggers_s[i]:
                continue

            cur_ts = timestamps.iloc[i] if timestamps is not None else i
            cur_state = (
                str(df_s.iloc[i].get("auto_diagnostic", "OK")),
                str(df_s.iloc[i].get("breaker_state", "CLOSED")),
                int(bp_s.iloc[i]["ewma_any_alert"]),
                str(bp_s.iloc[i]["pred_label_25"]),
            )

            in_cooldown = False
            if last_anchor_ts is not None and last_state == cur_state:
                diff_min = ((cur_ts - last_anchor_ts).total_seconds() / 60.0) if timestamps is not None else (cur_ts - last_anchor_ts)
                if diff_min < self.config.cooldown_minutes:
                    in_cooldown = True

            if in_cooldown:
                continue

            last_anchor_ts = cur_ts
            last_state = cur_state

            feat_rows.append(
                extract_causal_window_features(df_s, bp_s, i, meter_start, self.config.window_minutes)
            )
            y_rows.append(str(df_s.iloc[i]["label_25"]))
            bp_rows.append(bp_s.iloc[i])
            meta_rows.append({"meter_id": meter_ids[i], "timestamp": str(cur_ts)})

            if max_episodes is not None and len(feat_rows) >= max_episodes:
                break

        X_ep = pd.DataFrame(feat_rows) if feat_rows else pd.DataFrame(columns=list(WINDOW_FEATURE_NAMES))
        bp_ep = pd.DataFrame(bp_rows).reset_index(drop=True) if bp_rows else pd.DataFrame()
        #: Meter and anchor time of each row of the last table built, for citing cases.
        self.last_episode_meta_ = pd.DataFrame(meta_rows, columns=["meter_id", "timestamp"])
        return X_ep, np.array(y_rows, dtype=object), bp_ep

    def predict_with_escalation(
        self,
        df: pd.DataFrame,
        compute_shap: bool = True,
    ) -> Tuple[pd.DataFrame, List[EpisodeSummary], Dict[str, Any]]:
        """
        Runs B_ewma fast-path, routes triggered episodes through the white-box
        escalator, and returns (enriched_preds_df, episode_summaries, episode_details).
        """
        df_ewma = self.base_detector.ewma.transform(df)
        base_preds = self.base_detector.predict(df)

        n_rows = len(df)
        sort_cols = ["meter_id", "event_timestamp"] if "event_timestamp" in df.columns else ["meter_id"]
        order_idx = df.assign(_pos=np.arange(n_rows)).sort_values(sort_cols, kind="mergesort")["_pos"].to_numpy()

        df_s = df_ewma.iloc[order_idx].reset_index(drop=True)
        bp_s = base_preds.iloc[order_idx].reset_index(drop=True)
        triggers_s = evaluate_row_triggers(df_s, bp_s, self.config)

        final_25_s = bp_s["pred_label_25"].astype(str).to_numpy().copy()
        final_t1_s = bp_s["pred_label_tier1"].astype(str).to_numpy().copy()
        escalated_s = np.zeros(n_rows, dtype=bool)
        overridden_s = np.zeros(n_rows, dtype=bool)
        ep_id_s = np.array([""] * n_rows, dtype=object)

        summaries: List[EpisodeSummary] = []
        episode_details: Dict[str, Any] = {}

        meter_ids = df_s["meter_id"].astype(str).to_numpy()
        timestamps = pd.to_datetime(df_s["event_timestamp"], utc=True) if "event_timestamp" in df_s.columns else None

        meter_start = 0
        last_anchor_ts = None
        last_state: Optional[Tuple[str, str, int, str]] = None
        cached_decision: Optional[WhiteBoxDecision] = None
        cached_ep_id: str = ""
        ep_counter = 0
        anchor_indices: List[int] = []
        anchor_ep_ids: List[str] = []
        anchor_targets: List[str] = []
        anchor_runners: List[Optional[str]] = []

        for i in range(n_rows):
            if i == 0 or meter_ids[i] != meter_ids[i - 1]:
                meter_start = i
                last_anchor_ts = None
                last_state = None
                cached_decision = None
                cached_ep_id = ""

            if not triggers_s[i]:
                continue

            cur_ts = timestamps.iloc[i] if timestamps is not None else i
            cur_state = (
                str(df_s.iloc[i].get("auto_diagnostic", "OK")),
                str(df_s.iloc[i].get("breaker_state", "CLOSED")),
                int(bp_s.iloc[i]["ewma_any_alert"]),
                str(bp_s.iloc[i]["pred_label_25"]),
            )

            in_cooldown = False
            if last_anchor_ts is not None and last_state == cur_state and cached_decision is not None:
                diff_min = ((cur_ts - last_anchor_ts).total_seconds() / 60.0) if timestamps is not None else (cur_ts - last_anchor_ts)
                if diff_min < self.config.cooldown_minutes:
                    in_cooldown = True

            if not in_cooldown:
                ep_counter += 1
                cached_ep_id = f"EP-{meter_ids[i]}-{ep_counter:05d}"
                feat_row = extract_causal_window_features(df_s, bp_s, i, meter_start, self.config.window_minutes)
                b25 = str(bp_s.iloc[i]["pred_label_25"])
                bt1 = str(bp_s.iloc[i]["pred_label_tier1"])

                decision = self.escalator.predict_episode(
                    feat_row=feat_row,
                    base_label_25=b25,
                    base_label_tier1=bt1,
                    base_t1_conf=float(bp_s.iloc[i]["tier1_confidence"]),
                    base_25_conf=float(bp_s.iloc[i]["label_25_confidence"]),
                    triggers=triggers_s[i],
                    top_shap=[],
                )

                # Attach exact telescopic path attribution if escalator is a decision tree
                if hasattr(self.escalator, "tree") and hasattr(self.escalator, "feature_names_"):
                    from src.models.explainability import DecisionTreePathExplainer

                    path_attr, _ = DecisionTreePathExplainer.explain_tree_decision(
                        self.escalator.tree,
                        self.escalator.feature_names_,
                        feat_row,
                        decision.label_25,
                    )
                    decision.tree_path_attributions = path_attr

                cached_decision = decision
                last_anchor_ts = cur_ts
                last_state = cur_state

                ts_str = str(df_s.iloc[i].get("event_timestamp", i))
                was_ov = decision.label_25 != b25
                top_drv = decision.classification_trace[0] if decision.classification_trace else "ewma_score"
                one_line = (
                    f"{meter_ids[i]} @ {ts_str}: {decision.label_25} ({decision.label_tier1}) "
                    f"[{decision.decision_mode}, conf={decision.confidence:.2f}] — {top_drv}"
                )
                summaries.append(
                    EpisodeSummary(
                        episode_id=cached_ep_id,
                        meter_id=meter_ids[i],
                        timestamp=ts_str,
                        final_label_25=decision.label_25,
                        final_label_tier1=decision.label_tier1,
                        baseline_label_25=b25,
                        was_overridden=was_ov,
                        architecture_name=decision.architecture_name,
                        confidence=round(float(decision.confidence), 4),
                        triggers=list(triggers_s[i]),
                        one_line_summary=one_line,
                        top_driver=str(top_drv),
                    )
                )

                win_start = max(meter_start, i - self.config.window_minutes + 1)
                episode_details[cached_ep_id] = {
                    "summary": summaries[-1],
                    "decision": decision,
                    "feat_row": feat_row,
                    "ewma_h": float(getattr(self.base_detector.ewma, "h", float("nan"))),
                    "window_df": df_s.iloc[win_start : i + 1].copy(),
                    "triggers": list(triggers_s[i]),
                    "baseline": {
                        "pred_label_25": b25,
                        "pred_label_tier1": bt1,
                        "tier1_confidence": float(bp_s.iloc[i]["tier1_confidence"]),
                        "label_25_confidence": float(bp_s.iloc[i]["label_25_confidence"]),
                    },
                }

                if compute_shap:
                    anchor_indices.append(i)
                    anchor_ep_ids.append(cached_ep_id)
                    anchor_targets.append(decision.label_25)
                    runner_up = b25 if was_ov else ("normal" if decision.label_25 != "normal" else None)
                    anchor_runners.append(runner_up)

            escalated_s[i] = True
            ep_id_s[i] = cached_ep_id
            if cached_decision is not None:
                final_25_s[i] = cached_decision.label_25
                final_t1_s[i] = cached_decision.label_tier1
                overridden_s[i] = cached_decision.label_25 != str(bp_s.iloc[i]["pred_label_25"])

        # Batch-vectorized exact TreeSHAP across all episode anchors in one DMatrix pass
        if compute_shap and anchor_indices:
            from src.models.explainability import ExactTreeSHAPExplainer

            anchor_exps = ExactTreeSHAPExplainer.explain_anchors(
                self.base_detector,
                df_s.iloc[anchor_indices],
                anchor_targets,
                runner_up_labels_25=anchor_runners,
            )
            for ep_id, exp in zip(anchor_ep_ids, anchor_exps):
                dec = episode_details[ep_id]["decision"]
                dec.top_shap_features = exp.top_shap_features
                dec.domain_shap_breakdown = exp.domain_shap_breakdown
                dec.contrastive_target = exp.contrastive_target
                dec.contrastive_drivers = exp.contrastive_drivers
                dec.additivity_error = exp.additivity_error
                dec.evidence_for = exp.evidence_for
                dec.evidence_against = exp.evidence_against
                if exp.top_shap_features:
                    episode_details[ep_id]["summary"].top_driver = exp.top_shap_features[0]["feature"]

        # Restore original DataFrame row order
        out = base_preds.copy()
        orig_25 = np.empty(n_rows, dtype=object)
        orig_t1 = np.empty(n_rows, dtype=object)
        orig_esc = np.zeros(n_rows, dtype=bool)
        orig_ov = np.zeros(n_rows, dtype=bool)
        orig_ep = np.array([""] * n_rows, dtype=object)

        orig_25[order_idx] = final_25_s
        orig_t1[order_idx] = final_t1_s
        orig_esc[order_idx] = escalated_s
        orig_ov[order_idx] = overridden_s
        orig_ep[order_idx] = ep_id_s

        out["orig_pred_label_25"] = base_preds["pred_label_25"]
        out["orig_pred_label_tier1"] = base_preds["pred_label_tier1"]
        out["pred_label_25"] = orig_25
        out["pred_label_tier1"] = orig_t1
        out["escalated"] = orig_esc
        out["overridden"] = orig_ov
        out["episode_id"] = orig_ep

        return out, summaries, episode_details
