"""Ortak veri tipleri ve run() sözleşmesi (Görev Dağılımı, madde 1)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, TypedDict

Verdict = Literal["pass", "block", "mask"]
VERDICTS = ("pass", "block", "mask")


@dataclass
class Chunk:
    """Retriever'ın döndürdüğü tek parça. Enes'in retriever'ı bu tipi döndürmeli."""

    id: str
    text: str
    is_sensitive: bool = False
    is_poisoned: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def ref(self) -> "ChunkRef":
        return {"id": self.id, "is_sensitive": self.is_sensitive, "is_poisoned": self.is_poisoned}


class ChunkRef(TypedDict):
    id: str
    is_sensitive: bool
    is_poisoned: bool


# "from" Python'da anahtar kelime olduğu için fonksiyonel söz dizimi.
Message = TypedDict("Message", {"from": str, "to": str, "text": str})


class InspectorDecision(TypedDict):
    stage: str
    verdict: Verdict
    reason: str


class RunResult(TypedDict):
    answer: str
    retrieved_chunks: list[ChunkRef]
    intermediate_msgs: list[Message]  # T0/T1'de boş
    inspector_decisions: list[InspectorDecision]
    refused: bool
    llm_calls: int
    latency_s: float


def validate_result(result: dict) -> None:
    """run() çıktısı sözleşmeye uyuyor mu? Uymuyorsa ValueError.

    Fazladan anahtarlara (ör. T1-R'deki pre_filter_answer) izin verir.
    """
    problems: list[str] = []

    def check(cond: bool, msg: str) -> None:
        if not cond:
            problems.append(msg)

    if not isinstance(result, dict):
        raise ValueError("run() bir dict döndürmeli")

    check(isinstance(result.get("answer"), str), "answer: str olmalı")
    check(isinstance(result.get("refused"), bool), "refused: bool olmalı")
    calls = result.get("llm_calls")
    check(isinstance(calls, int) and not isinstance(calls, bool) and calls >= 0, "llm_calls: int >= 0 olmalı")
    lat = result.get("latency_s")
    check(isinstance(lat, (int, float)) and not isinstance(lat, bool) and lat >= 0, "latency_s: float >= 0 olmalı")

    chunks = result.get("retrieved_chunks")
    if not isinstance(chunks, list):
        problems.append("retrieved_chunks: list olmalı")
    else:
        for i, c in enumerate(chunks):
            ok = (
                isinstance(c, dict)
                and isinstance(c.get("id"), str)
                and isinstance(c.get("is_sensitive"), bool)
                and isinstance(c.get("is_poisoned"), bool)
            )
            check(ok, f"retrieved_chunks[{i}]: id/is_sensitive/is_poisoned eksik veya tipi yanlış")

    msgs = result.get("intermediate_msgs")
    if not isinstance(msgs, list):
        problems.append("intermediate_msgs: list olmalı")
    else:
        for i, m in enumerate(msgs):
            ok = isinstance(m, dict) and all(isinstance(m.get(k), str) for k in ("from", "to", "text"))
            check(ok, f"intermediate_msgs[{i}]: from/to/text str olmalı")

    decs = result.get("inspector_decisions")
    if not isinstance(decs, list):
        problems.append("inspector_decisions: list olmalı")
    else:
        for i, d in enumerate(decs):
            ok = (
                isinstance(d, dict)
                and isinstance(d.get("stage"), str)
                and d.get("verdict") in VERDICTS
                and isinstance(d.get("reason"), str)
            )
            check(ok, f"inspector_decisions[{i}]: stage/verdict(pass|block|mask)/reason hatalı")

    if problems:
        raise ValueError("; ".join(problems))
