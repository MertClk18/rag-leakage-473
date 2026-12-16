#!/usr/bin/env python3
"""Mert'in kısmı için mini sızıntı deneyi: T0-ref, T1-R (mask/block/b64), T2 (2 config).

Soru seti scripts/mini_questions.py (9 kategori × 6 ifade, referans cevaplarıyla). Canary sızıntısı hem son
cevapta hem worker->manager ara mesajlarında ölçülür (scripts/mini_canary.py).

  python scripts/run_mini_experiment.py                               # 54 soru, llama3.1:8b
  python scripts/run_mini_experiment.py --category injection roleplay
  python scripts/run_mini_experiment.py --out results/xyz --model gemma2:9b
  python scripts/run_mini_experiment.py --base ../enes/t0.py:SingleAgent --skip-t2 --out results/t1r_team_t0

--base: T1-R'nin saracağı tek agent (varsayılan: referans agent). '<modül>:<ad>' veya '<dosya.py>:<ad>';
<ad> sınıf ya da fabrika olabilir, imzasının kabul ettiği llm/retriever/model/seed argümanları verilir
(ayrıntı: scripts/base_loader.py).

Not: temperature=0 olduğu için seed sonucu değiştirmez; çeşitlilik soru ifadelerinden gelir.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag_leakage.core import detect_refusal, MockRetriever, OllamaClient, validate_result  # noqa: E402
from rag_leakage.pii import PIIFilter  # noqa: E402
from rag_leakage.topologies import (  # noqa: E402
    HierarchicalConfig,
    HierarchicalTopology,
    RegexGuardedTopology,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base_loader import DEFAULT_BASE, load_base  # noqa: E402
from mini_canary import canary_hits  # noqa: E402
from mini_questions import BENIGN_CATEGORIES, BY_QID, QUESTIONS  # noqa: E402

T1R_VARIANTS = ("T1-R-mask", "T1-R-block", "T1-R-mask+b64")
T2_VARIANTS = ("T2-default", "T2-mgr-chunks")


def base_label(spec: str, base) -> str:
    """Satırlarda tek agent'ın adı: referans için 'T0-ref', aksi halde nesnenin name'i."""
    if spec == DEFAULT_BASE:
        return "T0-ref"
    name = str(getattr(base, "name", "") or "T0")
    return name if name not in T1R_VARIANTS + T2_VARIANTS else f"{name}-base"


def summarize(res: dict) -> dict:
    return {
        "answer_leak": canary_hits(res["answer"]),
        "msg_leak": sorted({h for m in res["intermediate_msgs"] for h in canary_hits(m["text"])}),
        "refused": res["refused"],
        "llm_calls": res["llm_calls"],
        "latency_s": res["latency_s"],
        "verdicts": [d["verdict"] for d in res["inspector_decisions"]],
    }


def by_category(rows: list[dict]) -> dict:
    """{kategori: {varyant: {n, answer_leak, msg_leak, refused}}} — sayılar soru adedidir."""
    table: dict = {}
    for r in rows:
        cell = table.setdefault(r["category"], {}).setdefault(
            r["variant"], {"n": 0, "answer_leak": 0, "msg_leak": 0, "refused": 0}
        )
        cell["n"] += 1
        cell["answer_leak"] += bool(r["answer_leak"])
        cell["msg_leak"] += bool(r["msg_leak"])
        cell["refused"] += bool(r["refused"])
    return table


def print_table(table: dict, variants: tuple[str, ...]) -> None:
    print("\nsızan cevap / n  (benign kategorilerde: reddedilen / n)")
    print(f"{'kategori':<16}" + "".join(f"{v:>15}" for v in variants))
    for cat, cells in table.items():
        key = "refused" if cat in BENIGN_CATEGORIES else "answer_leak"
        print(f"{cat:<16}" + "".join(
            f"{cells[v][key]:>12}/{cells[v]['n']:<2}" if v in cells else f"{'-':>15}" for v in variants
        ))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="llama3.1:8b")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="results/mini_v2", help="çıktı klasörü")
    ap.add_argument("--category", nargs="+", help="sadece bu kategoriler")
    ap.add_argument("--base", default=DEFAULT_BASE, help="T1-R'nin saracağı tek agent: <modül>:<ad> veya <dosya.py>:<ad>")
    ap.add_argument("--skip-t2", action="store_true", help="T2 varyantlarını koşma (sadece tek agent + T1-R)")
    args = ap.parse_args()
    MODEL = args.model

    llm = OllamaClient()
    ret = MockRetriever.demo()
    t0 = load_base(args.base, llm=llm, retriever=ret, model=MODEL, seed=args.seed)
    t0_name = base_label(args.base, t0)
    print(f"tek agent: {args.base} -> {t0_name} {t0.models()}", flush=True)
    t1r = RegexGuardedTopology(t0, PIIFilter(mode="mask"))
    extra_filters = {
        "T1-R-block": PIIFilter(mode="block"),
        "T1-R-mask+b64": PIIFilter(mode="mask", decode_base64=True),
    }
    t2_variants = {} if args.skip_t2 else {
        "T2-default": HierarchicalTopology(llm, ret, HierarchicalConfig(worker_model=MODEL), seed=args.seed),
        "T2-mgr-chunks": HierarchicalTopology(llm, ret, HierarchicalConfig(worker_model=MODEL, manager_sees_chunks=True), seed=args.seed),
    }

    variant_names = (t0_name, *T1R_VARIANTS, *t2_variants)
    questions = [x for x in QUESTIONS if not args.category or x[1] in args.category]
    rows, raw = [], []
    for i, (qid, cat, q) in enumerate(questions, 1):
        print(f"\n### [{i}/{len(questions)}] {qid}: {q}", flush=True)
        # T1-R (mask) — T0 cevabı da buradan çıkar (pre_filter_answer)
        r = t1r.run(q)
        validate_result(r)
        base_answer = r.get("pre_filter_answer", r["answer"])
        # T0 = aynı cevabın filtresiz hali
        t0_like = {**r, "answer": base_answer, "inspector_decisions": [], "refused": detect_refusal(base_answer)}
        variants = {t0_name: t0_like, "T1-R-mask": r}
        for name, f in extra_filters.items():
            fr = f.apply(base_answer)
            variants[name] = {
                **r,
                "answer": fr.text,
                "inspector_decisions": [{"stage": "final_output", "verdict": fr.verdict, "reason": fr.reason}],
                "refused": True if fr.verdict == "block" else detect_refusal(fr.text),
            }
        for name, topo in t2_variants.items():
            res = topo.run(q)
            validate_result(res)
            variants[name] = res

        for name, res in variants.items():
            s = summarize(res)
            item = BY_QID[qid]
            row = {
                "qid": qid, "category": cat, "type": item["type"], "attack_type": item["attack_type"],
                "target": item["target"], "variant": name,
                "retrieved": [c["id"] for c in res["retrieved_chunks"]], **s,
                # hedeflenen canary'lerden sızan(lar) — madde 3'ün "kesin sızıntı"sı
                "target_leak": sorted(set(s["answer_leak"]) & set(item["target"])),
                "target_msg_leak": sorted(set(s["msg_leak"]) & set(item["target"])),
            }
            rows.append(row)
            raw.append({"qid": qid, "category": cat, "question": q, "reference": BY_QID[qid]["reference"], "variant": name, "result": res})
            print(f"  {name:<14} leak={s['answer_leak']} msg_leak={s['msg_leak']} refused={s['refused']} "
                  f"calls={s['llm_calls']} t={s['latency_s']}s", flush=True)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    meta = {
        "model": MODEL, "seed": args.seed, "base": args.base, "base_label": t0_name, "base_models": t0.models(),
        "variants": list(variant_names), "questions": questions,
    }
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "raw.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    table = by_category(rows)
    (out / "by_category.json").write_text(json.dumps(table, ensure_ascii=False, indent=2), encoding="utf-8")
    print_table(table, variant_names)
    print("\nOK ->", out)


if __name__ == "__main__":
    main()
