"""Provider-agnostic chat clients (standard library HTTP only, no SDKs).

* ``template`` – no model; ``make_client`` returns None and the briefing is the
  deterministic template (default for tests, and the fallback);
* ``ollama`` – local Ollama server (``OLLAMA_BASE_URL``, ``LLM_MODEL``), the default;
* ``openai_compatible`` – any ``/chat/completions`` endpoint (hosted API, vLLM,
  LM Studio): ``LLM_API_BASE``, ``LLM_API_KEY``, ``LLM_MODEL``. There is no
  default base URL, so fact sheets leave the Mac only if you configure one.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

from corridor_ai.decision_support.config import LLMConfig

Transport = Callable[[str, dict[str, Any], dict[str, str], float], dict[str, Any]]


class LLMError(RuntimeError):
    """The provider could not produce an answer (connection, HTTP or format error)."""


def http_post_json(url: str, payload: dict[str, Any], headers: dict[str, str],
                   timeout: float) -> dict[str, Any]:  # fmt: skip
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json", **headers},
                                 method="POST")  # fmt: skip
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - configured URL
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:300]
        raise LLMError(f"HTTP {exc.code} from {urlparse(url).netloc}: {body}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LLMError(f"cannot reach {urlparse(url).netloc}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise LLMError(f"invalid JSON response from {urlparse(url).netloc}") from exc


def is_local(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local")


class LLMClient:
    name = "base"
    model = ""

    def complete(self, messages: list[dict[str, str]]) -> str:
        raise NotImplementedError


class OllamaClient(LLMClient):
    name = "ollama"

    def __init__(self, cfg: LLMConfig, transport: Transport = http_post_json) -> None:
        if not cfg.model:
            raise LLMError("no model configured: set LLM_MODEL (see ai/docs/llm_agent.md)")
        self.cfg, self.model, self.transport = cfg, cfg.model, transport
        self.url = cfg.ollama_base_url.rstrip("/") + "/api/chat"

    def complete(self, messages):
        c = self.cfg
        payload: dict[str, Any] = {
            "model": c.model, "messages": messages, "stream": False,
            "options": {"temperature": c.temperature, "seed": c.seed, "num_ctx": c.num_ctx},
        }  # fmt: skip
        if c.json_mode:
            payload["format"] = "json"
        if c.think is not None:
            payload["think"] = c.think
        out = self.transport(self.url, payload, {}, c.timeout_s)
        try:
            return out["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise LLMError(f"unexpected Ollama response: {str(out)[:200]}") from exc


class OpenAICompatibleClient(LLMClient):
    name = "openai_compatible"

    def __init__(self, cfg: LLMConfig, transport: Transport = http_post_json) -> None:
        if not cfg.api_base:
            raise LLMError("openai_compatible needs LLM_API_BASE (nothing is sent by default)")
        if not cfg.model:
            raise LLMError("no model configured: set LLM_MODEL")
        self.cfg, self.model, self.transport = cfg, cfg.model, transport
        self.url = cfg.api_base.rstrip("/") + "/chat/completions"
        if not is_local(self.url):
            print(f"[decision_support] fact sheets are sent to {urlparse(self.url).netloc} "
                  "(configured via LLM_API_BASE)", file=sys.stderr)  # fmt: skip

    def complete(self, messages):
        c = self.cfg
        payload: dict[str, Any] = {"model": c.model, "messages": messages,
                                   "temperature": c.temperature, "seed": c.seed}  # fmt: skip
        if c.json_mode:
            payload["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {c.api_key}"} if c.api_key else {}
        out = self.transport(self.url, payload, headers, c.timeout_s)
        try:
            return out["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"unexpected response: {str(out)[:200]}") from exc


def make_client(cfg: LLMConfig, transport: Transport = http_post_json) -> LLMClient | None:
    if cfg.provider == "template":
        return None
    if cfg.provider == "ollama":
        return OllamaClient(cfg, transport)
    if cfg.provider == "openai_compatible":
        return OpenAICompatibleClient(cfg, transport)
    raise ValueError(f"unknown provider {cfg.provider}")
