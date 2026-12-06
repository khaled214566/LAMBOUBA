"""
EnergyMind Tunisia — Two-Tier White-Box Escalation Service
==========================================================
Front-end facing service wrapper:
  1. score_batch(df) -> 0-token EpisodeSummary list + predictions DataFrame
  2. generate_report(episode_id, output_format=..., llm_polish_fn=None)
     -> On-demand 6-section TechnicianReport when technician clicks "Generate"
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd

from src.data.config import MODELS_DIR
from src.models.technician_report import (
    generate_technician_report,
    render_report_html,
    render_report_markdown,
)
from src.models.whitebox_escalation_core import (
    BaseWhiteBoxEscalator,
    EpisodeSummary,
    EscalationConfig,
    ThresholdProvenance,
    WhiteBoxDecision,
    WhiteBoxEscalatedDetector,
    evaluate_row_triggers,
    extract_causal_window_features,
)
from src.models.xgboost_hybrid import HybridXGBoostDetector


class EscalationService:
    """Two-tier service managing always-on summaries and on-demand technician reports."""

    def __init__(self, detector: WhiteBoxEscalatedDetector, case_index: Optional[Any] = None):
        self.detector = detector
        #: Optional ``SimilarCaseIndex`` used for the "similar past cases" section.
        self.case_index = case_index
        self._episode_cache: Dict[str, Any] = {}

    def score_batch(
        self,
        df: pd.DataFrame,
        compute_shap_on_anchor: bool = True,
    ) -> Tuple[pd.DataFrame, List[Dict[str, Any]]]:
        """
        Runs fast-path B_ewma + white-box escalation.
        Returns (preds_df, compact_episode_summaries) using 0 LLM tokens.
        """
        preds_df, summaries, details = self.detector.predict_with_escalation(
            df, compute_shap=compute_shap_on_anchor
        )
        self._episode_cache.update(details)
        return preds_df, [s.to_dict() for s in summaries]

    def generate_report(
        self,
        episode_id: str,
        output_format: str = "json",
        llm_polish_fn: Optional[Callable[[Dict[str, Any]], str]] = None,
        lang: str = "en",
    ) -> Any:
        """
        On-demand full TechnicianReport for a cached episode_id.
        `output_format` in {"json", "markdown", "html"}; `lang` in {"en", "fr", "ar"}.
        """
        if episode_id not in self._episode_cache:
            raise KeyError(f"Episode '{episode_id}' not found in service cache.")

        report = generate_technician_report(
            self._episode_cache[episode_id],
            llm_polish_fn=llm_polish_fn,
            lang=lang,
            case_index=self.case_index,
        )
        fmt = output_format.lower()
        if fmt == "json":
            return report
        if fmt == "markdown":
            return render_report_markdown(report)
        if fmt == "html":
            return render_report_html(report)
        raise ValueError(f"Unsupported output_format: {output_format}")

    def detail_at(
        self,
        df_meter: pd.DataFrame,
        anchor_ts: Any,
        episode_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Builds an ``episode_detail`` for one meter at an arbitrary minute, so a
        report can be generated for anything an operator clicks on.

        ``df_meter`` holds that meter's rows up to (at least) ``anchor_ts``;
        earlier rows give the causal EWMA monitor its history. If the escalation
        triggers fire at the anchor, the white-box escalator decides exactly as
        in ``predict_with_escalation``. Otherwise the AI model's answer stands
        and the report says so: no rule ran, because none was triggered.
        """
        from src.models.explainability import DecisionTreePathExplainer, ExactTreeSHAPExplainer

        det = self.detector
        cfg = det.config
        base = det.base_detector
        anchor = pd.Timestamp(anchor_ts)
        if anchor.tzinfo is None:
            anchor = anchor.tz_localize("UTC")
        sub = df_meter.copy()
        sub["event_timestamp"] = pd.to_datetime(sub["event_timestamp"], utc=True)
        sub = sub[sub["event_timestamp"] <= anchor].sort_values("event_timestamp", kind="mergesort").reset_index(drop=True)
        if sub.empty:
            raise KeyError(f"No telemetry at or before {anchor}.")
        meter_id = str(sub["meter_id"].iloc[-1])

        df_ewma = base.ewma.transform(sub).reset_index(drop=True)
        bp = base.predict(sub).reset_index(drop=True)
        probs_25, _, _ = base.predict_proba(sub)
        i = len(sub) - 1
        triggers = evaluate_row_triggers(df_ewma, bp, cfg)[i]
        feat_row = extract_causal_window_features(df_ewma, bp, i, 0, cfg.window_minutes)
        b25 = str(bp.at[i, "pred_label_25"])
        bt1 = str(bp.at[i, "pred_label_tier1"])
        t1c = float(bp.at[i, "tier1_confidence"])
        c25 = float(bp.at[i, "label_25_confidence"])

        if triggers:
            decision = det.escalator.predict_episode(
                feat_row=feat_row, base_label_25=b25, base_label_tier1=bt1,
                base_t1_conf=t1c, base_25_conf=c25, triggers=triggers, top_shap=[],
            )
            if hasattr(det.escalator, "tree") and hasattr(det.escalator, "feature_names_"):
                decision.tree_path_attributions, _ = DecisionTreePathExplainer.explain_tree_decision(
                    det.escalator.tree, det.escalator.feature_names_, feat_row, decision.label_25)
        else:
            decision = WhiteBoxDecision(
                label_25=b25, label_tier1=bt1, confidence=c25, decision_mode="confirm",
                architecture_name="b_ewma_only",
                classification_trace=[
                    f"NO TRIGGER: tier1_confidence={t1c:.4f} >= tau_tier1={cfg.tau_tier1:.4f}, "
                    f"label_25_confidence={c25:.4f} >= tau_25={cfg.tau_25:.4f}, no EWMA or sensor disagreement; "
                    f"B_ewma={b25} stands without white-box review."
                ],
                thresholds_used=[
                    ThresholdProvenance("tau_tier1", "val_calibrated",
                                        "quantile(tier1_confidence | val NORMAL, q=0.015) clipped to [0.60, 0.92]",
                                        cfg.tau_tier1, None, "Below this category confidence a white-box review is triggered."),
                    ThresholdProvenance("tau_25", "val_calibrated",
                                        "quantile(label_25_confidence | val NORMAL, q=0.020) clipped to [0.55, 0.90]",
                                        cfg.tau_25, None, "Below this class confidence a white-box review is triggered."),
                ],
                counterfactual=f"Would be escalated for white-box review if label_25_confidence < {cfg.tau_25:.4f}.",
                rule_id="no_trigger",
                conditions=[
                    {"feature": "b_label25_conf", "value": round(c25, 4), "op": ">=", "threshold": round(cfg.tau_25, 4), "role": "check"},
                    {"feature": "b_tier1_conf", "value": round(t1c, 4), "op": ">=", "threshold": round(cfg.tau_tier1, 4), "role": "check"},
                ],
                counterfactual_conditions=[
                    {"feature": "b_label25_conf", "value": round(c25, 4), "op": "<", "threshold": round(cfg.tau_25, 4), "role": "flip"},
                ],
            )

        # Runner-up for the contrastive view: the AI's own answer if overruled,
        # else the AI's second most probable class.
        classes = list(base.label_encoder.classes_)
        order = list(np.argsort(probs_25[i])[::-1])
        runner = b25 if decision.label_25 != b25 else next((classes[j] for j in order if classes[j] != decision.label_25), None)
        exp = ExactTreeSHAPExplainer.explain_anchors(base, df_ewma.iloc[[i]], [decision.label_25], runner_up_labels_25=[runner])[0]
        decision.top_shap_features = exp.top_shap_features
        decision.domain_shap_breakdown = exp.domain_shap_breakdown
        decision.contrastive_target = exp.contrastive_target
        decision.contrastive_drivers = exp.contrastive_drivers
        decision.additivity_error = exp.additivity_error
        decision.evidence_for = exp.evidence_for
        decision.evidence_against = exp.evidence_against

        ts_str = anchor.isoformat()
        ep_id = episode_id or f"EP-{meter_id}-{anchor.strftime('%Y%m%dT%H%M')}"
        summary = EpisodeSummary(
            episode_id=ep_id, meter_id=meter_id, timestamp=ts_str,
            final_label_25=decision.label_25, final_label_tier1=decision.label_tier1, baseline_label_25=b25,
            was_overridden=decision.label_25 != b25, architecture_name=decision.architecture_name,
            confidence=round(float(decision.confidence), 4), triggers=list(triggers),
            one_line_summary=f"{meter_id} @ {ts_str}: {decision.label_25} ({decision.label_tier1}) "
                             f"[{decision.decision_mode}, conf={decision.confidence:.2f}] — {decision.classification_trace[0]}",
            top_driver=exp.top_shap_features[0]["feature"] if exp.top_shap_features else "",
        )
        win_start = max(0, i - cfg.window_minutes + 1)
        detail = {
            "summary": summary,
            "decision": decision,
            "feat_row": feat_row,
            "ewma_h": float(getattr(base.ewma, "h", float("nan"))),
            "window_df": df_ewma.iloc[win_start: i + 1].copy(),
            "triggers": list(triggers),
            "baseline": {"pred_label_25": b25, "pred_label_tier1": bt1, "tier1_confidence": t1c, "label_25_confidence": c25},
        }
        self._episode_cache[ep_id] = detail
        return detail

    def save_escalator(self, path: Path) -> Path:
        """Saves the fitted white-box escalator and config."""
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {"escalator": self.detector.escalator, "config": self.detector.config},
            out,
        )
        return out

    @classmethod
    def from_saved(
        cls,
        base_model_dir: Path,
        escalator_path: Path,
    ) -> "EscalationService":
        """Loads B_ewma + a saved white-box escalator into an EscalationService."""
        base = HybridXGBoostDetector.load(base_model_dir)
        payload = joblib.load(escalator_path)
        escalator: BaseWhiteBoxEscalator = payload["escalator"]
        config: EscalationConfig = payload["config"]
        case_index = None
        case_path = Path(base_model_dir) / "case_index.joblib"
        if case_path.exists():
            from src.models.similar_cases import SimilarCaseIndex

            case_index = SimilarCaseIndex.load(case_path)
        return cls(WhiteBoxEscalatedDetector(base, escalator, config), case_index=case_index)

    @classmethod
    def load_deployed(
        cls,
        base_model_dir: Optional[Path] = None,
    ) -> "EscalationService":
        """Loads the deployed escalator bundle (v4 when present, else v3) on B_ewma."""
        if base_model_dir is not None:
            model_dir = Path(base_model_dir)
        elif (MODELS_DIR / "hybrid_xgb_ewma_v4" / "deployed_escalator.joblib").exists():
            model_dir = MODELS_DIR / "hybrid_xgb_ewma_v4"
        else:
            model_dir = MODELS_DIR / "hybrid_xgb_ewma"
        return cls.from_saved(model_dir, model_dir / "deployed_escalator.joblib")
