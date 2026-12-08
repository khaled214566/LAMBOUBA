"""
Tool-using LLM root-cause investigator
======================================
The model gets the detector's class, the candidate causes for that class's
family (shuffled per case, plus ``family_looks_wrong``) and the read-only
tools. It may call up to ``budget`` tools, then must answer in JSON. The
answer is checked (candidates, structure, every number grounded in a tool
output); one retry names the problems. If a provider fails, the next
configured provider starts a fresh investigation. When no provider can
answer or the answer fails validation, the rule baseline answers instead.
Successful LLM verdicts are cached with the full message log.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence

import pandas as pd

from src.data_gen.v5.causes import FAMILY_NAMES, LABEL_FAMILY
from src.rootcause.llm_client import InvestigationCache, LLMClient, LLMUnavailable
from src.rootcause.rule_baseline import rule_investigate
from src.rootcause.store import V5Store
from src.rootcause.tools import TOOL_NAMES, TOOL_SCHEMAS, InvestigationTools, default_args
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


def _collect_batch(messages: List[dict], tools: InvestigationTools, chat: Callable[..., dict], limit: int) -> None:
    """Select and run several reads in one turn to avoid resending tool schemas and history."""
    functions = [t["function"] for t in TOOL_SCHEMAS]
    options = ", ".join(f"{f['name']}({', '.join(f['parameters']['properties'])})" for f in functions)
    item = {"type": "object", "properties": {
        "name": {"type": "string", "enum": sorted(TOOL_NAMES)},
        "args": {"type": "object", "description": "Optional argument overrides for this case."},
    }, "required": ["name"]}
    schema = {"type": "function", "function": {
        "name": "collect_evidence",
        "description": f"Read focused evidence for this case in one batch. Reads: {options}.",
        "parameters": {"type": "object", "properties": {
            "calls": {"type": "array", "items": item, "minItems": 1, "maxItems": limit},
        }, "required": ["calls"]},
    }}
    messages[-1]["content"] += (f"\nFirst call collect_evidence once with up to {limit} focused reads that can "
                                "distinguish the most likely causes. You will get all results before answering.")
    msg = chat(tools=[schema], tool_choice="required")
    calls = msg.get("tool_calls") or []
    if len(calls) != 1 or calls[0]["function"]["name"] != "collect_evidence":
        raise LLMUnavailable("The model did not return an evidence batch")
    call = calls[0]
    reads = json.loads(call["function"]["arguments"]).get("calls")
    if not isinstance(reads, list):
        raise LLMUnavailable("The model returned an invalid evidence batch")
    results = []
    for read in reads[:limit]:
        if not isinstance(read, dict):
            continue
        name, overrides = read.get("name"), read.get("args", {})
        if isinstance(name, str) and name in TOOL_NAMES and isinstance(overrides, dict):
            out = tools.call(name, {**default_args(name, tools), **overrides})
            results.append({"tool": name, "output": out})
    if not results:
        raise LLMUnavailable("The model returned no usable evidence reads")
    messages.extend([_clean_assistant(msg), {"role": "tool", "tool_call_id": call["id"],
                     "content": json.dumps(results, default=str, separators=(",", ":"))}])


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
                deadline_s: float = 90.0, *, fallback_clients: Sequence[LLMClient] = ()) -> Verdict:
    if ctx.predicted_label not in LABEL_FAMILY:
        raise ValueError(OUT_OF_SCOPE)
    t0 = time.perf_counter()
    clients = [c for c in (client, *fallback_clients) if c is not None]
    if not clients:
        return rule_investigate(InvestigationTools(store, ctx.meter, ctx.anchor, ctx.report), ctx.predicted_label)

    prompt = system_prompt(ctx)
    keys = [(cache.key(ctx.episode_key, prompt, c.model, getattr(c, "provider", None)) if cache is not None else None)
            for c in clients]
    # A cached answer from either provider should avoid a new request, even
    # when the previous investigation had to fail over to the second provider.
    if cache is not None:
        for key in keys:
            hit = cache.get(key) if key is not None else None
            if hit and "verdict" in hit:
                v = Verdict.from_dict(hit["verdict"])
                v.model = v.model or hit.get("model")  # answers cached before the model was recorded
                return v

    problems: List[str] = []
    for candidate, key in zip(clients, keys):
        try:
            return _investigate_llm(ctx, store, candidate, prompt, cache, key, budget, deadline_s, t0)
        except LLMUnavailable as exc:
            logger.warning("LLM request failed (%s): %s", getattr(candidate, "name", candidate.model), exc)
            problems.append(str(exc))
        except _Deadline:
            logger.warning("LLM investigation exceeded %.0f s, using rule baseline", deadline_s)
            problems.append(f"no answer within {deadline_s:.0f} s")
            return _fallback(ctx, store, problems, "LLM unavailable (deadline exceeded)", t0)
    return _fallback(ctx, store, problems, "LLM unavailable", t0)


def _investigate_llm(ctx: CaseContext, store: V5Store, client: LLMClient, prompt: str,
                     cache: Optional[InvestigationCache], key: Optional[str], budget: int,
                     deadline_s: float, t0: float) -> Verdict:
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

    # Groq's token-per-minute limit makes repeated evidence turns costly. Ask
    # for one focused batch, then send the results without any tool schemas.
    batch = getattr(client, "batch_evidence", False)
    final_kw = {"json_mode": True} if batch else {"tools": TOOL_SCHEMAS, "tool_choice": "none"}

    try:
        answer: Optional[dict] = None
        if batch:
            if budget > 0:
                _collect_batch(messages, tools, chat, min(budget, 4))
            instruction = ("Use the collected evidence and return the verdict JSON now. Cite exact tool values "
                           "when using numbers; otherwise describe the evidence qualitatively. "
                           "Put your confidence only in the confidence field.")
        else:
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
            instruction = "The tool budget is used up. Answer now with the JSON object."
        if answer is None:
            messages.append({"role": "user", "content": instruction})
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
            logger.warning("%s answer failed validation: %s", getattr(client, "provider", client.model), problems)
            return _fallback(ctx, store, problems, "LLM answer failed validation", t0)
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
        provider=getattr(client, "provider", None),
        model=getattr(client, "model", None),
    )
    if cache is not None and key is not None:
        cache.put(key, {"verdict": v.to_dict(), "model": client.model, "messages": messages,
                        "usage": getattr(client, "last_usage", {})})
    return v


def translate_verdict(verdict: Dict[str, Any], lang: str, client: Any) -> Dict[str, Any]:
    """The same verdict with its free text (explanation, evidence facts, discard reasons) in ``lang``.

    One chat request, no tools. Ids, numbers and the verdict itself never change; when the model
    is unavailable or its answer does not fit, the original text is kept.
    """
    out = dict(verdict, lang=lang)
    clients = [c for c in (client if isinstance(client, (list, tuple)) else [client]) if c is not None]
    if not clients:
        return out
    evidence = [dict(e) for e in verdict.get("evidence") or []]
    discarded = [dict(d) for d in verdict.get("discarded") or []]
    payload = {"explanation": verdict.get("explanation") or "",
               "facts": [str(e.get("fact", "")) for e in evidence],
               "reasons": [str(d.get("why", "")) for d in discarded]}
    messages = [
        {"role": "system", "content": (
            f"Translate the string values of this JSON object into {LANG_NAMES.get(lang, 'English')}. "
            "Keep every number, unit, identifier and code (anything in snake_case or upper case) exactly as written. "
            "Keep the same keys and the same number of list items. Answer with the JSON object only.")},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]
    raw = None
    for c in clients:  # next provider or key when one fails
        try:
            raw = _parse_json(c.chat(messages, json_mode=True).get("content"))
            break
        except (LLMUnavailable, AttributeError, TypeError) as exc:
            logger.warning("Verdict translation failed: %s", exc)
    if (not isinstance(raw, dict) or not isinstance(raw.get("explanation"), str)
            or not isinstance(raw.get("facts"), list) or len(raw["facts"]) != len(evidence)
            or not isinstance(raw.get("reasons"), list) or len(raw["reasons"]) != len(discarded)):
        logger.warning("Verdict translation did not keep the structure; keeping the original text")
        return out
    out["explanation"] = raw["explanation"]
    out["evidence"] = [dict(e, fact=str(f)) for e, f in zip(evidence, raw["facts"])]
    out["discarded"] = [dict(d, why=str(w)) for d, w in zip(discarded, raw["reasons"])]
    out["translated_from"] = verdict.get("lang")
    return out
