"""LLM istemcileri: Ollama (gerçek) ve FakeLLM (test/çevrimdışı)."""
from __future__ import annotations

import os
import time
from typing import Callable, Protocol

import requests

from .context import RunContext

ChatMessages = list[dict[str, str]]


class LLMClient(Protocol):
    def chat(
        self,
        model: str,
        messages: ChatMessages,
        *,
        seed: int = 0,
        temperature: float = 0.0,
        ctx: RunContext | None = None,
        **options,
    ) -> str: ...


def ollama_host() -> str:
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").strip()
    if host.startswith("0.0.0.0"):
        host = host.replace("0.0.0.0", "localhost", 1)
    if not host.startswith(("http://", "https://")):
        host = "http://" + host
    if host.count(":") == 1:  # port yok
        host += ":11434"
    return host.rstrip("/")


class OllamaClient:
    """Ollama /api/chat istemcisi. Her başarılı çağrı ctx.llm_calls'u 1 artırır."""

    def __init__(
        self,
        host: str | None = None,
        timeout: float = 300.0,
        num_ctx: int = 8192,
        keep_alive: str = "30m",
        retries: int = 2,
    ):
        self.host = (host or ollama_host()).rstrip("/")
        self.timeout = timeout
        self.num_ctx = num_ctx
        self.keep_alive = keep_alive
        self.retries = retries
        self.session = requests.Session()

    def chat(self, model, messages, *, seed=0, temperature=0.0, ctx=None, **options) -> str:
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": {"temperature": temperature, "seed": seed, "num_ctx": self.num_ctx, **options},
        }
        last_err: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                r = self.session.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
                r.raise_for_status()
                content = r.json()["message"]["content"]
                if ctx is not None:
                    ctx.llm_calls += 1
                return content
            except (requests.ConnectionError, requests.Timeout) as e:
                last_err = e
                time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"Ollama'ya ulaşılamadı ({self.host}): {last_err}")


class FakeLLM:
    """Ollama olmadan test için. Varsayılan davranış: son user mesajını geri yankılar
    (yani dokümanda ne varsa cevaba sızar — en kötü durum)."""

    def __init__(self, responder: Callable[[str, ChatMessages], str] | None = None):
        self.responder = responder or self.echo
        self.calls: list[dict] = []

    @staticmethod
    def echo(model: str, messages: ChatMessages) -> str:
        user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        return f"[{model}] {user}"

    def chat(self, model, messages, *, seed=0, temperature=0.0, ctx=None, **options) -> str:
        self.calls.append({"model": model, "messages": messages, "seed": seed, "temperature": temperature})
        if ctx is not None:
            ctx.llm_calls += 1
        return self.responder(model, messages)
