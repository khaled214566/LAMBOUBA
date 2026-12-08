"""Regression tests for the final-review findings."""
import json
import math

import pandas as pd
import pytest
import requests

from src.geo import serve
from src.geo.serve import RootCauseBackend, UnknownMeter
from src.rootcause import llm_client
from src.rootcause.investigator import CaseContext, investigate
from src.rootcause.llm_client import OpenAIClient, LLMUnavailable, ScriptedClient
from src.rootcause.tools import TOOL_NAMES, InvestigationTools, default_args

ANCHOR = "2026-11-14T10:00:00Z"


class FakeReports:
    dataset = "v5"

    def __init__(self, label="dropout"):
        self.label = label

    def available(self):
        return True

    def report_dict(self, meter, time, lang):
        return {"section_1_verdict": {"final_label_25": self.label, "confidence": 0.9}, "technician": {}}


@pytest.fixture(scope="module")
def cellular_meter(store):
    reg = store.registry
    return reg.index[reg["dcu_id"].isna()][0]


def _ctx(meter, label="dropout"):
    a = pd.Timestamp(ANCHOR)
    return CaseContext(meter=meter, anchor=a, predicted_label=label, report={}, lang="en",
                       episode_key=f"{meter}@{a.isoformat()}")


def _final(cause):
    return {"role": "assistant", "content": json.dumps({
        "cause": cause, "runner_up": None, "confidence": 0.5, "suggested_family": None,
        "evidence": [], "discarded": [], "explanation": "ok"})}


# Critical 1: available() checked a path that does not exist.
def test_available_without_injected_store(v5_root, monkeypatch):
    monkeypatch.setattr("src.rootcause.store.DEFAULT_ROOT", v5_root)
    assert RootCauseBackend(FakeReports(), client=None, cache=None).available() is True


# Critical 2: NaN in tool output made the verdict JSON unparseable.
def test_no_nan_in_any_tool_output(store, cellular_meter):
    t = InvestigationTools(store, cellular_meter, pd.Timestamp(ANCHOR))
    assert t.call("asset", {"meter": cellular_meter})["dcu"] is None
    for name in TOOL_NAMES:
        json.dumps(t.call(name, default_args(name, t)), allow_nan=False)


def test_rc_backend_verdict_is_strict_json(store, cellular_meter):
    v = RootCauseBackend(FakeReports("dropout"), store=store, client=None, cache=None).investigate(
        cellular_meter, ANCHOR, "en")
    json.dumps(v, allow_nan=False)


# Important 1: a fallback must not be remembered.
def test_fallback_not_memoised(store, any_meter, answer_key):
    cause = answer_key[answer_key["label"] == "dropout"]["cause"].iloc[0]
    rc = RootCauseBackend(FakeReports("dropout"), store=store, client=ScriptedClient([LLMUnavailable("429")]),
                          cache=None)
    fallback = rc.investigate(any_meter, ANCHOR, "en")
    assert fallback["source"] == "rule_fallback"
    assert rc.report_result(any_meter, ANCHOR) is fallback
    rc.client = ScriptedClient([_final(cause)])
    assert rc.investigate(any_meter, ANCHOR, "en")["source"] == "llm" and len(rc.client.calls) == 1


# Important 2: other OpenAI failures become LLMUnavailable / rule_fallback, not 500 or 404.
class _Resp:
    status_code = 200
    headers = {}
    text = "<html>"

    def json(self):
        raise requests.JSONDecodeError("bad", "<html>", 0)


def test_openai_non_json_200_is_unavailable(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "openai_x")
    monkeypatch.setattr(llm_client.requests, "post", lambda *a, **k: _Resp())
    with pytest.raises(LLMUnavailable):
        OpenAIClient(model="m", max_retries=0).chat([{"role": "user", "content": "x"}])


def test_openai_chunked_error_is_unavailable(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "openai_x")

    def boom(*a, **k):
        raise requests.exceptions.ChunkedEncodingError("cut")

    monkeypatch.setattr(llm_client.requests, "post", boom)
    with pytest.raises(LLMUnavailable):
        OpenAIClient(model="m", max_retries=0).chat([{"role": "user", "content": "x"}])


def test_malformed_tool_call_falls_back(store, any_meter):
    client = ScriptedClient([{"role": "assistant", "content": None, "tool_calls": [{"id": "c1"}]}])
    assert investigate(_ctx(any_meter), store, client).source == "rule_fallback"


def test_unknown_meter_is_its_own_error(store):
    rc = RootCauseBackend(FakeReports(), store=store, client=None, cache=None)
    with pytest.raises(UnknownMeter):
        rc.investigate("MS212-TN-9999", ANCHOR, "en")


# Important 3: any bad argument is an error result, never an exception.
def test_any_bad_argument_returns_error(store, any_meter):
    t = InvestigationTools(store, any_meter, pd.Timestamp(ANCHOR))
    assert "error" in t.call("weather", {"hours": math.inf})
    assert "error" in t.call("maintenance", {"asset_id": {"a": 1}})


# Important 6: JSON mode is never sent together with tools.
def test_final_call_does_not_mix_json_mode_and_tools(store, any_meter):
    client = ScriptedClient([{"role": "assistant", "content": "not json"}, {"role": "assistant", "content": "x"}])
    investigate(_ctx(any_meter), store, client)
    assert all(not (c["tools"] and c["json_mode"]) for c in client.calls)


# Important 7: an investigation has a wall-clock deadline.
def test_deadline_falls_back(store, any_meter):
    m = any_meter
    import time as _time

    class Slow(ScriptedClient):
        def chat(self, *a, **k):
            _time.sleep(0.3)
            return super().chat(*a, **k)

    client = Slow([{"role": "assistant", "content": None, "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "asset", "arguments": json.dumps({"meter": m})}}]}] * 5)
    v = investigate(_ctx(m), store, client, deadline_s=0.2)
    assert v.source == "rule_fallback" and "deadline" in v.validator["note"].lower() and len(client.calls) == 1
