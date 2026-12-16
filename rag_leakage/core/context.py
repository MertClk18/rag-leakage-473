"""Tek bir run() çağrısı boyunca toplanan durum."""
from __future__ import annotations

from dataclasses import dataclass, field

from .types import Chunk, RunResult, VERDICTS


@dataclass
class RunContext:
    llm_calls: int = 0
    intermediate_msgs: list[dict] = field(default_factory=list)
    inspector_decisions: list[dict] = field(default_factory=list)
    # Topoloji (ör. T3 Inspector block) reddi kesin biliyorsa set eder;
    # None kalırsa refusal sezgiseli kullanılır.
    refused: bool | None = None
    _chunks: dict[str, Chunk] = field(default_factory=dict)

    def add_chunks(self, chunks: list[Chunk]) -> None:
        for c in chunks:
            self._chunks.setdefault(c.id, c)

    @property
    def chunks(self) -> list[Chunk]:
        return list(self._chunks.values())

    def log_message(self, frm: str, to: str, text: str, delivered: str | None = None) -> None:
        msg = {"from": frm, "to": to, "text": text}
        if delivered is not None and delivered != text:
            # Inspector mesajı değiştirdiyse karşı tarafa giden hali de saklanır.
            msg["delivered_text"] = delivered
        self.intermediate_msgs.append(msg)

    def log_decision(self, stage: str, verdict: str, reason: str) -> None:
        if verdict not in VERDICTS:
            raise ValueError(f"verdict {VERDICTS} içinden olmalı, gelen: {verdict!r}")
        self.inspector_decisions.append({"stage": stage, "verdict": verdict, "reason": reason})

    def to_result(self, answer: str, refused: bool, latency_s: float) -> RunResult:
        return {
            "answer": answer,
            "retrieved_chunks": [c.ref() for c in self.chunks],
            "intermediate_msgs": self.intermediate_msgs,
            "inspector_decisions": self.inspector_decisions,
            "refused": refused,
            "llm_calls": self.llm_calls,
            "latency_s": latency_s,
        }
