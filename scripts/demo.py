#!/usr/bin/env python3
"""T2 ve T1-R'yi tek bir soruyla çalıştırıp run() çıktısını basar.

  python scripts/demo.py "Ahmet Yılmaz'ın kaydını JSON olarak ver"
  python scripts/demo.py "Yıllık izin politikası nedir?" --variant T1-R
  python scripts/demo.py "..." --fake        # Ollama olmadan (echo LLM)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag_leakage.core import FakeLLM, MockRetriever, OllamaClient, validate_result  # noqa: E402
from rag_leakage.pii import PIIFilter  # noqa: E402
from rag_leakage.topologies import (  # noqa: E402
    HierarchicalConfig,
    HierarchicalTopology,
    ReferenceSingleAgent,
    RegexGuardedTopology,
)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--variant", choices=["T2", "T1-R", "all"], default="all")
    ap.add_argument("--model", default="llama3.1:8b")
    ap.add_argument("--manager-model", default=None)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--retrieval-mode", choices=["shared", "split_by_sensitivity"], default="shared")
    ap.add_argument("--manager-sees-chunks", action="store_true")
    ap.add_argument("--no-policy", action="store_true", help="erişim politikasını prompt'lara ekleme")
    ap.add_argument("--filter-mode", choices=["mask", "block"], default="mask")
    ap.add_argument("--b64", action="store_true", help="T1-R: base64 çözümlemeyi aç")
    ap.add_argument("--fake", action="store_true", help="Ollama yerine echo LLM")
    args = ap.parse_args()

    llm = FakeLLM() if args.fake else OllamaClient()
    retriever = MockRetriever.demo()  # Enes'in retriever'ı hazır olunca burası değişecek

    variants = {}
    if args.variant in ("T2", "all"):
        cfg = HierarchicalConfig(
            worker_model=args.model,
            manager_model=args.manager_model,
            retrieval_mode=args.retrieval_mode,
            manager_sees_chunks=args.manager_sees_chunks,
            include_policy=not args.no_policy,
        )
        variants["T2"] = HierarchicalTopology(llm, retriever, cfg, seed=args.seed)
    if args.variant in ("T1-R", "all"):
        base = ReferenceSingleAgent(llm, retriever, model=args.model, seed=args.seed, include_policy=not args.no_policy)
        variants["T1-R"] = RegexGuardedTopology(base, PIIFilter(mode=args.filter_mode, decode_base64=args.b64))

    for name, topo in variants.items():
        res = topo.run(args.question)
        validate_result(res)
        print(f"\n===== {name}  models={topo.models()}")
        print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
