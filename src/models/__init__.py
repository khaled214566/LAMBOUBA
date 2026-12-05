"""
EnergyMind Tunisia — Hybrid Detection Models
=============================================
Exports CausalCUSUM, HybridXGBoostDetector, and evaluation utilities.
"""

from src.models.cusum import CausalCUSUM
from src.models.escalation_service import EscalationService
from src.models.evaluate import evaluate_split
from src.models.explainability import (
    AnchorExplanation,
    DecisionTreePathExplainer,
    ExactTreeSHAPExplainer,
    get_feature_domain,
)
from src.models.technician_report import (
    generate_technician_report,
    render_report_html,
    render_report_markdown,
)
from src.models.whitebox_escalation_core import (
    EpisodeSummary,
    EscalationConfig,
    ThresholdProvenance,
    WhiteBoxDecision,
    WhiteBoxEscalatedDetector,
)
from src.models.whitebox_escalators import (
    CalibratedScorecardEscalator,
    PhysicsEwmaRuleEngine,
    PrototypeCaseMatcherEscalator,
    ShallowDecisionTreeEscalator,
)
from src.models.xgboost_hybrid import HybridXGBoostDetector

__all__ = [
    "CausalCUSUM",
    "HybridXGBoostDetector",
    "evaluate_split",
    "EscalationConfig",
    "ThresholdProvenance",
    "WhiteBoxDecision",
    "EpisodeSummary",
    "WhiteBoxEscalatedDetector",
    "PhysicsEwmaRuleEngine",
    "ShallowDecisionTreeEscalator",
    "CalibratedScorecardEscalator",
    "PrototypeCaseMatcherEscalator",
    "EscalationService",
    "generate_technician_report",
    "render_report_markdown",
    "render_report_html",
]
