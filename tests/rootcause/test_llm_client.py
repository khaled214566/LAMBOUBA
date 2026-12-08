import pytest
from types import SimpleNamespace

from src.rootcause import llm_client
from src.rootcause.llm_client import OpenAIClient, InvestigationCache, LLMUnavailable, ScriptedClient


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


def test_openai_retries_429_then_succeeds(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "openai_test")
    calls = []
    requests = []

    def fake_post(url, headers, json, timeout):
        requests.append((url, headers))
        calls.append(json)
        return _Resp(429, {}, {"Retry-After": "0"}) if len(calls) == 1 else _ok("done")

    monkeypatch.setattr(llm_client.requests, "post", fake_post)
    msg = OpenAIClient(model="m").chat([{"role": "user", "content": "x"}])
    assert msg["content"] == "done" and len(calls) == 2
    assert requests[0][0] == llm_client.OPENAI_URL
    assert requests[0][1]["Authorization"] == "Bearer openai_test"


def test_openai_raises_unavailable_without_leaking_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "openai_secret123")
    monkeypatch.setattr(llm_client.requests, "post", lambda *a, **k: _Resp(503, {"error": "openai_secret123 down"}))
    with pytest.raises(LLMUnavailable) as ei:
        OpenAIClient(model="m", max_retries=1).chat([{"role": "user", "content": "x"}])
    assert "openai_secret123" not in str(ei.value)


def test_scrub_hides_masked_api_key_fragment():
    text = '{"message":"Incorrect API key: sk-ab12********yz89"}'
    cleaned = llm_client._scrub(text, None)
    assert "ab12" not in cleaned and "yz89" not in cleaned
    assert "sk-***" in cleaned


def test_openai_timeout_is_unavailable(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "openai_x")

    def boom(*a, **k):
        raise llm_client.requests.Timeout("slow")

    monkeypatch.setattr(llm_client.requests, "post", boom)
    with pytest.raises(LLMUnavailable):
        OpenAIClient(model="m", max_retries=0).chat([{"role": "user", "content": "x"}])


def test_available_reflects_env(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert OpenAIClient.available() is False
    monkeypatch.setenv("OPENAI_API_KEY", "openai_x")
    assert OpenAIClient.available() is True


def test_default_model_from_env(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "openai_x")
    monkeypatch.setenv("OPENAI_MODEL", "some-model")
    assert OpenAIClient().model == "some-model"


def test_default_model(monkeypatch):
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "openai_x")
    assert OpenAIClient().model == "gpt-6.2-sol"


def test_configured_agentrouter_uses_its_endpoint_and_key(monkeypatch):
    monkeypatch.setenv("AGENTROUTER_API_KEY", "agentrouter_test")
    monkeypatch.delenv("AGENTROUTER_MODEL", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "openai_test")
    monkeypatch.delenv("ROOTCAUSE_GROQ_FALLBACK", raising=False)

    def post(url, headers, json, timeout):
        assert url == "https://agentrouter.org/v1/chat/completions"
        assert headers["Authorization"] == "Bearer agentrouter_test"
        assert json["model"] == "gpt-6.2-sol"
        return _ok("done")

    monkeypatch.setattr(llm_client.requests, "post", post)
    client, = llm_client.configured_clients()
    assert client.chat([{"role": "user", "content": "Investigate"}])["content"] == "done"


def test_scripted_client_replays_and_records():
    c = ScriptedClient([{"role": "assistant", "content": "a"}])
    assert c.chat([{"role": "user", "content": "q"}], tools=[{"x": 1}], tool_choice="none")["content"] == "a"
    assert c.calls[0]["tool_choice"] == "none"
    with pytest.raises(LLMUnavailable):
        c.chat([])


def test_load_dotenv_reads_key_without_overriding(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("OPENAI_API_KEY=openai_from_dotenv\n", encoding="utf-8")

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert llm_client.load_dotenv(env_file) is True
    assert OpenAIClient.available() is True
    assert OpenAIClient()._api_key == "openai_from_dotenv"

    # Must not override an already-set environment variable
    monkeypatch.setenv("OPENAI_API_KEY", "openai_already_set")
    llm_client.load_dotenv(env_file)
    assert OpenAIClient()._api_key == "openai_already_set"


def test_load_dotenv_reads_src_env_after_root_without_overriding(monkeypatch, tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    (tmp_path / ".env").write_text("OPENAI_MODEL=root-model\n", encoding="utf-8")
    (source / ".env").write_text(
        "OPENAI_API_KEY=openai_from_src\nOPENAI_MODEL=src-model\n", encoding="utf-8")
    monkeypatch.setattr(llm_client, "PROJECT_ROOT", tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)

    assert llm_client.load_dotenv() is True
    assert OpenAIClient.available() is True
    assert OpenAIClient()._api_key == "openai_from_src"
    assert OpenAIClient().model == "root-model"


def _clear_providers(monkeypatch):
    for name in ("AGENTROUTER_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY", "GROQ_API_KEYS",
                 "ROOTCAUSE_PROVIDER", "ROOTCAUSE_GROQ_FALLBACK", "GROQ_MODEL",
                 *(f"GROQ_API_KEY_{i}" for i in range(2, 10))):
        monkeypatch.delenv(name, raising=False)


def test_groq_keys_in_order_without_blanks_or_duplicates(monkeypatch):
    _clear_providers(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_a")
    monkeypatch.setenv("GROQ_API_KEY_2", "")
    monkeypatch.setenv("GROQ_API_KEY_3", "gsk_c")
    monkeypatch.setenv("GROQ_API_KEYS", "gsk_a, gsk_d")
    assert llm_client.groq_keys() == ["gsk_a", "gsk_c", "gsk_d"]


def test_groq_provider_fails_over_to_the_next_key(monkeypatch):
    _clear_providers(monkeypatch)
    monkeypatch.setenv("ROOTCAUSE_PROVIDER", "groq")
    monkeypatch.setenv("AGENTROUTER_API_KEY", "agentrouter_test")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_1")
    monkeypatch.setenv("GROQ_API_KEY_2", "gsk_2")
    monkeypatch.setenv("GROQ_API_KEY_3", "gsk_3")
    clients = llm_client.configured_clients()
    assert [c.provider for c in clients] == ["Groq", "Groq", "Groq", "AgentRouter"]
    assert [c.key_label for c in clients[:3]] == ["key 1", "key 2", "key 3"]
    assert all("gsk_" not in repr(c) and "gsk_" not in c.name for c in clients)

    seen = []

    def post(url, headers, json, timeout):
        seen.append(headers["Authorization"])
        if headers["Authorization"] == "Bearer gsk_1":
            return SimpleNamespace(status_code=429, headers={"Retry-After": "30"}, text="")
        if headers["Authorization"] == "Bearer gsk_2":
            return SimpleNamespace(status_code=401, text="")
        return _ok("done")

    monkeypatch.setattr(llm_client.requests, "post", post)
    monkeypatch.setattr(llm_client.time, "sleep", lambda s: pytest.fail("a key that is not last must not wait"))
    answer = None
    for c in clients:
        try:
            answer = c.chat([{"role": "user", "content": "q"}])
            break
        except LLMUnavailable:
            continue
    assert answer["content"] == "done"
    assert seen == ["Bearer gsk_1", "Bearer gsk_2", "Bearer gsk_3"]


def test_default_order_keeps_groq_opt_in(monkeypatch):
    _clear_providers(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "openai_test")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_1")
    assert [c.provider for c in llm_client.configured_clients()] == ["OpenAI"]
