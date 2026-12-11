import json
import re
from types import SimpleNamespace

import pandas as pd
import pytest

from src.data_gen.v5.causes import LABEL_FAMILY
from src.rootcause.investigator import CaseContext, investigate, system_prompt
from src.rootcause.llm_client import InvestigationCache, LLMUnavailable, ScriptedClient
from src.rootcause.tools import InvestigationTools


@pytest.fixture(scope="module")
def fixture_case(answer_key, store):
    ak = answer_key[answer_key["label"].isin(list(LABEL_FAMILY)) & ~answer_key["is_trap"]]
    row = ak.iloc[0]
    meter = row["representative"]
    anchor = pd.Timestamp(row["start_ts"]) + pd.Timedelta(minutes=10)
    ctx = CaseContext(meter=meter, anchor=anchor, predicted_label=row["label"], report={"label": row["label"]},
                      lang="en", episode_key=f"{meter}@{anchor.isoformat()}")
    return SimpleNamespace(ctx=ctx, true_cause_id=row["cause"], meter=meter)


def tool_call(name, args, cid="c1"):
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": cid, "type": "function",
                            "function": {"name": name, "arguments": json.dumps(args)}}]}


def final_json(cause, runner_up=None, explanation="The evidence fits.", fact="segment peers checked"):
    return {"role": "assistant", "content": json.dumps({
        "cause": cause, "runner_up": runner_up, "confidence": 0.7, "suggested_family": None,
        "evidence": [{"tool": "neighbours", "fact": fact}], "discarded": [], "explanation": explanation})}


def _a_number_from(store, case, name, args):
    out = json.dumps(InvestigationTools(store, case.meter, case.ctx.anchor).call(name, args))
    nums = [t for t in re.findall(r"(?<![\w.:-])\d+\.\d+(?![\w:-])", out)]
    return nums[0] if nums else None


def test_happy_path_with_scripted_client(fixture_case, store):
    args = {"meter": fixture_case.meter, "scope": "segment"}
    num = _a_number_from(store, fixture_case, "neighbours", args)
    fact = f"a peer reads {num}" if num else "segment peers checked"
    client = ScriptedClient([tool_call("neighbours", args), final_json(fixture_case.true_cause_id, fact=fact)])
    v = investigate(fixture_case.ctx, store, client)
    assert v.source == "llm" and v.validator["ok"] and len(v.tool_trail) == 1
    assert v.cause == fixture_case.true_cause_id


def test_budget_enforced(fixture_case, store):
    m = fixture_case.meter
    class Greedy(ScriptedClient):  # asks for a tool every time it may
        def chat(self, messages, tools=None, tool_choice="auto", json_mode=False):
            if tool_choice == "none":
                return super().chat(messages, tools, tool_choice, json_mode)
            self.calls.append({"messages": list(messages), "tool_choice": tool_choice, "json_mode": json_mode})
            return tool_call("asset", {"meter": m}, cid=f"c{len(self.calls)}")

    client = Greedy([final_json(fixture_case.true_cause_id)])
    v = investigate(fixture_case.ctx, store, client, budget=8)
    assert len(v.tool_trail) == 8 and v.source == "llm"
    assert client.calls[-1]["tool_choice"] == "none" and not client.calls[-1]["json_mode"]


def test_bad_tool_args_count_and_continue(fixture_case, store):
    m = fixture_case.meter
    client = ScriptedClient([tool_call("neighbours", {"meter": m, "scope": "city"}),
                             tool_call("asset", {"meter": m, "colour": "red"}, cid="c2"),
                             tool_call("asset", {"meter": m}, cid="c3"),
                             final_json(fixture_case.true_cause_id)])
    v = investigate(fixture_case.ctx, store, client)
    assert len(v.tool_trail) == 3 and "error" in v.tool_trail[0]["output"] and "error" in v.tool_trail[1]["output"]
    assert v.source == "llm"
    # Every tool result went back to the model as a tool message.
    assert sum(1 for msg in client.calls[-1]["messages"] if msg["role"] == "tool") == 3


def test_invented_number_retry_then_fallback(fixture_case, store):
    c = fixture_case.true_cause_id
    client = ScriptedClient([final_json(c, explanation="voltage hit 999 V"), final_json(c, explanation="voltage hit 999 V")])
    v = investigate(fixture_case.ctx, store, client)
    assert v.source == "rule_fallback" and "999" in " ".join(v.validator["problems"])
    assert "999" in client.calls[1]["messages"][-1]["content"]  # the retry named the problem


def test_retry_fixes_the_answer(fixture_case, store):
    c = fixture_case.true_cause_id
    client = ScriptedClient([final_json(c, explanation="voltage hit 999 V"), final_json(c)])
    v = investigate(fixture_case.ctx, store, client)
    assert v.source == "llm" and v.validator["ok"] and v.validator["retried"]


def test_unavailable_falls_back_and_is_not_cached(fixture_case, store, tmp_path):
    cache = InvestigationCache(tmp_path)
    v = investigate(fixture_case.ctx, store, ScriptedClient([LLMUnavailable("down")]), cache=cache)
    assert v.source == "rule_fallback" and v.validator["ok"] is False and "unavailable" in v.validator["note"].lower()
    assert list(tmp_path.glob("*.json")) == []


def test_unparseable_answer_falls_back(fixture_case, store):
    client = ScriptedClient([{"role": "assistant", "content": "I think it is the cable"},
                             {"role": "assistant", "content": "still not json"}])
    assert investigate(fixture_case.ctx, store, client).source == "rule_fallback"


def test_cache_hit_makes_no_call(fixture_case, store, tmp_path):
    cache = InvestigationCache(tmp_path)
    first = investigate(fixture_case.ctx, store, ScriptedClient([final_json(fixture_case.true_cause_id)]), cache=cache)
    assert first.source == "llm" and len(list(tmp_path.glob("*.json"))) == 1
    again = ScriptedClient([])
    second = investigate(fixture_case.ctx, store, again, cache=cache)
    assert second.cause == first.cause and again.calls == []
    # A different language is a different prompt, so a different cache entry.
    fr = CaseContext(**{**fixture_case.ctx.__dict__, "lang": "fr"})
    assert investigate(fr, store, ScriptedClient([]), cache=cache).source == "rule_fallback"


def test_no_client_uses_rule(fixture_case, store):
    assert investigate(fixture_case.ctx, store, None).source == "rule"


def test_out_of_family_label_raises(fixture_case, store):
    bad = CaseContext(**{**fixture_case.ctx.__dict__, "predicted_label": "tamper_cover"})
    with pytest.raises(ValueError):
        investigate(bad, store, ScriptedClient([]))


def test_prompt_has_language_candidates_and_no_answer(fixture_case):
    p = system_prompt(fixture_case.ctx)
    assert "English" in p and "family_looks_wrong" in p and fixture_case.true_cause_id in p
    assert "is_trap" not in p and "answer_key" not in p
    assert "French" in system_prompt(CaseContext(**{**fixture_case.ctx.__dict__, "lang": "fr"}))
