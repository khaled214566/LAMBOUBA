"""RootCauseBackend against the small v5 store, with a fake report backend (no detector)."""
import json
from types import SimpleNamespace

import pytest

from src.geo.serve import OUT_OF_SCOPE, OutOfFamily, RootCauseBackend, UnknownMeter
from src.rootcause import llm_client


class FakeReports:
    dataset = "v5"

    def __init__(self, label):
        self.label = label
        self.calls = 0

    def available(self):
        return True

    def report_dict(self, meter, time, lang):
        self.calls += 1
        return {"section_1_verdict": {"final_label_25": self.label, "confidence": 0.9},
                "technician": {"summary": "s", "key_readings": [], "severity": {"urgency": "routine"}}}


def test_out_of_family_label_is_422_error(store, any_meter):
    rc = RootCauseBackend(FakeReports("tamper_io_swap"), store=store, client=None, cache=None)
    with pytest.raises(OutOfFamily) as ei:
        rc.investigate(any_meter, "2026-11-14T10:00:00Z", "en")
    assert str(ei.value) == OUT_OF_SCOPE


def test_unknown_meter_is_key_error(store):
    rc = RootCauseBackend(FakeReports("device_fault"), store=store, client=None, cache=None)
    with pytest.raises(UnknownMeter):
        rc.investigate("MS212-TN-9999", "2026-11-14T10:00:00Z", "en")


def test_rule_verdict_without_key_and_memoised(store, any_meter):
    reports = FakeReports("device_fault")
    rc = RootCauseBackend(reports, store=store, client=None, cache=None)
    v = rc.investigate(any_meter, "2026-11-14T10:00:00Z", "fr")
    assert v["source"] == "rule" and "cause_description" in v
    assert rc.investigate(any_meter, "2026-11-14T10:00:00Z", "fr") is v and reports.calls == 1
    assert rc.cached(any_meter, "2026-11-14T10:00:00Z", "fr") is v
    assert rc.cached(any_meter, "2026-11-14T10:00:00Z", "en") is None


@pytest.mark.parametrize("openai_status, groq_fallback, source, provider", [
    (200, False, "llm", "OpenAI"),
    (401, False, "rule_fallback", None),
    (401, True, "llm", "Groq"),
])
def test_configured_provider_requests_and_cached_answer(store, any_meter, tmp_path, monkeypatch,
                                                       openai_status, groq_fallback, source, provider):
    monkeypatch.delenv("AGENTROUTER_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "openai_test")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "groq_test")
    if groq_fallback:
        monkeypatch.setenv("ROOTCAUSE_GROQ_FALLBACK", "1")
    else:
        monkeypatch.delenv("ROOTCAUSE_GROQ_FALLBACK", raising=False)
    calls = []
    message = {"role": "assistant", "content": json.dumps({
        "cause": "end_of_life", "runner_up": None, "confidence": 0.7, "suggested_family": None,
        "evidence": [], "discarded": [], "explanation": "The meter is old."})}
    batch = {"role": "assistant", "content": None, "tool_calls": [{
        "id": "evidence", "type": "function", "function": {"name": "collect_evidence",
            "arguments": json.dumps({"calls": [{"name": "report"}, {"name": "weather", "args": {"hours": 6}}]})},
    }]}

    def post(url, headers, timeout, **kwargs):
        calls.append((url, headers["Authorization"]))
        body = kwargs["json"]
        reply = message
        if url == llm_client.OPENAI_URL:
            assert body["model"] == "gpt-6.2-sol"
            assert body["tools"] and body["tool_choice"] == "auto"
            if openai_status == 401:
                return SimpleNamespace(status_code=401)
        elif len(calls) == 2:
            assert body["tool_choice"] == "required" and len(body["tools"]) == 1
            reply = batch
        else:
            assert "tools" not in body and body["response_format"] == {"type": "json_object"}
            tool_msg = next(m for m in body["messages"] if m["role"] == "tool")
            assert tool_msg["tool_call_id"] == "evidence"
            report, weather = json.loads(tool_msg["content"])
            assert report["output"]["label"] == "device_fault" and weather["output"]["window_hours"] == 6
        return SimpleNamespace(status_code=200, json=lambda: {"choices": [{"message": reply}]})

    monkeypatch.setattr(llm_client.requests, "post", post)
    cache = llm_client.InvestigationCache(tmp_path)
    case = (any_meter, "2026-11-14T10:00:00Z", "en")
    rc = RootCauseBackend(FakeReports("device_fault"), store=store, cache=cache)
    verdict = rc.investigate(*case)
    assert verdict["source"] == source and verdict["provider"] == provider

    expected = [(llm_client.OPENAI_URL, "Bearer openai_test")]
    if groq_fallback:
        expected += [(llm_client.GROQ_URL, "Bearer groq_test")] * 2
        assert [read["tool"] for read in verdict["tool_trail"]] == ["report", "weather"]
    assert calls == expected

    if source == "llm":
        restarted = RootCauseBackend(FakeReports("device_fault"), store=store, cache=cache)
        assert restarted.investigate(*case) == verdict
        assert calls == expected


def test_anchor_at_data_start_degrades_gracefully(store, any_meter):
    rc = RootCauseBackend(FakeReports("power_cut"), store=store, client=None, cache=None)
    start = store.data_start.isoformat()
    v = rc.investigate(any_meter, start, "en")
    assert v["source"] == "rule" and v["cause"]
