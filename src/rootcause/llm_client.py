"""LLM access for the root-cause investigator.

AgentRouter, OpenAI, and Groq use chat-completions endpoints with plain
``requests`` (no SDK). Each reads its own API key from the environment.
Groq accepts several keys (GROQ_API_KEY, GROQ_API_KEY_2, GROQ_API_KEY_3, ...
or a comma-separated GROQ_API_KEYS); when one key fails or is rate limited,
the next key takes over. ROOTCAUSE_PROVIDER=groq makes Groq the main provider.
ScriptedClient replays canned assistant messages for tests.
InvestigationCache stores finished investigations on disk so a repeated
click costs no network call.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import tempfile
import time
from pathlib import Path
from typing import List, Optional, Protocol

import requests

from src.data.config import PROJECT_ROOT

logger = logging.getLogger(__name__)

AGENTROUTER_URL = "https://agentrouter.org/v1/chat/completions"
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "gpt-6.2-sol"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
MAX_RETRY_AFTER_S = 20.0


def load_dotenv(env_path: Optional[Path] = None) -> bool:
    """Populate unset environment variables from local .env files."""
    paths = [Path(env_path)] if env_path is not None else [PROJECT_ROOT / ".env", PROJECT_ROOT / "src" / ".env"]
    loaded = False
    for path in paths:
        if not path.is_file():
            continue
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key:
                os.environ.setdefault(key, val)
                loaded = True
    return loaded


load_dotenv()


class LLMUnavailable(RuntimeError):
    """The LLM could not produce an answer (no key, network, 5xx, quota)."""


class LLMClient(Protocol):
    model: str

    def chat(self, messages: List[dict], tools: Optional[List[dict]] = None,
             tool_choice: str = "auto", json_mode: bool = False) -> dict: ...


def _scrub(text: str, secret: Optional[str]) -> str:
    text = str(text)
    if secret:
        text = text.replace(secret, "***")
    text = re.sub(r"\b(sk-|gsk_)[A-Za-z0-9_-]{2,}\*+[A-Za-z0-9_-]{2,}\b", r"\1***", text)
    return text[:300]


class _ChatCompletionsClient:
    provider: str
    url: str
    key_env: str
    model_env: str
    default_model: str
    chat_options: dict = {}

    def __init__(self, model: Optional[str] = None, api_key: Optional[str] = None,
                 timeout: float = 60.0, max_retries: int = 2, key_label: str = ""):
        self.model = (model or os.environ.get(self.model_env) or "").strip() or self.default_model
        self._api_key = (api_key or os.environ.get(self.key_env) or "").strip()
        self.timeout = timeout
        self.max_retries = max_retries
        self.key_label = key_label  # e.g. "key 2"; never the key itself
        self.last_usage: dict = {}

    @classmethod
    def available(cls) -> bool:
        return bool(os.environ.get(cls.key_env, "").strip())

    def __repr__(self) -> str:  # never show the key
        label = f", {self.key_label}" if self.key_label else ""
        return f"{type(self).__name__}(model={self.model!r}{label})"

    @property
    def name(self) -> str:
        """Provider, model and key slot for logs, e.g. ``Groq/openai/gpt-oss-120b (key 2)``."""
        return f"{self.provider}/{self.model}" + (f" ({self.key_label})" if self.key_label else "")

    def chat(self, messages: List[dict], tools: Optional[List[dict]] = None,
             tool_choice: str = "auto", json_mode: bool = False) -> dict:
        if not self._api_key:
            raise LLMUnavailable(f"{self.key_env} is not set")
        body: dict = {"model": self.model, "messages": messages, **self.chat_options}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = tool_choice
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}

        last = "no attempt"
        for attempt in range(self.max_retries + 1):
            try:
                resp = requests.post(self.url, headers=headers, json=body, timeout=self.timeout)
            except requests.RequestException as exc:
                last = f"network error: {type(exc).__name__}"
                logger.warning("%s %s (attempt %d)", self.provider, last, attempt + 1)
                continue
            if resp.status_code == 200:
                try:
                    data = resp.json()
                except ValueError:
                    last = "non-JSON response body"
                    logger.warning("%s returned a non-JSON body (attempt %d)", self.provider, attempt + 1)
                    continue
                try:
                    msg = data["choices"][0]["message"]
                    if not isinstance(msg, dict):
                        raise TypeError
                    self.last_usage = data.get("usage", {}) or {}
                    return msg
                except (KeyError, IndexError, TypeError):
                    raise LLMUnavailable(f"{self.provider} returned a malformed response") from None
            if resp.status_code == 401:
                raise LLMUnavailable(f"{self.provider} rejected {self.key_env} (HTTP 401)")
            if resp.status_code == 429:
                try:
                    wait = float(resp.headers.get("Retry-After", "2"))
                except ValueError:
                    wait = 2.0
                last = "rate limited (429)"
                if attempt < self.max_retries:
                    wait = max(0.0, min(wait, MAX_RETRY_AFTER_S))
                    logger.warning("%s 429, retrying after %.1fs", self.provider, wait)
                    time.sleep(wait)
                continue
            if resp.status_code >= 500:
                last = f"server error {resp.status_code}"
                logger.warning("%s %s (attempt %d)", self.provider, last, attempt + 1)
                continue
            # 4xx other than 429: not retryable.
            raise LLMUnavailable(f"{self.provider} rejected the request ({resp.status_code}): "
                                 f"{_scrub(resp.text, self._api_key)}")
        raise LLMUnavailable(f"{self.provider} unavailable after {self.max_retries + 1} attempt(s): {last}")


class AgentRouterClient(_ChatCompletionsClient):
    provider = "AgentRouter"
    url = AGENTROUTER_URL
    key_env = "AGENTROUTER_API_KEY"
    model_env = "AGENTROUTER_MODEL"
    default_model = DEFAULT_MODEL


class OpenAIClient(_ChatCompletionsClient):
    provider = "OpenAI"
    url = OPENAI_URL
    key_env = "OPENAI_API_KEY"
    model_env = "OPENAI_MODEL"
    default_model = DEFAULT_MODEL


class GroqClient(_ChatCompletionsClient):
    provider = "Groq"
    url = GROQ_URL
    key_env = "GROQ_API_KEY"
    model_env = "GROQ_MODEL"
    default_model = DEFAULT_GROQ_MODEL
    chat_options = {"temperature": 0.0}
    batch_evidence = True


def groq_keys() -> List[str]:
    """Every configured Groq key, in order, without duplicates or blanks."""
    raw = [os.environ.get("GROQ_API_KEY", "")]
    raw += [os.environ.get(f"GROQ_API_KEY_{i}", "") for i in range(2, 10)]
    raw += os.environ.get("GROQ_API_KEYS", "").split(",")
    keys: List[str] = []
    for k in (x.strip().strip('"').strip("'") for x in raw):
        if k and k not in keys:
            keys.append(k)
    return keys


def groq_clients() -> List[_ChatCompletionsClient]:
    """One client per Groq key. All but the last give up quickly on a rate limit,
    because the next key is the faster way to an answer."""
    keys = groq_keys()
    return [GroqClient(api_key=k, max_retries=2 if i == len(keys) - 1 else 0,
                       key_label=f"key {i + 1}" if len(keys) > 1 else "")
            for i, k in enumerate(keys)]


def configured_clients() -> tuple[_ChatCompletionsClient, ...]:
    """The providers to try, in order.

    ROOTCAUSE_PROVIDER=groq: every Groq key, then AgentRouter or OpenAI if configured.
    Otherwise (default): AgentRouter, else OpenAI; Groq keys follow only with
    ROOTCAUSE_GROQ_FALLBACK=1.
    """
    main: list[_ChatCompletionsClient] = []
    if AgentRouterClient.available():
        main.append(AgentRouterClient())
    elif OpenAIClient.available():
        main.append(OpenAIClient())
    if os.environ.get("ROOTCAUSE_PROVIDER", "").strip().lower() == "groq":
        return tuple(groq_clients() + main)
    if os.environ.get("ROOTCAUSE_GROQ_FALLBACK", "").strip() == "1":
        main += groq_clients()
    return tuple(main)


class ScriptedClient:
    """Replays preset assistant messages in order; records every call."""

    def __init__(self, replies: List[dict], model: str = "scripted"):
        self._replies = list(replies)
        self.model = model
        self.calls: List[dict] = []

    def chat(self, messages: List[dict], tools: Optional[List[dict]] = None,
             tool_choice: str = "auto", json_mode: bool = False) -> dict:
        self.calls.append({"messages": [dict(m) for m in messages], "tools": tools,
                           "tool_choice": tool_choice, "json_mode": json_mode})
        if not self._replies:
            raise LLMUnavailable("scripted client has no replies left")
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class InvestigationCache:
    def __init__(self, root=PROJECT_ROOT / "data" / "v5" / "llm_cache"):
        self.root = Path(root)

    @staticmethod
    def key(episode_key: str, prompt: str, model: str, provider: Optional[str] = None) -> str:
        h = hashlib.sha256()
        for part in (episode_key, model, prompt, provider or ""):
            h.update(part.encode("utf-8"))
            h.update(b"\x00")
        return h.hexdigest()

    def _path(self, key: str) -> Path:
        return self.root / f"{key}.json"

    def get(self, key: str) -> Optional[dict]:
        p = self._path(key)
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def put(self, key: str, record: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.root, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(record, f, ensure_ascii=False, indent=1, default=str)
            os.replace(tmp, self._path(key))
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
