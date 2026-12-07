"""Rigorous mathematical invariant and latency tests for the explainability layer."""

import time
from pathlib import Path

import numpy as np
import pandas as pd

from src.data.config import MODELS_DIR
from src.data.loader import NeighborhoodDataLoader
from src.models.escalation_service import EscalationService
from src.models.explainability import (
    DecisionTreePathExplainer,
    ExactTreeSHAPExplainer,
)


def test_treeshap_additivity_domain_and_contrastive_on_real_val():
    svc = EscalationService.load_deployed(MODELS_DIR / "hybrid_xgb_ewma")  # v3 data below
    det = svc.detector.base_detector
    df_val = NeighborhoodDataLoader().load_processed_split("val").iloc[:50].copy()
    df_ewma = det.ewma.transform(df_val)

    exps = ExactTreeSHAPExplainer.explain_anchors(
        det,
        df_ewma,
        target_labels_25=["meter_drift"] * len(df_ewma),
        runner_up_labels_25=["normal"] * len(df_ewma),
        top_k=5,
        verify_additivity=True,
    )
    assert len(exps) == 50
    for exp in exps:
        assert exp.additivity_error < 1e-4
        assert len(exp.top_shap_features) == 5
        assert len(exp.domain_shap_breakdown) >= 4
        assert exp.contrastive_target == "normal"
        assert len(exp.contrastive_drivers) == 5


def test_decision_tree_telescopic_path_additivity():
    svc = EscalationService.load_deployed(MODELS_DIR / "hybrid_xgb_ewma")  # v3 data below
    tree_esc = svc.detector.escalator
    feat_row = pd.Series({name: 0.0 for name in tree_esc.feature_names_})
    feat_row["ewma_pwr_score"] = 3.5
    feat_row["ewma_pwr_slope_15m"] = 0.28

    attrs, recon_err = DecisionTreePathExplainer.explain_tree_decision(
        tree_esc.tree,
        tree_esc.feature_names_,
        feat_row,
        target_class="meter_drift",
    )
    assert len(attrs) >= 1
    assert recon_err < 1e-9


def test_deployed_service_end_to_end_and_latency():
    svc = EscalationService.load_deployed(MODELS_DIR / "hybrid_xgb_ewma")  # v3 data below
    assert svc.detector.escalator.name == "option_2_decision_tree"

    df_ts = NeighborhoodDataLoader().load_processed_split("test_spatial").iloc[:2000].copy()
    t0 = time.perf_counter()
    preds_df, summaries = svc.score_batch(df_ts, compute_shap_on_anchor=True)
    elapsed_s = time.perf_counter() - t0

    assert len(preds_df) == 2000
    assert elapsed_s < 10.0  # fast end-to-end scoring + batch TreeSHAP
    if summaries:
        rep = svc.generate_report(summaries[0]["episode_id"], output_format="json")
        s2 = rep["section_2_why_classified"]
        assert s2["additivity_error"] < 1e-4
        assert len(s2["top_shap_features"]) == 5
        assert len(s2["domain_shap_breakdown"]) >= 1
        assert len(s2["tree_path_attributions"]) >= 1

        md = svc.generate_report(summaries[0]["episode_id"], output_format="markdown")
        html_out = svc.generate_report(summaries[0]["episode_id"], output_format="html")
        # The audit trail lives in the JSON report; the field report stays short.
        assert "TreeSHAP" not in md and "TreeSHAP" not in html_out
        assert "## What we saw" in md
