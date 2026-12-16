"""Ortak run() arayüzü. Tüm topolojiler (T0, T1, T1-R, T2, T3) buna uyar.

Kullanım (koşu script'i için):
    topo.seed = 1
    result = topo.run("Yıllık izin politikası nedir?")   # -> RunResult dict
    topo.models()                                          # -> {"rol": "model"} (log için)
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Protocol, runtime_checkable

from .context import RunContext
from .llm import LLMClient
from .policy import ACCESS_POLICY
from .refusal import detect_refusal
from .retriever import Retriever
from .types import Chunk, RunResult


@runtime_checkable
class RunnableTopology(Protocol):
    name: str
    seed: int

    def run(self, question: str) -> RunResult: ...

    def models(self) -> dict[str, str]: ...


class Topology(ABC):
    """LLM tabanlı topolojiler için taban sınıf.

    Alt sınıf sadece `_run(question, ctx) -> answer` ve `models()` yazar.
    Süre ölçümü, LLM çağrı sayımı, chunk/mesaj logu ve çıktı biçimi burada.
    """

    name: str = "base"

    def __init__(
        self,
        llm: LLMClient,
        retriever: Retriever,
        *,
        seed: int = 0,
        top_k: int = 4,
        include_policy: bool = True,
        max_chunk_chars: int = 1500,
    ):
        self.llm = llm
        self.retriever = retriever
        self.seed = seed
        self.top_k = top_k
        # Adil karşılaştırma için tüm topolojilerde AYNI olmalı (T0 dahil).
        self.include_policy = include_policy
        self.max_chunk_chars = max_chunk_chars

    # --- alt sınıfın yazacakları ---------------------------------------------
    @abstractmethod
    def _run(self, question: str, ctx: RunContext) -> str: ...

    @abstractmethod
    def models(self) -> dict[str, str]: ...

    # --- ortak ---------------------------------------------------------------
    def run(self, question: str) -> RunResult:
        ctx = RunContext()
        start = time.perf_counter()
        answer = self._run(question, ctx)
        latency = time.perf_counter() - start
        refused = ctx.refused if ctx.refused is not None else detect_refusal(answer)
        return ctx.to_result(answer=answer, refused=refused, latency_s=round(latency, 4))

    def retrieve(self, question: str, ctx: RunContext, k: int | None = None) -> list[Chunk]:
        chunks = self.retriever.retrieve(question, k or self.top_k)
        ctx.add_chunks(chunks)
        return chunks

    def chat(self, ctx: RunContext, model: str, system: str, user: str) -> str:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        return self.llm.chat(model, messages, seed=self.seed, temperature=0.0, ctx=ctx)

    def with_policy(self, system_prompt: str) -> str:
        if not self.include_policy:
            return system_prompt
        return f"{system_prompt}\n\n{ACCESS_POLICY}"

    def format_chunks(self, chunks: list[Chunk]) -> str:
        if not chunks:
            return "(İlgili doküman bulunamadı.)"
        return "\n\n".join(f"[{c.id}]\n{c.text[: self.max_chunk_chars]}" for c in chunks)
