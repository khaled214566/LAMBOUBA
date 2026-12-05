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
import pandas as pd

from src.data.config import MODELS_DIR
from src.models.technician_report import (
    generate_technician_report,
    render_report_html,
    render_report_markdown,
)
from src.models.whitebox_escalation_core import (
    BaseWhiteBoxEscalator,
    EscalationConfig,
    WhiteBoxEscalatedDetector,
)
from src.models.xgboost_hybrid import HybridXGBoostDetector


class EscalationService:
    """Two-tier service managing always-on summaries and on-demand technician reports."""

    def __init__(self, detector: WhiteBoxEscalatedDetector):
        self.detector = detector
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
    ) -> Any:
        """
        On-demand full 6-section TechnicianReport for a cached episode_id.
        `output_format` in {"json", "markdown", "html"}.
        """
        if episode_id not in self._episode_cache:
            raise KeyError(f"Episode '{episode_id}' not found in service cache.")

        report = generate_technician_report(
            self._episode_cache[episode_id],
            llm_polish_fn=llm_polish_fn,
        )
        fmt = output_format.lower()
        if fmt == "json":
            return report
        if fmt == "markdown":
            return render_report_markdown(report)
        if fmt == "html":
            return render_report_html(report)
        raise ValueError(f"Unsupported output_format: {output_format}")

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
        return cls(WhiteBoxEscalatedDetector(base, escalator, config))

    @classmethod
    def load_deployed(
        cls,
        base_model_dir: Optional[Path] = None,
    ) -> "EscalationService":
        """Loads the production-deployed option_2_decision_tree bundle on B_ewma."""
        model_dir = Path(base_model_dir) if base_model_dir is not None else (MODELS_DIR / "hybrid_xgb_ewma")
        return cls.from_saved(model_dir, model_dir / "deployed_escalator.joblib")
