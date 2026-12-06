"""The root-cause verdict shared by the rule baseline, the LLM investigator, the report and the console."""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from src.data_gen.v5.causes import CAUSES, FAMILY_NAMES, candidates

FAMILY_LOOKS_WRONG = "family_looks_wrong"
FAMILY_LOOKS_WRONG_TEXT = ("The anomaly class itself looks wrong: the evidence points to a different family "
                           "of problem.")


@dataclass
class Verdict:
    cause: str
    runner_up: Optional[str]
    confidence: float
    suggested_family: Optional[str]
    evidence: List[Dict[str, str]]
    discarded: List[Dict[str, str]]
    explanation: str
    source: str  # "llm" | "rule" | "rule_fallback"
    tool_trail: List[Dict[str, Any]] = field(default_factory=list)
    validator: Dict[str, Any] = field(default_factory=dict)
    latency_s: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["cause_description"] = describe(self.cause)
        d["runner_up_description"] = describe(self.runner_up) if self.runner_up else None
        d["suggested_family_name"] = FAMILY_NAMES.get(self.suggested_family or "", None)
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Verdict":
        keys = cls.__dataclass_fields__.keys()
        return cls(**{k: d[k] for k in keys if k in d})


def describe(cause_id: Optional[str]) -> str:
    if cause_id == FAMILY_LOOKS_WRONG:
        return FAMILY_LOOKS_WRONG_TEXT
    return CAUSES[cause_id].description if cause_id in CAUSES else str(cause_id)


def candidate_list(family: str, seed: int) -> List[Dict[str, str]]:
    """The family's causes in a per-case shuffled order, then the ``family_looks_wrong`` option."""
    items = [{"id": c.id, "description": c.description} for c in candidates(family)]
    random.Random(seed).shuffle(items)
    return items + [{"id": FAMILY_LOOKS_WRONG, "description": FAMILY_LOOKS_WRONG_TEXT}]
