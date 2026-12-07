"""
Tool-using LLM root-cause investigator
======================================
The model gets the detector's class, the candidate causes for that class's
family (shuffled per case, plus ``family_looks_wrong``) and the read-only
tools. It may call up to ``budget`` tools, then must answer in JSON. The
answer is checked (candidates, structure, every number grounded in a tool
output); one retry names the problems. Anything else — no key, network,
quota, a second bad answer — falls back to the rule baseline, which is never
cached. Successful LLM verdicts are cached with the full message log.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pandas as pd

from src.data_gen.v5.causes import FAMILY_NAMES, LABEL_FAMILY
from src.rootcause.llm_client import InvestigationCache, LLMClient, LLMUnavailable
from src.rootcause.rule_baseline import rule_investigate
from src.rootcause.store import V5Store
from src.rootcause.tools import TOOL_SCHEMAS, InvestigationTools
from src.rootcause.validate import check_verdict
from src.rootcause.verdict import Verdict, candidate_list

logger = logging.getLogger(__name__)

LANG_NAMES = {"en": "English", "fr": "French", "ar": "Arabic"}
OUT_OF_SCOPE = ("Root-cause investigation covers device_fault, meter drift/bias, over/undervoltage, power_cut, "
                "dropout/missing_data and tamper_magnetic.")


@dataclass
class CaseContext:
    meter: str
    anchor: pd.Timestamp
    predicted_label: str
    report: dict
    lang: str
    episode_key: str


def _seed(episode_key: str) -> int:
    # Python's hash() is salted per process; the candidate order must be stable.
    return int(hashlib.sha256(episode_key.encode("utf-8")).hexdigest()[:8], 16)


def system_prompt(ctx: CaseContext) -> str:
    family = LABEL_FAMILY[ctx.predicted_label]
    cands = candidate_list(family, seed=_seed(ctx.episode_key))
    lang = LANG_NAMES.get(ctx.lang, "English")
    lines = "\n".join(f"- {c['id']}: {c['description']}" for c in cands)
    return (
        "You are a distribution-grid engineer investigating why a smart meter raised an alarm.\n"
        f"The detector classified the episode as '{ctx.predicted_label}' "
        f"(family {family}: {FAMILY_NAMES.get(family, family)}).\n"
        "Use the tools to gather evidence from the meter, its neighbours, the feeder head, the substation, "
        "assets, customers, maintenance, the DCU and the weather. Compare candidates; look for the clue that "
        "separates them, and for coincidences that only look like a cause.\n"
        "Rules:\n"
        "- Cite only numbers you saw in tool output. Never invent or estimate a value.\n"
        "- Choose 'cause' and 'runner_up' from the candidate ids below, exactly as written.\n"
        "- Use 'family_looks_wrong' only if the evidence shows a different kind of problem; then set "
        "'suggested_family' to one of F1-F6, otherwise null.\n"
        f"- Write 'fact', 'why' and 'explanation' in {lang}; keep ids in English.\n"
        f"Candidates:\n{lines}\n"
        "When you have finished, answer with one JSON object and nothing else:\n"
        '{"cause": "<id>", "runner_up": "<id or null>", "confidence": <0..1>, "suggested_family": null, '
        '"evidence": [{"tool": "<tool name>", "fact": "<what it showed>"}], '
        '"discarded": [{"cause": "<id>", "why": "<reason>"}], "explanation": "<two or three sentences>"}'
    )


def _user_message(ctx: CaseContext, store: V5Store) -> str:
    reg = store.registry.loc[ctx.meter]
    dcu = reg["dcu_id"] if isinstance(reg["dcu_id"], str) else "none (cellular)"
    return (f"Meter {ctx.meter}, alarm at {pd.Timestamp(ctx.anchor).isoformat()}. "
            f"Feeder {reg['feeder_id']}, segment {reg['segment_id']}, substation {reg['substation_id']}, "
            f"DCU {dcu}. The detector's report is available from the 'report' tool.")


def _parse_json(content: Optional[str]) -> Optional[dict]:
    if not content:
        return None
    text = content.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    else:
        a, b = text.find("{"), text.rfind("}")
        if a < 0 or b <= a:
            return None
        text = text[a:b + 1]
    try:
        out = json.loads(text)
    except ValueError:
        return None
    return out if isinstance(out, dict) else None


def _clean_assistant(msg: dict) -> dict:
    out: Dict[str, Any] = {"role": "assistant", "content": msg.get("content")}
    if msg.get("tool_calls"):
        out["tool_calls"] = [{"id": tc.get("id"), "type": "function",
                              "function": {"name": tc["function"]["name"],
                                           "arguments": tc["function"].get("arguments") or "{}"}}
                             for tc in msg["tool_calls"]]
    return out


def _run_tool(tools: InvestigationTools, tc: dict) -> Dict[str, Any]:
    name = tc.get("function", {}).get("name", "")
    raw = tc.get("function", {}).get("arguments") or "{}"
    try:
        args = json.loads(raw) if isinstance(raw, str) else dict(raw)
        if not isinstance(args, dict):
            raise ValueError("arguments must be an object")
    except ValueError as exc:
        out = {"error": f"arguments for {name} are not valid JSON: {exc}"}
        tools.trail.append({"tool": name, "args": {"_raw": str(raw)[:200]}, "output": out})
        return out
    return tools.call(name, args)


def _fallback(ctx: CaseContext, store: V5Store, problems: List[str], note: str, t0: float) -> Verdict:
    v = rule_investigate(InvestigationTools(store, ctx.meter, ctx.anchor, ctx.report), ctx.predicted_label)
    v.source = "rule_fallback"
    v.validator = {"ok": False, "problems": problems, "note": note}
    v.latency_s = round(time.perf_counter() - t0, 3)
    return v


class _Deadline(Exception):
    pass


def investigate(ctx: CaseContext, store: V5Store, client: Optional[LLMClient],
                cache: Optional[InvestigationCache] = None, budget: int = 8,
                deadline_s: float = 90.0) -> Verdict:
    if ctx.predicted_label not in LABEL_FAMILY:
        raise ValueError(OUT_OF_SCOPE)
    t0 = time.perf_counter()
    if client is None:
        return rule_investigate(InvestigationTools(store, ctx.meter, ctx.anchor, ctx.report), ctx.predicted_label)

    prompt = system_prompt(ctx)
    key = cache.key(ctx.episode_key, prompt, client.model) if cache is not None else None
    if cache is not None:
        hit = cache.get(key)
        if hit and "verdict" in hit:
            return Verdict.from_dict(hit["verdict"])

    family = LABEL_FAMILY[ctx.predicted_label]
    cand_ids = [c["id"] for c in candidate_list(family, seed=_seed(ctx.episode_key))]
    tools = InvestigationTools(store, ctx.meter, ctx.anchor, ctx.report)
    messages: List[dict] = [{"role": "system", "content": prompt},
                            {"role": "user", "content": _user_message(ctx, store)}]

    def outputs() -> List[str]:
        return [json.dumps(t["output"], default=str) for t in tools.trail]

    def chat(**kw: Any) -> dict:
        if time.perf_counter() - t0 > deadline_s:
            raise _Deadline()
        msg = client.chat(messages, **kw)
        if not isinstance(msg, dict):
            raise LLMUnavailable("the LLM returned no message")
        return msg

    # JSON mode is not combined with tools (providers may reject the pair); the parser
    # below accepts a JSON object wrapped in prose or a code fence.
    final_kw = {"tools": TOOL_SCHEMAS, "tool_choice": "none"}

    try:
        answer: Optional[dict] = None
        executed = 0
        while executed < budget:
            msg = chat(tools=TOOL_SCHEMAS, tool_choice="auto")
            calls = msg.get("tool_calls") or []
            messages.append(_clean_assistant(msg))
            if not calls:
                answer = msg
                break
            for tc in calls:
                if executed >= budget:
                    out: Dict[str, Any] = {"error": "tool budget exhausted"}
                else:
                    out = _run_tool(tools, tc)
                    executed += 1
                messages.append({"role": "tool", "tool_call_id": tc.get("id"),
                                 "content": json.dumps(out, default=str)})
        if answer is None:
            messages.append({"role": "user", "content": "The tool budget is used up. Answer now with the JSON object."})
            answer = chat(**final_kw)
            messages.append(_clean_assistant(answer))

        raw = _parse_json(answer.get("content"))
        problems = ["the answer is not a JSON object"] if raw is None else check_verdict(raw, cand_ids, outputs())
        retried = False
        if problems:
            retried = True
            messages.append({"role": "user", "content": "Your answer has problems:\n- " + "\n- ".join(problems)
                             + "\nFix them and answer again with the JSON object only."})
            answer = chat(**final_kw)
            messages.append(_clean_assistant(answer))
            raw = _parse_json(answer.get("content"))
            problems = ["the answer is not a JSON object"] if raw is None else check_verdict(raw, cand_ids, outputs())
        if problems:
            return _fallback(ctx, store, problems, "LLM answer failed validation", t0)
    except LLMUnavailable as exc:
        logger.warning("LLM unavailable, using rule baseline: %s", exc)
        return _fallback(ctx, store, [str(exc)], "LLM unavailable", t0)
    except _Deadline:
        logger.warning("LLM investigation exceeded %.0f s, using rule baseline", deadline_s)
        return _fallback(ctx, store, [f"no answer within {deadline_s:.0f} s"], "LLM unavailable (deadline exceeded)", t0)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        logger.warning("Malformed LLM reply, using rule baseline: %s", type(exc).__name__)
        return _fallback(ctx, store, [f"malformed LLM reply ({type(exc).__name__})"], "LLM unavailable", t0)

    v = Verdict(
        cause=raw["cause"], runner_up=raw.get("runner_up") or None, confidence=round(float(raw["confidence"]), 2),
        suggested_family=raw.get("suggested_family") or None,
        evidence=[{"tool": str(e.get("tool", "")), "fact": str(e.get("fact", ""))} for e in raw.get("evidence") or []],
        discarded=[{"cause": str(d.get("cause", "")), "why": str(d.get("why", ""))}
                   for d in raw.get("discarded") or [] if isinstance(d, dict)],
        explanation=str(raw.get("explanation", "")), source="llm", tool_trail=list(tools.trail),
        validator={"ok": True, "problems": [], "retried": retried},
        latency_s=round(time.perf_counter() - t0, 3),
    )
    if cache is not None:
        cache.put(key, {"verdict": v.to_dict(), "model": client.model, "messages": messages,
                        "usage": getattr(client, "last_usage", {})})
    return v
