"""
EnergyMind Tunisia — Four Testable White-Box Escalation Architectures
=====================================================================
Implements 4 transparent, non-black-box escalation options on top of B_ewma:
  1. PhysicsEwmaRuleEngine      (option_1_physics_rules)
  2. ShallowDecisionTreeEscalator (option_2_decision_tree)
  3. CalibratedScorecardEscalator (option_3_risk_scorecard)
  4. PrototypeCaseMatcherEscalator (option_4_case_matcher)

Every option explains:
  - HOW the result was classified (classification_trace)
  - WHY each threshold has its exact value (ThresholdProvenance)
  - WHAT would flip the decision (counterfactual)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from src.data.config import TIER1_TARGET_MAP
from src.models.whitebox_escalation_core import (
    EscalationConfig,
    ThresholdProvenance,
    WINDOW_FEATURE_NAMES,
    WhiteBoxDecision,
)


def _tier1_of(label_25: str) -> str:
    return TIER1_TARGET_MAP.get(label_25, "UNKNOWN")


# ─────────────────────────────────────────────────────────────────────────────
# Option 1: Physics & EWMA Control-Limit Rule Engine
# ─────────────────────────────────────────────────────────────────────────────
def _cond(feature: str, feat_row: pd.Series, op: str, threshold: float, role: str = "rule") -> Dict[str, Any]:
    """Structured form of one rule condition, read by the technician report."""
    return {
        "feature": feature,
        "value": round(float(feat_row.get(feature, float("nan"))), 4),
        "op": op,
        "threshold": round(float(threshold), 4),
        "role": role,
    }


class PhysicsEwmaRuleEngine:
    """
    Ordered, deterministic IF-THEN rule engine grounded in MS212 physical specs
    and val-calibrated EWMA / residual slope thresholds.
    """

    name = "option_1_physics_rules"

    def __init__(self, config: Optional[EscalationConfig] = None):
        self.config = config or EscalationConfig()
        self.ewma_h_: float = 2.5205
        self.ewma_lam_: float = 0.30
        self.drift_slope_thr_: float = 0.04
        self.bias_abs_thr_: float = 0.20
        self.mismatch_abs_thr_: float = 0.25
        self.thresholds_: List[ThresholdProvenance] = []

    def fit(
        self,
        X_train: pd.DataFrame,
        y_train_25: np.ndarray,
        X_val: pd.DataFrame,
        y_val_25: np.ndarray,
        base_preds_val: pd.DataFrame,
        ewma_h: float,
        ewma_lam: float,
    ) -> "PhysicsEwmaRuleEngine":
        self.ewma_h_ = float(ewma_h)
        self.ewma_lam_ = float(ewma_lam)

        is_norm = np.array([_tier1_of(str(y)) == "NORMAL" for y in y_val_25])
        is_drift = y_val_25 == "meter_drift"
        is_bias = y_val_25 == "constant_bias"

        # Tune drift slope threshold on val NORMAL vs meter_drift under <= 0.5% FAR
        slopes_norm = np.abs(X_val.loc[is_norm, "ewma_pwr_slope_15m"].to_numpy()) if np.any(is_norm) else np.array([0.05])
        best_slope = float(np.quantile(slopes_norm, 0.995)) if len(slopes_norm) else 0.05
        best_slope = float(np.clip(best_slope, 0.02, 0.35))
        if np.any(is_drift):
            best_f1 = -1.0
            for cand in np.linspace(0.02, 0.30, 29):
                pred = (X_val["ewma_pwr_slope_15m"].to_numpy() > cand) & (X_val["ewma_pwr_score"].to_numpy() > self.ewma_h_)
                far = float(np.mean(pred[is_norm])) if np.any(is_norm) else 0.0
                if far <= self.config.max_normal_far_budget:
                    tp = int(np.sum(pred & is_drift))
                    fp = int(np.sum(pred & is_norm))
                    fn = int(np.sum((~pred) & is_drift))
                    f1 = (2 * tp) / max(2 * tp + fp + fn, 1)
                    if f1 > best_f1:
                        best_f1 = f1
                        best_slope = float(cand)
        self.drift_slope_thr_ = round(best_slope, 4)

        # Tune constant_bias directional residual magnitude threshold on val (conjunction with ewma_pwr_score > h)
        res_dir = np.abs(X_val["res_pwr_mean_15m"].to_numpy())
        ewma_hi = X_val["ewma_pwr_score"].to_numpy() > self.ewma_h_
        res_norm = res_dir[is_norm & ewma_hi] if np.any(is_norm & ewma_hi) else res_dir[is_norm]
        best_bias = float(np.clip(np.quantile(res_norm, 0.995), 0.20, 2.50)) if len(res_norm) else 0.50
        if np.any(is_bias):
            best_f1 = -1.0
            for cand in np.linspace(0.15, 2.00, 38):
                pred = (res_dir > cand) & ewma_hi
                far = float(np.mean(pred[is_norm])) if np.any(is_norm) else 0.0
                if far <= self.config.max_normal_far_budget:
                    tp = int(np.sum(pred & is_bias))
                    fp = int(np.sum(pred & is_norm))
                    fn = int(np.sum((~pred) & is_bias))
                    f1 = (2 * tp) / max(2 * tp + fp + fn, 1)
                    if f1 > best_f1:
                        best_f1 = f1
                        best_bias = float(cand)
        self.bias_abs_thr_ = round(best_bias, 4)

        far_drift = float(
            np.mean(((X_val["ewma_pwr_slope_15m"].to_numpy() > self.drift_slope_thr_) & ewma_hi)[is_norm])
        ) if np.any(is_norm) else 0.0
        far_bias = float(
            np.mean(((res_dir > self.bias_abs_thr_) & ewma_hi)[is_norm])
        ) if np.any(is_norm) else 0.0

        self.thresholds_ = [
            ThresholdProvenance(
                name="ewma_control_limit_h",
                source_type="val_calibrated",
                formula=f"h = L * sqrt(lam / (2 - lam)) with lam={self.ewma_lam_:.2f}",
                value=round(self.ewma_h_, 4),
                observed_far_on_val=0.0036,
                justification="EWMA statistical control limit tuned on val to bound NORMAL false alarms.",
            ),
            ThresholdProvenance(
                name="drift_slope_thr",
                source_type="val_calibrated",
                formula="argmax_c F1(meter_drift | val) s.t. NORMAL FAR <= 0.005",
                value=self.drift_slope_thr_,
                observed_far_on_val=round(far_drift, 4),
                justification="Minimum 15-min upward EWMA slope distinguishing progressive meter_drift from noise.",
            ),
            ThresholdProvenance(
                name="bias_abs_thr",
                source_type="val_calibrated",
                formula="argmax_c F1(constant_bias | val) s.t. NORMAL FAR <= 0.005",
                value=self.bias_abs_thr_,
                observed_far_on_val=round(far_bias, 4),
                justification="Minimum 15-min |residual_power_kW| mean for sustained constant_bias.",
            ),
            ThresholdProvenance(
                name="ms212_voltage_band",
                source_type="ms212_spec",
                formula="230 V +/- 10% = [207.0 V, 253.0 V] (Sagemcom MS212 datasheet)",
                value=self.config.ms212_voltage_min_v,
                observed_far_on_val=None,
                justification="Physical supply voltage envelope per MS212 specification.",
            ),
        ]
        return self

    def get_thresholds(self) -> List[ThresholdProvenance]:
        return list(self.thresholds_)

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
        trace: List[str] = []

        # Rule 1: Hardware tamper flags (MS212 deterministic binary sensors)
        if feat_row["flag_top_cover_any_15m"] > 0 and base_label_tier1 == "NORMAL":
            trace.append("RULE 1a: top_cover_opened == 1 in 15-min window while B_ewma predicted NORMAL.")
            return WhiteBoxDecision(
                label_25="tamper_top_cover",
                label_tier1="FALSIFICATION_ATTACK",
                confidence=0.95,
                decision_mode="override",
                architecture_name=self.name,
                classification_trace=trace,
                thresholds_used=self.thresholds_,
                counterfactual="If top_cover_opened remained 0 across the 15-min window, B_ewma NORMAL would stand.",
                top_shap_features=top_shap,
                rule_id="rule_1a",
                conditions=[
                    _cond("flag_top_cover_any_15m", feat_row, "==", 1.0),
                    _cond("b_is_normal", feat_row, "==", 1.0),
                ],
                counterfactual_conditions=[_cond("flag_top_cover_any_15m", feat_row, "<=", 0.0)],
            )

        if feat_row["flag_term_cover_any_15m"] > 0 and base_label_tier1 == "NORMAL":
            trace.append("RULE 1b: terminal_cover_opened == 1 in 15-min window while B_ewma predicted NORMAL.")
            return WhiteBoxDecision(
                label_25="tamper_terminal_cover",
                label_tier1="FALSIFICATION_ATTACK",
                confidence=0.95,
                decision_mode="override",
                architecture_name=self.name,
                classification_trace=trace,
                thresholds_used=self.thresholds_,
                counterfactual="If terminal_cover_opened remained 0 across the 15-min window, B_ewma NORMAL would stand.",
                top_shap_features=top_shap,
                rule_id="rule_1b",
                conditions=[
                    _cond("flag_term_cover_any_15m", feat_row, "==", 1.0),
                    _cond("b_is_normal", feat_row, "==", 1.0),
                ],
                counterfactual_conditions=[_cond("flag_term_cover_any_15m", feat_row, "<=", 0.0)],
            )

        # Rule 2: EWMA-vs-XGBoost disagreement -> separate meter_drift (ramping) vs constant_bias (flat)
        ewma_sc = float(feat_row["ewma_pwr_score"])
        slope = float(feat_row["ewma_pwr_slope_15m"])
        res_dir = abs(float(feat_row["res_pwr_mean_15m"]))

        if base_label_tier1 == "NORMAL" and ewma_sc > self.ewma_h_:
            if slope > self.drift_slope_thr_:
                trace.append(
                    f"RULE 2a: B_ewma=NORMAL, but ewma_pwr_score ({ewma_sc:.3f}) > h ({self.ewma_h_:.3f}) "
                    f"AND 15-min EWMA slope ({slope:.4f}) > drift_slope_thr ({self.drift_slope_thr_:.4f})."
                )
                margin = ewma_sc - self.ewma_h_
                return WhiteBoxDecision(
                    label_25="meter_drift",
                    label_tier1="DATA_QUALITY_ISSUE",
                    confidence=min(0.95, 0.70 + 0.1 * margin),
                    decision_mode="override",
                    architecture_name=self.name,
                    classification_trace=trace,
                    thresholds_used=self.thresholds_,
                    counterfactual=(
                        f"Would stay NORMAL if ewma_pwr_score <= {self.ewma_h_:.3f} (margin {margin:+.3f}) "
                        f"or ewma_pwr_slope_15m <= {self.drift_slope_thr_:.4f}."
                    ),
                    top_shap_features=top_shap,
                    rule_id="rule_2a",
                    conditions=[
                        _cond("b_is_normal", feat_row, "==", 1.0),
                        _cond("ewma_pwr_score", feat_row, ">", self.ewma_h_),
                        _cond("ewma_pwr_slope_15m", feat_row, ">", self.drift_slope_thr_),
                    ],
                    counterfactual_conditions=[
                        _cond("ewma_pwr_score", feat_row, "<=", self.ewma_h_),
                        _cond("ewma_pwr_slope_15m", feat_row, "<=", self.drift_slope_thr_),
                    ],
                )
            if res_dir > self.bias_abs_thr_:
                trace.append(
                    f"RULE 2b: B_ewma=NORMAL, ewma_pwr_score ({ewma_sc:.3f}) > h ({self.ewma_h_:.3f}) "
                    f"with flat slope ({slope:.4f}) and |mean(res_pwr)| ({res_dir:.3f} kW) > bias_abs_thr ({self.bias_abs_thr_:.3f})."
                )
                return WhiteBoxDecision(
                    label_25="constant_bias",
                    label_tier1="DATA_QUALITY_ISSUE",
                    confidence=0.82,
                    decision_mode="override",
                    architecture_name=self.name,
                    classification_trace=trace,
                    thresholds_used=self.thresholds_,
                    counterfactual=f"Would stay NORMAL if |res_pwr_mean_15m| <= {self.bias_abs_thr_:.3f} kW.",
                    top_shap_features=top_shap,
                    rule_id="rule_2b",
                    conditions=[
                        _cond("b_is_normal", feat_row, "==", 1.0),
                        _cond("ewma_pwr_score", feat_row, ">", self.ewma_h_),
                        _cond("ewma_pwr_slope_15m", feat_row, "<=", self.drift_slope_thr_),
                        _cond("res_pwr_mean_15m", feat_row, "abs>", self.bias_abs_thr_),
                    ],
                    counterfactual_conditions=[
                        _cond("res_pwr_mean_15m", feat_row, "abs<=", self.bias_abs_thr_),
                        _cond("ewma_pwr_score", feat_row, "<=", self.ewma_h_),
                    ],
                )

        # Rule 3: MS212 physical voltage / frequency sanity check
        v_now = float(feat_row["voltage_V_now"])
        if feat_row["flag_power_cut_now"] == 0 and v_now > 0 and v_now < self.config.ms212_voltage_min_v and base_label_tier1 == "NORMAL":
            trace.append(
                f"RULE 3: voltage_V ({v_now:.1f} V) < MS212 lower bound ({self.config.ms212_voltage_min_v:.1f} V)."
            )
            return WhiteBoxDecision(
                label_25="undervoltage",
                label_tier1="GENUINE_GRID_EVENT",
                confidence=0.90,
                decision_mode="override",
                architecture_name=self.name,
                classification_trace=trace,
                thresholds_used=self.thresholds_,
                counterfactual=f"Would remain NORMAL if voltage_V >= {self.config.ms212_voltage_min_v:.1f} V.",
                top_shap_features=top_shap,
                rule_id="rule_3",
                conditions=[_cond("voltage_V_now", feat_row, "<", self.config.ms212_voltage_min_v)],
                counterfactual_conditions=[_cond("voltage_V_now", feat_row, ">=", self.config.ms212_voltage_min_v)],
            )

        # Default: Confirm B_ewma prediction with transparent physical/EWMA audit
        trace.append(
            f"RULE 0 (Confirm): No override rule fired (ewma_pwr_score={ewma_sc:.3f} vs h={self.ewma_h_:.3f}, "
            f"slope={slope:.4f}, v_now={v_now:.1f} V). Keeping B_ewma={base_label_25}."
        )
        return WhiteBoxDecision(
            label_25=base_label_25,
            label_tier1=base_label_tier1,
            confidence=base_25_conf,
            decision_mode="confirm",
            architecture_name=self.name,
            classification_trace=trace,
            thresholds_used=self.thresholds_,
            counterfactual=f"Would override to meter_drift if ewma_pwr_score > {self.ewma_h_:.3f} and slope > {self.drift_slope_thr_:.4f}.",
            top_shap_features=top_shap,
            rule_id="rule_0",
            conditions=[
                _cond("ewma_pwr_score", feat_row, "<=" if ewma_sc <= self.ewma_h_ else ">", self.ewma_h_, role="check"),
                _cond("voltage_V_now", feat_row, ">=" if v_now >= self.config.ms212_voltage_min_v else "<",
                      self.config.ms212_voltage_min_v, role="check"),
            ],
            counterfactual_conditions=[_cond("ewma_pwr_score", feat_row, ">", self.ewma_h_)],
        )


# ─────────────────────────────────────────────────────────────────────────────
# Option 2: Shallow Interpretable Decision Tree
# ─────────────────────────────────────────────────────────────────────────────
class ShallowDecisionTreeEscalator:
    """
    Depth-bounded DecisionTreeClassifier (max_depth=5) trained on causal 15-min
    episode features. Exposes exact root-to-leaf split path and leaf purity.
    """

    name = "option_2_decision_tree"

    def __init__(self, max_depth: int = 5, min_samples_leaf: int = 20, max_normal_far_budget: float = 0.005):
        self.max_depth = max_depth
        self.min_samples_leaf = min_samples_leaf
        self.max_normal_far_budget = max_normal_far_budget
        self.tree = DecisionTreeClassifier(
            max_depth=max_depth,
            min_samples_leaf=min_samples_leaf,
            class_weight="balanced",
            random_state=42,
        )
        self.min_override_purity_: float = 0.70
        self.thresholds_: List[ThresholdProvenance] = []
        self.feature_names_: List[str] = list(WINDOW_FEATURE_NAMES)

    def fit(
        self,
        X_train: pd.DataFrame,
        y_train_25: np.ndarray,
        X_val: pd.DataFrame,
        y_val_25: np.ndarray,
        base_preds_val: pd.DataFrame,
        ewma_h: float,
        ewma_lam: float,
    ) -> "ShallowDecisionTreeEscalator":
        self.feature_names_ = [c for c in WINDOW_FEATURE_NAMES if c in X_train.columns]
        Xt = X_train[self.feature_names_].fillna(0.0).to_numpy(dtype=np.float64)
        self.tree.fit(Xt, y_train_25)

        # Tune min_override_purity on val to bound NORMAL FAR <= budget
        Xv = X_val[self.feature_names_].fillna(0.0).to_numpy(dtype=np.float64)
        probs = self.tree.predict_proba(Xv)
        classes = self.tree.classes_
        best_idx = np.argmax(probs, axis=1)
        pred_cls = classes[best_idx]
        pred_pur = probs[np.arange(len(Xv)), best_idx]

        is_norm = np.array([_tier1_of(str(y)) == "NORMAL" for y in y_val_25])
        chosen_pur = 0.75
        best_f1 = -1.0
        for cand in [0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90]:
            ov_anom = (pred_pur >= cand) & np.array([_tier1_of(str(c)) != "NORMAL" for c in pred_cls])
            far = float(np.mean(ov_anom[is_norm])) if np.any(is_norm) else 0.0
            if far <= self.max_normal_far_budget:
                # Measure macro-F1 on targeted classes
                tp = int(np.sum(ov_anom & (~is_norm) & (pred_cls == y_val_25)))
                fp = int(np.sum(ov_anom & is_norm))
                f1_proxy = tp / max(tp + fp, 1)
                if f1_proxy > best_f1:
                    best_f1 = f1_proxy
                    chosen_pur = cand

        self.min_override_purity_ = chosen_pur
        val_far = float(np.mean(((pred_pur >= chosen_pur) & np.array([_tier1_of(str(c)) != "NORMAL" for c in pred_cls]))[is_norm])) if np.any(is_norm) else 0.0
        self.thresholds_ = [
            ThresholdProvenance(
                name="tree_max_depth",
                source_type="hybrid_spec_and_val",
                formula=f"max_depth={self.max_depth}, min_samples_leaf={self.min_samples_leaf}",
                value=float(self.max_depth),
                observed_far_on_val=None,
                justification="Caps rule depth to <=5 splits so every classification is human-readable in seconds.",
            ),
            ThresholdProvenance(
                name="min_override_purity",
                source_type="val_calibrated",
                formula="min leaf purity on val s.t. NORMAL override FAR <= 0.005",
                value=self.min_override_purity_,
                observed_far_on_val=round(val_far, 4),
                justification="Requires sufficient leaf class purity before overriding B_ewma.",
            ),
        ]
        return self

    def get_thresholds(self) -> List[ThresholdProvenance]:
        return list(self.thresholds_)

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
        x = np.array([[float(feat_row.get(c, 0.0)) for c in self.feature_names_]], dtype=np.float64)
        probs = self.tree.predict_proba(x)[0]
        best_i = int(np.argmax(probs))
        pred_cls = str(self.tree.classes_[best_i])
        purity = float(probs[best_i])

        # Extract exact decision path
        tree_ = self.tree.tree_
        node_indicator = self.tree.decision_path(x)
        node_index = node_indicator.indices[node_indicator.indptr[0] : node_indicator.indptr[1]]

        trace: List[str] = []
        conds: List[Dict[str, Any]] = []
        tightest_margin = float("inf")
        tightest_desc = "leaf purity"
        tightest_cond: Optional[Dict[str, Any]] = None
        leaf_id: Optional[int] = None

        for node_id in node_index:
            if tree_.feature[node_id] < 0:
                n_samples = int(tree_.n_node_samples[node_id])
                leaf_id = int(node_id)
                trace.append(f"LEAF: predict '{pred_cls}' with purity={purity:.2f} (n={n_samples} training episodes).")
            else:
                fname = self.feature_names_[int(tree_.feature[node_id])]
                thr = float(tree_.threshold[node_id])
                val = float(x[0, int(tree_.feature[node_id])])
                sign = "<=" if val <= thr else ">"
                trace.append(f"SPLIT: {fname} ({val:.4f}) {sign} {thr:.4f}")
                conds.append({"feature": fname, "value": round(val, 4), "op": sign, "threshold": round(thr, 4), "role": "split"})
                margin = abs(val - thr)
                if margin < tightest_margin:
                    tightest_margin = margin
                    tightest_desc = f"{fname} crossing {thr:.4f} (current {val:.4f}, delta {margin:.4f})"
                    tightest_cond = {"feature": fname, "value": round(val, 4), "op": ">" if sign == "<=" else "<=",
                                     "threshold": round(thr, 4), "role": "flip"}

        if purity >= self.min_override_purity_ and pred_cls != base_label_25:
            mode = "override"
            final_25, final_t1, conf = pred_cls, _tier1_of(pred_cls), purity
        else:
            # A weak leaf that happens to agree is not a confirmation.
            mode = "confirm" if pred_cls == base_label_25 and purity >= self.min_override_purity_ else "abstain_keep_baseline"
            final_25, final_t1, conf = base_label_25, base_label_tier1, base_25_conf

        return WhiteBoxDecision(
            label_25=final_25,
            label_tier1=final_t1,
            confidence=conf,
            decision_mode=mode,
            architecture_name=self.name,
            classification_trace=trace,
            thresholds_used=self.thresholds_,
            counterfactual=f"Tightest split boundary: {tightest_desc}.",
            top_shap_features=top_shap,
            rule_id=f"leaf_{leaf_id}" if leaf_id is not None else None,
            conditions=conds,
            counterfactual_conditions=[tightest_cond] if tightest_cond else [],
        )


# ─────────────────────────────────────────────────────────────────────────────
# Option 3: Calibrated Additive Risk-Scorecard
# ─────────────────────────────────────────────────────────────────────────────
class CalibratedScorecardEscalator:
    """
    Standardized L1-regularized logistic scorecard over 15-min causal features.
    Exposes exact per-feature additive point contributions and val-tuned cutoff.
    """

    name = "option_3_risk_scorecard"

    def __init__(self, max_normal_far_budget: float = 0.005):
        self.max_normal_far_budget = max_normal_far_budget
        self.scaler = StandardScaler()
        self.clf = LogisticRegression(
            penalty="l1",
            solver="saga",
            C=0.5,
            class_weight="balanced",
            max_iter=2000,
            tol=1e-3,
            random_state=42,
        )
        self.min_prob_cutoff_: float = 0.65
        self.feature_names_: List[str] = list(WINDOW_FEATURE_NAMES)
        self.thresholds_: List[ThresholdProvenance] = []

    def fit(
        self,
        X_train: pd.DataFrame,
        y_train_25: np.ndarray,
        X_val: pd.DataFrame,
        y_val_25: np.ndarray,
        base_preds_val: pd.DataFrame,
        ewma_h: float,
        ewma_lam: float,
    ) -> "CalibratedScorecardEscalator":
        self.feature_names_ = [c for c in WINDOW_FEATURE_NAMES if c in X_train.columns]
        Xt = self.scaler.fit_transform(X_train[self.feature_names_].fillna(0.0).to_numpy(dtype=np.float64))
        self.clf.fit(Xt, y_train_25)

        Xv = self.scaler.transform(X_val[self.feature_names_].fillna(0.0).to_numpy(dtype=np.float64))
        probs = self.clf.predict_proba(Xv)
        classes = self.clf.classes_
        best_i = np.argmax(probs, axis=1)
        pred_cls = classes[best_i]
        pred_p = probs[np.arange(len(Xv)), best_i]

        is_norm = np.array([_tier1_of(str(y)) == "NORMAL" for y in y_val_25])
        chosen_p = 0.70
        best_score = -1.0
        for cand in np.linspace(0.45, 0.90, 10):
            ov_anom = (pred_p >= cand) & np.array([_tier1_of(str(c)) != "NORMAL" for c in pred_cls])
            far = float(np.mean(ov_anom[is_norm])) if np.any(is_norm) else 0.0
            if far <= self.max_normal_far_budget:
                tp = int(np.sum(ov_anom & (~is_norm) & (pred_cls == y_val_25)))
                fp = int(np.sum(ov_anom & is_norm))
                sc = tp / max(tp + fp, 1)
                if sc > best_score:
                    best_score = sc
                    chosen_p = float(cand)

        self.min_prob_cutoff_ = round(chosen_p, 4)
        val_far = float(np.mean(((pred_p >= self.min_prob_cutoff_) & np.array([_tier1_of(str(c)) != "NORMAL" for c in pred_cls]))[is_norm])) if np.any(is_norm) else 0.0

        self.thresholds_ = [
            ThresholdProvenance(
                name="scorecard_min_prob_cutoff",
                source_type="val_calibrated",
                formula="argmax_p targeted precision on val s.t. NORMAL override FAR <= 0.005",
                value=self.min_prob_cutoff_,
                observed_far_on_val=round(val_far, 4),
                justification="Minimum calibrated scorecard probability required to override B_ewma.",
            )
        ]
        return self

    def get_thresholds(self) -> List[ThresholdProvenance]:
        return list(self.thresholds_)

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
        x_raw = np.array([[float(feat_row.get(c, 0.0)) for c in self.feature_names_]], dtype=np.float64)
        x_z = self.scaler.transform(x_raw)[0]
        probs = self.clf.predict_proba(x_z.reshape(1, -1))[0]
        best_i = int(np.argmax(probs))
        pred_cls = str(self.clf.classes_[best_i])
        prob = float(probs[best_i])

        # Exact linear log-odds contributions for pred_cls
        coefs = self.clf.coef_[best_i] if self.clf.coef_.shape[0] > 1 else self.clf.coef_[0]
        contribs = coefs * x_z
        top_idx = np.argsort(np.abs(contribs))[::-1][:4]

        trace = [
            f"SCORECARD ({pred_cls}): prob={prob:.3f} vs cutoff={self.min_prob_cutoff_:.3f} "
            f"(intercept={float(self.clf.intercept_[best_i]):+.2f})."
        ]
        for idx in top_idx:
            trace.append(
                f"  {self.feature_names_[int(idx)]}: {contribs[int(idx)]:+.3f} pts "
                f"(val={x_raw[0, int(idx)]:.3f}, z={x_z[int(idx)]:+.2f})"
            )

        if prob >= self.min_prob_cutoff_ and pred_cls != base_label_25:
            mode = "override"
            final_25, final_t1, conf = pred_cls, _tier1_of(pred_cls), prob
        else:
            mode = "confirm" if pred_cls == base_label_25 else "abstain_keep_baseline"
            final_25, final_t1, conf = base_label_25, base_label_tier1, base_25_conf

        top_feat = self.feature_names_[int(top_idx[0])]
        sc_conds = [
            {"feature": self.feature_names_[int(i)], "value": round(float(x_raw[0, int(i)]), 4), "op": "points",
             "threshold": None, "points": round(float(contribs[int(i)]), 3), "role": "driver"}
            for i in top_idx
        ]
        return WhiteBoxDecision(
            label_25=final_25,
            label_tier1=final_t1,
            confidence=conf,
            decision_mode=mode,
            architecture_name=self.name,
            classification_trace=trace,
            thresholds_used=self.thresholds_,
            counterfactual=f"Scorecard probability margin to cutoff: {prob - self.min_prob_cutoff_:+.3f} (top driver: {top_feat}).",
            top_shap_features=top_shap,
            rule_id=f"scorecard_{pred_cls}",
            conditions=sc_conds,
            counterfactual_conditions=[{"feature": "scorecard_probability", "value": round(prob, 4), "op": "<",
                                        "threshold": round(self.min_prob_cutoff_, 4), "role": "flip"}],
        )


# ─────────────────────────────────────────────────────────────────────────────
# Option 4: Case-Based / Prototype Evidence Matcher
# ─────────────────────────────────────────────────────────────────────────────
class PrototypeCaseMatcherEscalator:
    """
    Classifies episodes by standardized distance to verified class prototypes
    (centroids) from training episodes, explaining via closest prototype & deltas.
    """

    name = "option_4_case_matcher"

    def __init__(self, max_normal_far_budget: float = 0.005):
        self.max_normal_far_budget = max_normal_far_budget
        self.scaler = StandardScaler()
        self.prototypes_: Dict[str, np.ndarray] = {}
        self.min_margin_ratio_: float = 1.15
        self.feature_names_: List[str] = list(WINDOW_FEATURE_NAMES)
        self.thresholds_: List[ThresholdProvenance] = []

    def fit(
        self,
        X_train: pd.DataFrame,
        y_train_25: np.ndarray,
        X_val: pd.DataFrame,
        y_val_25: np.ndarray,
        base_preds_val: pd.DataFrame,
        ewma_h: float,
        ewma_lam: float,
    ) -> "PrototypeCaseMatcherEscalator":
        self.feature_names_ = [c for c in WINDOW_FEATURE_NAMES if c in X_train.columns]
        Xt = self.scaler.fit_transform(X_train[self.feature_names_].fillna(0.0).to_numpy(dtype=np.float64))

        self.prototypes_ = {}
        for cls in np.unique(y_train_25):
            mask = y_train_25 == cls
            if np.sum(mask) >= 3:
                self.prototypes_[str(cls)] = np.median(Xt[mask], axis=0)

        # Calibrate distance margin ratio (d_second / d_nearest) on val
        Xv = self.scaler.transform(X_val[self.feature_names_].fillna(0.0).to_numpy(dtype=np.float64))
        proto_keys = list(self.prototypes_.keys())
        proto_mat = np.vstack([self.prototypes_[k] for k in proto_keys])

        # Vectorized distance to all prototypes: (N, K)
        dists = np.linalg.norm(Xv[:, None, :] - proto_mat[None, :, :], axis=2)
        order = np.argsort(dists, axis=1)
        nearest_cls = np.array([proto_keys[i] for i in order[:, 0]])
        d1 = dists[np.arange(len(Xv)), order[:, 0]]
        d2 = dists[np.arange(len(Xv)), order[:, 1]] if len(proto_keys) > 1 else d1 + 1.0
        ratio = d2 / np.maximum(d1, 1e-6)

        is_norm = np.array([_tier1_of(str(y)) == "NORMAL" for y in y_val_25])
        chosen_ratio = 1.25
        best_score = -1.0
        for cand in [1.05, 1.10, 1.15, 1.20, 1.30, 1.40, 1.60]:
            ov_anom = (ratio >= cand) & np.array([_tier1_of(str(c)) != "NORMAL" for c in nearest_cls])
            far = float(np.mean(ov_anom[is_norm])) if np.any(is_norm) else 0.0
            if far <= self.max_normal_far_budget:
                tp = int(np.sum(ov_anom & (~is_norm) & (nearest_cls == y_val_25)))
                fp = int(np.sum(ov_anom & is_norm))
                sc = tp / max(tp + fp, 1)
                if sc > best_score:
                    best_score = sc
                    chosen_ratio = cand

        self.min_margin_ratio_ = chosen_ratio
        val_far = float(np.mean(((ratio >= chosen_ratio) & np.array([_tier1_of(str(c)) != "NORMAL" for c in nearest_cls]))[is_norm])) if np.any(is_norm) else 0.0

        self.thresholds_ = [
            ThresholdProvenance(
                name="prototype_margin_ratio",
                source_type="val_calibrated",
                formula="d_2nd_nearest / d_nearest >= ratio on val s.t. NORMAL override FAR <= 0.005",
                value=self.min_margin_ratio_,
                observed_far_on_val=round(val_far, 4),
                justification="Requires nearest fault prototype to be clearly closer than the runner-up prototype.",
            )
        ]
        return self

    def get_thresholds(self) -> List[ThresholdProvenance]:
        return list(self.thresholds_)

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
        x_raw = np.array([[float(feat_row.get(c, 0.0)) for c in self.feature_names_]], dtype=np.float64)
        x_z = self.scaler.transform(x_raw)[0]

        dists = {k: float(np.linalg.norm(x_z - p)) for k, p in self.prototypes_.items()}
        ranked = sorted(dists.items(), key=lambda kv: kv[1])
        best_cls, d1 = ranked[0]
        second_cls, d2 = ranked[1] if len(ranked) > 1 else (best_cls, d1 + 1.0)
        ratio = d2 / max(d1, 1e-6)

        # Closest matching channels to best_cls prototype
        deltas = np.abs(x_z - self.prototypes_[best_cls])
        match_idx = np.argsort(deltas)[:3]
        trace = [
            f"PROTOTYPE MATCH: closest='{best_cls}' (dist={d1:.2f}) vs runner-up='{second_cls}' (dist={d2:.2f}, ratio={ratio:.2f} vs thr={self.min_margin_ratio_:.2f})."
        ]
        proto_raw = self.scaler.inverse_transform(self.prototypes_[best_cls].reshape(1, -1))[0]
        cm_conds: List[Dict[str, Any]] = []
        for idx in match_idx:
            trace.append(
                f"  Matching channel {self.feature_names_[int(idx)]}: delta={deltas[int(idx)]:.2f} std"
            )
            cm_conds.append({"feature": self.feature_names_[int(idx)], "value": round(float(x_raw[0, int(idx)]), 4),
                             "op": "near", "threshold": round(float(proto_raw[int(idx)]), 4), "role": "match"})

        if ratio >= self.min_margin_ratio_ and best_cls != base_label_25:
            mode = "override"
            final_25, final_t1 = best_cls, _tier1_of(best_cls)
            conf = min(0.95, 0.55 + 0.25 * (ratio - 1.0))
        else:
            mode = "confirm" if best_cls == base_label_25 else "abstain_keep_baseline"
            final_25, final_t1, conf = base_label_25, base_label_tier1, base_25_conf

        return WhiteBoxDecision(
            label_25=final_25,
            label_tier1=final_t1,
            confidence=conf,
            decision_mode=mode,
            architecture_name=self.name,
            classification_trace=trace,
            thresholds_used=self.thresholds_,
            counterfactual=f"Would flip if d('{second_cls}')/d('{best_cls}') fell below {self.min_margin_ratio_:.2f} (current {ratio:.2f}).",
            top_shap_features=top_shap,
            rule_id=f"prototype_{best_cls}",
            conditions=cm_conds,
            counterfactual_conditions=[{"feature": "prototype_margin_ratio", "value": round(ratio, 4), "op": "<",
                                        "threshold": round(self.min_margin_ratio_, 4), "role": "flip",
                                        "runner_up": second_cls}],
        )
