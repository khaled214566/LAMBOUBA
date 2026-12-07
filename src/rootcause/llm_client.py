"""LLM access for the root-cause investigator.

GroqClient talks to Groq's OpenAI-compatible chat endpoint with plain
``requests`` (no SDK). The API key is read from ``GROQ_API_KEY`` only and is
never placed in exception text or logs. ScriptedClient replays canned
assistant messages for tests. InvestigationCache stores finished
investigations on disk so a repeated click costs no network call.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import List, Optional, Protocol

import requests

from src.data.config import PROJECT_ROOT

logger = logging.getLogger(__name__)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-120b"
MAX_RETRY_AFTER_S = 20.0


def load_dotenv(env_path: Path = PROJECT_ROOT / ".env") -> bool:
    """Populate unset environment variables from a local .env file."""
    path = Path(env_path)
    if not path.is_file():
        return False
    loaded = False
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
    return text[:300]


class GroqClient:
    def __init__(self, model: Optional[str] = None, api_key: Optional[str] = None,
                 timeout: float = 60.0, max_retries: int = 2):
        self.model = model or os.environ.get("GROQ_MODEL") or DEFAULT_MODEL
        self._api_key = api_key or os.environ.get("GROQ_API_KEY")
        self.timeout = timeout
        self.max_retries = max_retries
        self.last_usage: dict = {}

    @staticmethod
    def available() -> bool:
        return bool(os.environ.get("GROQ_API_KEY"))

    def __repr__(self) -> str:  # never show the key
        return f"GroqClient(model={self.model!r})"

    def chat(self, messages: List[dict], tools: Optional[List[dict]] = None,
             tool_choice: str = "auto", json_mode: bool = False) -> dict:
        if not self._api_key:
            raise LLMUnavailable("GROQ_API_KEY is not set")
        body: dict = {"model": self.model, "messages": messages, "temperature": 0.0}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = tool_choice
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}

        last = "no attempt"
        for attempt in range(self.max_retries + 1):
            try:
                resp = requests.post(GROQ_URL, headers=headers, json=body, timeout=self.timeout)
            except requests.RequestException as exc:
                last = f"network error: {type(exc).__name__}"
                logger.warning("Groq %s (attempt %d)", last, attempt + 1)
                continue
            if resp.status_code == 200:
                try:
                    data = resp.json()
                except ValueError:
                    last = "non-JSON response body"
                    logger.warning("Groq returned a non-JSON body (attempt %d)", attempt + 1)
                    continue
                self.last_usage = data.get("usage", {}) or {}
                try:
                    msg = data["choices"][0]["message"]
                    if not isinstance(msg, dict):
                        raise TypeError
                    return msg
                except (KeyError, IndexError, TypeError):
                    raise LLMUnavailable("Groq returned a malformed response") from None
            if resp.status_code == 429:
                try:
                    wait = float(resp.headers.get("Retry-After", "2"))
                except ValueError:
                    wait = 2.0
                last = "rate limited (429)"
                logger.warning("Groq 429, retrying after %.1fs", min(wait, MAX_RETRY_AFTER_S))
                if attempt < self.max_retries:
                    time.sleep(max(0.0, min(wait, MAX_RETRY_AFTER_S)))
                continue
            if resp.status_code >= 500:
                last = f"server error {resp.status_code}"
                logger.warning("Groq %s (attempt %d)", last, attempt + 1)
                continue
            # 4xx other than 429: not retryable.
            raise LLMUnavailable(f"Groq rejected the request ({resp.status_code}): "
                                 f"{_scrub(resp.text, self._api_key)}")
        raise LLMUnavailable(f"Groq unavailable after {self.max_retries + 1} attempt(s): {last}")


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
    def key(episode_key: str, prompt: str, model: str) -> str:
        h = hashlib.sha256()
        for part in (episode_key, model, prompt):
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
