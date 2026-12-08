"""Keep the developer's .env provider choice out of the tests.

llm_client loads .env into os.environ on import; tests that need a provider set
their own variables with monkeypatch.
"""
import pytest

_PROVIDER_SWITCHES = ("ROOTCAUSE_PROVIDER", "GROQ_API_KEYS", *(f"GROQ_API_KEY_{i}" for i in range(2, 10)))


@pytest.fixture(autouse=True)
def _isolate_llm_provider_settings(monkeypatch):
    for name in _PROVIDER_SWITCHES:
        monkeypatch.delenv(name, raising=False)
