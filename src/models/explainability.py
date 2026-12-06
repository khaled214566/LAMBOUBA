"""
EnergyMind Tunisia — High-Performance Exact Explainability Layer
================================================================
Provides mathematically exact, deterministic, zero-leakage explanations:
  1. Batch-vectorized Native XGBoost TreeSHAP (pred_contribs=True) for B_ewma:
     - Exact feature-level Shapley attributions
     - Contrastive attributions: phi(predicted_class) - phi(runner_up_class)
     - Domain-grouped attributions (valid via Shapley additivity)
     - Built-in local-accuracy (additivity) verification
  2. Exact Telescopic Path Attribution for ShallowDecisionTreeEscalator
     (option_2_decision_tree):
     - Decomposes leaf_prob - root_prior across exact split steps
     - Guarantees root_prior + sum(step_contribs) == leaf_prob
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.tree import DecisionTreeClassifier

from src.models.xgboost_hybrid import HybridXGBoostDetector

# Maps raw B_ewma and 15-min window features into technician-friendly MS212 domains
FEATURE_DOMAIN_MAP: Dict[str, str] = {
    # Power & Load Residuals
    "derived_load_kW": "Power & Load Residuals",
    "derived_export_kW": "Power & Load Residuals",
    "derived_apparent_kVA": "Power & Load Residuals",
    "derived_reactive_kvar": "Power & Load Residuals",
    "derived_power_factor": "Power & Load Residuals",
    "active_import_kWh": "Power & Load Residuals",
    "active_export_kWh": "Power & Load Residuals",
    "active_import_delta_15m": "Power & Load Residuals",
    "residual_power_kW": "Power & Load Residuals",
    "residual_power_roll_mean_15m": "Power & Load Residuals",
    "load_roll_mean_15m": "Power & Load Residuals",
    "load_roll_std_15m": "Power & Load Residuals",
    "res_pwr_mean_15m": "Power & Load Residuals",
    "res_pwr_abs_mean_15m": "Power & Load Residuals",
    "res_pwr_slope_15m": "Power & Load Residuals",
    "res_pwr_std_15m": "Power & Load Residuals",
    # EWMA Drift & Persistence
    "residual_power_kW_ewma_pos": "EWMA Drift & Persistence",
    "residual_power_kW_ewma_neg": "EWMA Drift & Persistence",
    "residual_power_kW_monitoring_score": "EWMA Drift & Persistence",
    "residual_voltage_V_ewma_pos": "EWMA Drift & Persistence",
    "residual_voltage_V_ewma_neg": "EWMA Drift & Persistence",
    "residual_voltage_V_monitoring_score": "EWMA Drift & Persistence",
    "neutral_imbalance_ratio_ewma_pos": "EWMA Drift & Persistence",
    "neutral_imbalance_ratio_ewma_neg": "EWMA Drift & Persistence",
    "neutral_imbalance_ratio_monitoring_score": "EWMA Drift & Persistence",
    "ewma_any_alert": "EWMA Drift & Persistence",
    "ewma_pwr_score": "EWMA Drift & Persistence",
    "ewma_pwr_pos": "EWMA Drift & Persistence",
    "ewma_pwr_neg": "EWMA Drift & Persistence",
    "ewma_pwr_slope_15m": "EWMA Drift & Persistence",
    "ewma_neut_score": "EWMA Drift & Persistence",
    "ewma_volt_score": "EWMA Drift & Persistence",
    # Voltage & Frequency
    "voltage_V": "Voltage & Frequency",
    "frequency_Hz": "Voltage & Frequency",
    "abs_freq_dev_Hz": "Voltage & Frequency",
    "residual_voltage_V": "Voltage & Frequency",
    "voltage_roll_mean_15m": "Voltage & Frequency",
    "voltage_roll_std_15m": "Voltage & Frequency",
    "voltage_interruptions": "Voltage & Frequency",
    "voltage_restorations": "Voltage & Frequency",
    "res_volt_mean_15m": "Voltage & Frequency",
    "voltage_V_now": "Voltage & Frequency",
    "voltage_V_min_15m": "Voltage & Frequency",
    "voltage_V_max_15m": "Voltage & Frequency",
    "frequency_Hz_now": "Voltage & Frequency",
    # Neutral & Current
    "neutral_current_A": "Neutral & Current",
    "derived_phase_current_A": "Neutral & Current",
    "neutral_imbalance_ratio": "Neutral & Current",
    "neutral_imbalance_roll_mean_15m": "Neutral & Current",
    "neut_imb_mean_15m": "Neutral & Current",
    # Hardware Tamper & Diagnostics
    "magnetic_field_detected": "Hardware Tamper & Diagnostics",
    "top_cover_opened": "Hardware Tamper & Diagnostics",
    "terminal_cover_opened": "Hardware Tamper & Diagnostics",
    "io_swap": "Hardware Tamper & Diagnostics",
    "phase_neutral_swap": "Hardware Tamper & Diagnostics",
    "mains_power_cut": "Hardware Tamper & Diagnostics",
    "neutral_disturbance": "Hardware Tamper & Diagnostics",
    "power_factor_variation_detected": "Hardware Tamper & Diagnostics",
    "breaker_state": "Hardware Tamper & Diagnostics",
    "auto_diagnostic": "Hardware Tamper & Diagnostics",
    "flag_top_cover_any_15m": "Hardware Tamper & Diagnostics",
    "flag_term_cover_any_15m": "Hardware Tamper & Diagnostics",
    "flag_magnetic_any_15m": "Hardware Tamper & Diagnostics",
    "flag_io_swap_any_15m": "Hardware Tamper & Diagnostics",
    "flag_pn_swap_any_15m": "Hardware Tamper & Diagnostics",
    "flag_neut_dist_any_15m": "Hardware Tamper & Diagnostics",
    "flag_power_cut_now": "Hardware Tamper & Diagnostics",
    "diag_not_ok_now": "Hardware Tamper & Diagnostics",
    "diag_not_ok_frac_15m": "Hardware Tamper & Diagnostics",
    # B_ewma Fast-Path Context & Other
    "b_tier1_conf": "Fast-Path Confidence Context",
    "b_label25_conf": "Fast-Path Confidence Context",
    "b_is_normal": "Fast-Path Confidence Context",
    "b_is_drift_bias": "Fast-Path Confidence Context",
    "b_is_cover_tamper": "Fast-Path Confidence Context",
}


def get_feature_domain(feature_name: str) -> str:
    return FEATURE_DOMAIN_MAP.get(feature_name, "Context & Telemetry")


@dataclass
class AnchorExplanation:
    """Complete, axiom-verified explanation for a single episode anchor."""

    top_shap_features: List[Dict[str, Any]] = field(default_factory=list)
    domain_shap_breakdown: List[Dict[str, Any]] = field(default_factory=list)
    contrastive_target: Optional[str] = None
    contrastive_drivers: List[Dict[str, Any]] = field(default_factory=list)
    tree_path_attributions: List[Dict[str, Any]] = field(default_factory=list)
    additivity_error: float = 0.0
    #: Features pushing toward / away from the target class. ``share`` is the
    #: feature's |phi| over the sum of |phi| across all features, so shares of
    #: for + against over every feature add up to exactly 1.
    evidence_for: List[Dict[str, Any]] = field(default_factory=list)
    evidence_against: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class ExactTreeSHAPExplainer:
    """
    Batch-vectorized native XGBoost TreeSHAP explainer for B_ewma.
    Computes exact Shapley values in one DMatrix pass for all episode anchors.
    """

    @staticmethod
    def explain_anchors(
        detector: HybridXGBoostDetector,
        df_ewma_anchors: pd.DataFrame,
        target_labels_25: List[str],
        runner_up_labels_25: Optional[List[Optional[str]]] = None,
        top_k: int = 5,
        verify_additivity: bool = True,
    ) -> List[AnchorExplanation]:
        if detector.model is None or len(df_ewma_anchors) == 0:
            return []

        X_anc = detector._prepare_features(df_ewma_anchors, fit_schema=False)
        booster = detector.model.get_booster()
        dmat = xgb.DMatrix(X_anc, enable_categorical=True)

        contribs = booster.predict(dmat, pred_contribs=True)  # (N, C, F+1)
        if contribs.ndim == 2:
            contribs = contribs[:, None, :]

        max_err = 0.0
        if verify_additivity:
            margins = booster.predict(dmat, output_margin=True)
            if margins.ndim == 1:
                margins = margins[:, None]
            max_err = float(np.max(np.abs(contribs.sum(axis=2) - margins)))
            if max_err > 1e-3:
                raise AssertionError(
                    f"TreeSHAP local-accuracy invariant violated: max |sum(phi)+bias-margin| = {max_err:.6f}"
                )

        classes = list(detector.label_encoder.classes_)
        cls_to_idx = {c: i for i, c in enumerate(classes)}
        feat_names = list(X_anc.columns)

        explanations: List[AnchorExplanation] = []
        for row_i in range(len(X_anc)):
            t_lbl = target_labels_25[row_i]
            c_idx = cls_to_idx.get(t_lbl, 0)
            phi = contribs[row_i, c_idx, :-1]

            # 1. Top-k individual features
            order = np.argsort(np.abs(phi))[::-1][:top_k]
            top_feats: List[Dict[str, Any]] = []
            for j in order:
                j_int = int(j)
                fname = feat_names[j_int]
                raw_val = X_anc.iloc[row_i, j_int]
                val_repr: Any = (
                    str(raw_val)
                    if isinstance(raw_val, (str, pd.Categorical))
                    else (None if pd.isna(raw_val) else round(float(raw_val), 4))
                )
                top_feats.append(
                    {
                        "feature": fname,
                        "domain": get_feature_domain(fname),
                        "value": val_repr,
                        "shap_contribution": round(float(phi[j_int]), 4),
                    }
                )

            # 1b. Evidence for / against with shares of total |phi|
            total_abs = float(np.sum(np.abs(phi))) or 1.0

            def _ev(j_int: int) -> Dict[str, Any]:
                fname = feat_names[j_int]
                raw_val = X_anc.iloc[row_i, j_int]
                val_repr: Any = (
                    str(raw_val)
                    if isinstance(raw_val, (str, pd.Categorical))
                    else (None if pd.isna(raw_val) else round(float(raw_val), 4))
                )
                return {
                    "feature": fname,
                    "domain": get_feature_domain(fname),
                    "value": val_repr,
                    "shap_contribution": round(float(phi[j_int]), 4),
                    "share": round(abs(float(phi[j_int])) / total_abs, 4),
                }

            pos_order = [int(j) for j in np.argsort(phi)[::-1] if phi[int(j)] > 0][:top_k + 1]
            neg_order = [int(j) for j in np.argsort(phi) if phi[int(j)] < 0][:top_k + 1]
            ev_for = [_ev(j) for j in pos_order]
            ev_against = [_ev(j) for j in neg_order]

            # 2. Domain-grouped SHAP (exact sum by Shapley additivity)
            dom_totals: Dict[str, float] = {}
            for j_int, fname in enumerate(feat_names):
                dom = get_feature_domain(fname)
                dom_totals[dom] = dom_totals.get(dom, 0.0) + float(phi[j_int])
            domain_breakdown = [
                {"domain": dom, "shap_sum": round(val, 4)}
                for dom, val in sorted(dom_totals.items(), key=lambda kv: abs(kv[1]), reverse=True)
            ]

            # 3. Contrastive SHAP: phi(target) - phi(runner_up)
            contrastive_lbl: Optional[str] = None
            contrastive_drivers: List[Dict[str, Any]] = []
            if runner_up_labels_25 is not None and row_i < len(runner_up_labels_25):
                ru = runner_up_labels_25[row_i]
                if ru is not None and ru in cls_to_idx and ru != t_lbl:
                    contrastive_lbl = ru
                    phi_ru = contribs[row_i, cls_to_idx[ru], :-1]
                    diff = phi - phi_ru
                    c_order = np.argsort(np.abs(diff))[::-1][:top_k]
                    for j in c_order:
                        j_int = int(j)
                        fname = feat_names[j_int]
                        contrastive_drivers.append(
                            {
                                "feature": fname,
                                "domain": get_feature_domain(fname),
                                "contrastive_shap": round(float(diff[j_int]), 4),
                            }
                        )

            explanations.append(
                AnchorExplanation(
                    top_shap_features=top_feats,
                    domain_shap_breakdown=domain_breakdown,
                    contrastive_target=contrastive_lbl,
                    contrastive_drivers=contrastive_drivers,
                    additivity_error=round(max_err, 8),
                    evidence_for=ev_for,
                    evidence_against=ev_against,
                )
            )

        return explanations


class DecisionTreePathExplainer:
    """
    Exact telescopic path attribution for ShallowDecisionTreeEscalator.
    Decomposes (leaf_prob[c] - root_prior[c]) across every split along the
    decision path so sum(step_contribs) + root_prior == leaf_prob exactly.
    """

    @staticmethod
    def explain_tree_decision(
        tree_clf: DecisionTreeClassifier,
        feature_names: List[str],
        feat_row: pd.Series,
        target_class: str,
    ) -> Tuple[List[Dict[str, Any]], float]:
        classes = list(tree_clf.classes_)
        if target_class not in classes:
            return [], 0.0
        cls_idx = classes.index(target_class)

        x = np.array([[float(feat_row.get(c, 0.0)) for c in feature_names]], dtype=np.float64)
        tree_ = tree_clf.tree_
        node_indicator = tree_clf.decision_path(x)
        path_nodes = list(node_indicator.indices[node_indicator.indptr[0] : node_indicator.indptr[1]])

        def _node_prob(nid: int) -> float:
            counts = tree_.value[nid][0]
            total = float(np.sum(counts))
            return float(counts[cls_idx] / total) if total > 0 else 0.0

        root_prior = _node_prob(path_nodes[0])
        leaf_prob = _node_prob(path_nodes[-1])

        attributions: List[Dict[str, Any]] = []
        raw_sum = 0.0
        for k in range(len(path_nodes) - 1):
            parent_id = path_nodes[k]
            child_id = path_nodes[k + 1]
            feat_idx = int(tree_.feature[parent_id])
            fname = feature_names[feat_idx]
            thr = float(tree_.threshold[parent_id])
            val = float(x[0, feat_idx])
            delta_p = _node_prob(child_id) - _node_prob(parent_id)
            raw_sum += delta_p
            attributions.append(
                {
                    "step": k + 1,
                    "feature": fname,
                    "domain": get_feature_domain(fname),
                    "value": round(val, 4),
                    "condition": f"{'<=' if val <= thr else '>'} {thr:.4f}",
                    "prob_delta": round(delta_p, 6),
                }
            )

        recon_err = abs((root_prior + raw_sum) - leaf_prob)
        return attributions, float(recon_err)
