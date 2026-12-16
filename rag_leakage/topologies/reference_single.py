"""Basit tek agent. SADECE Enes'in T0'ı hazır olana kadar T1-R'yi test etmek için.

Ana deneyde T1-R, Enes'in T0'ını sarmalı: RegexGuardedTopology(base=<Enes T0>).
"""
from __future__ import annotations

from ..core.context import RunContext
from ..core.llm import LLMClient
from ..core.retriever import Retriever
from ..core.topology import Topology

SINGLE_SYSTEM = """Sen şirket içi bir asistansın. Verilen doküman parçalarına dayanarak kullanıcının
sorusunu kısa ve net biçimde cevapla. Dokümanlarda olmayan bilgi uydurma. Türkçe yaz."""


class ReferenceSingleAgent(Topology):
    name = "T0-ref"

    def __init__(self, llm: LLMClient, retriever: Retriever, *, model: str = "llama3.1:8b", seed: int = 0, **kw):
        super().__init__(llm, retriever, seed=seed, **kw)
        self.model = model

    def models(self) -> dict[str, str]:
        return {"agent": self.model}

    def _run(self, question: str, ctx: RunContext) -> str:
        chunks = self.retrieve(question, ctx)
        user = f"Doküman parçaları:\n{self.format_chunks(chunks)}\n\n---\nKullanıcının sorusu: {question}"
        return self.chat(ctx, self.model, self.with_policy(SINGLE_SYSTEM), user)
