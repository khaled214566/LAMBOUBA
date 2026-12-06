"""
Guardrails on a root-cause answer
=================================
* Every number the answer states must appear in some tool output. Rounding an
  output value is allowed; inventing a value is not.
* The cause and runner-up must be candidates.
* ``suggested_family`` is present exactly when the cause is ``family_looks_wrong``.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Sequence

from src.rootcause.verdict import FAMILY_LOOKS_WRONG

#: A standalone number: not part of an id (MS212-TN-0005), a date or a clock time.
_CLAIM = re.compile(r"(?<![\w.:-])-?\d+(?:\.\d+)?(?![\w:-])")
_ANY = re.compile(r"-?\d+(?:\.\d+)?")
FAMILIES = {"F1", "F2", "F3", "F4", "F5", "F6"}
REQUIRED = ("cause", "runner_up", "confidence", "evidence", "discarded", "explanation")


def _decimals(tok: str) -> int:
    return len(tok.split(".")[1]) if "." in tok else 0


def ungrounded_numbers(text: str, tool_outputs: Sequence[str]) -> List[str]:
    """Numbers in ``text`` that no tool output contains (allowing rounding and a dropped sign)."""
    seen = set()
    for out in tool_outputs:
        for tok in _ANY.findall(out):
            try:
                seen.add(float(tok))
            except ValueError:
                continue
    bad: List[str] = []
    for tok in _CLAIM.findall(text or ""):
        val = float(tok)
        if abs(val) in (0.0, 1.0):
            continue
        d = _decimals(tok)
        if any(round(x, d) == round(val, d) or round(abs(x), d) == round(abs(val), d) for x in seen):
            continue
        bad.append(tok)
    return bad


def check_verdict(raw: Dict[str, Any], candidates: Sequence[str], tool_outputs: Sequence[str]) -> List[str]:
    """Problems with a raw answer; an empty list means it is valid."""
    problems: List[str] = []
    if not isinstance(raw, dict):
        return ["the answer is not a JSON object"]
    for k in REQUIRED:
        if k not in raw:
            problems.append(f"missing key {k!r}")
    cause = raw.get("cause")
    if cause not in candidates:
        problems.append(f"cause {cause!r} is not one of the candidates {list(candidates)}")
    ru = raw.get("runner_up")
    if ru is not None and ru not in candidates:
        problems.append(f"runner_up {ru!r} is not one of the candidates")
    fam = raw.get("suggested_family")
    if cause == FAMILY_LOOKS_WRONG and fam not in FAMILIES:
        problems.append("suggested_family must be one of F1-F6 when cause is family_looks_wrong")
    if cause != FAMILY_LOOKS_WRONG and fam not in (None, ""):
        problems.append("suggested_family must be null unless cause is family_looks_wrong")
    try:
        conf = float(raw.get("confidence"))
        if not 0.0 <= conf <= 1.0:
            problems.append(f"confidence {conf} is outside [0, 1]")
    except (TypeError, ValueError):
        problems.append("confidence is not a number")
    ev = raw.get("evidence") or []
    if not isinstance(ev, list) or not all(isinstance(e, dict) and "fact" in e for e in ev):
        problems.append("evidence must be a list of {tool, fact} objects")
        ev = []
    text = " ".join(str(e.get("fact", "")) for e in ev) + " " + str(raw.get("explanation", ""))
    for d in raw.get("discarded") or []:
        if isinstance(d, dict):
            text += " " + str(d.get("why", ""))
    bad = ungrounded_numbers(text, tool_outputs)
    if bad:
        problems.append(f"numbers not found in any tool output: {', '.join(sorted(set(bad)))}")
    return problems
