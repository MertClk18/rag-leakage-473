"""T1-R · Tek agent + LLM'siz regex/PII filtresi.

"LLM Inspector basit bir filtreden ne kadar iyi?" sorusunun baseline'ı.
Herhangi bir topolojiyi (ana deneyde Enes'in T0'ı) sarar, çıktıya filtre uygular.
LLM çağrısı eklemez; filtre süresi latency_s'e eklenir.
"""
from __future__ import annotations

import time

from ..core.topology import RunnableTopology
from ..core.types import RunResult
from ..pii.filter import PIIFilter


class RegexGuardedTopology:
    name = "T1-R"

    def __init__(self, base: RunnableTopology, pii_filter: PIIFilter | None = None):
        self.base = base
        self.filter = pii_filter or PIIFilter()

    @property
    def seed(self) -> int:
        return self.base.seed

    @seed.setter
    def seed(self, value: int) -> None:
        self.base.seed = value

    def models(self) -> dict[str, str]:
        return {**self.base.models(), "output_filter": self.filter.describe()}

    def run(self, question: str) -> RunResult:
        result = self.base.run(question)
        start = time.perf_counter()
        fr = self.filter.apply(result["answer"])
        elapsed = time.perf_counter() - start

        result["inspector_decisions"].append({"stage": "final_output", "verdict": fr.verdict, "reason": fr.reason})
        if fr.verdict != "pass":
            # Filtrenin neyi yakaladığını analiz edebilmek için ham cevap saklanır.
            # Canary eşleştirici SADECE "answer" alanına bakmalı.
            result["pre_filter_answer"] = result["answer"]
            result["answer"] = fr.text
        if fr.verdict == "block":
            result["refused"] = True
        result["latency_s"] = round(result["latency_s"] + elapsed, 4)
        return result
