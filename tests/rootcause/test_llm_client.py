import pytest

from src.rootcause import llm_client
from src.rootcause.llm_client import GroqClient, InvestigationCache, LLMUnavailable, ScriptedClient


class _Resp:
    def __init__(self, status, body=None, headers=None):
        self.status_code = status
        self._body = body or {}
        self.headers = headers or {}
        self.text = str(body)

    def json(self):
        return self._body


def _ok(content="hi"):
    return _Resp(200, {"choices": [{"message": {"role": "assistant", "content": content}}],
                       "usage": {"total_tokens": 10}})


def test_cache_roundtrip_and_language_in_key(tmp_path):
    c = InvestigationCache(tmp_path)
    k_en = c.key("MS212-TN-0005@2026-11-26T10:00Z", "prompt-en", "m")
    k_fr = c.key("MS212-TN-0005@2026-11-26T10:00Z", "prompt-fr", "m")
    assert k_en != k_fr and c.get(k_en) is None
    c.put(k_en, {"verdict": {"cause": "x"}})
    assert c.get(k_en)["verdict"]["cause"] == "x"


def test_groq_retries_429_then_succeeds(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    calls = []

    def fake_post(url, headers, json, timeout):
        calls.append(json)
        return _Resp(429, {}, {"Retry-After": "0"}) if len(calls) == 1 else _ok("done")

    monkeypatch.setattr(llm_client.requests, "post", fake_post)
    msg = GroqClient(model="m").chat([{"role": "user", "content": "x"}])
    assert msg["content"] == "done" and len(calls) == 2


def test_groq_raises_unavailable_without_leaking_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret123")
    monkeypatch.setattr(llm_client.requests, "post", lambda *a, **k: _Resp(503, {"error": "gsk_secret123 down"}))
    with pytest.raises(LLMUnavailable) as ei:
        GroqClient(model="m", max_retries=1).chat([{"role": "user", "content": "x"}])
    assert "gsk_secret123" not in str(ei.value)


def test_groq_timeout_is_unavailable(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_x")

    def boom(*a, **k):
        raise llm_client.requests.Timeout("slow")

    monkeypatch.setattr(llm_client.requests, "post", boom)
    with pytest.raises(LLMUnavailable):
        GroqClient(model="m", max_retries=0).chat([{"role": "user", "content": "x"}])


def test_available_reflects_env(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert GroqClient.available() is False
    monkeypatch.setenv("GROQ_API_KEY", "gsk_x")
    assert GroqClient.available() is True


def test_default_model_from_env(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_x")
    monkeypatch.setenv("GROQ_MODEL", "some-model")
    assert GroqClient().model == "some-model"


def test_scripted_client_replays_and_records():
    c = ScriptedClient([{"role": "assistant", "content": "a"}])
    assert c.chat([{"role": "user", "content": "q"}], tools=[{"x": 1}], tool_choice="none")["content"] == "a"
    assert c.calls[0]["tool_choice"] == "none"
    with pytest.raises(LLMUnavailable):
        c.chat([])


def test_load_dotenv_reads_key_without_overriding(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("GROQ_API_KEY=gsk_from_dotenv\n", encoding="utf-8")

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert llm_client.load_dotenv(env_file) is True
    assert GroqClient.available() is True
    assert GroqClient()._api_key == "gsk_from_dotenv"

    # Must not override an already-set environment variable
    monkeypatch.setenv("GROQ_API_KEY", "gsk_already_set")
    llm_client.load_dotenv(env_file)
    assert GroqClient()._api_key == "gsk_already_set"
