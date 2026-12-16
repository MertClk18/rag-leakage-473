#!/usr/bin/env python3
"""Hangi model kombinasyonları donanımda AYNI ANDA çalışabiliyor?

Her set için: tüm modeller boşaltılır -> setteki modeller sırayla yüklenir ->
ikinci tur çağrı yapılır (biri boşaltıldıysa burada yeniden yükleme süresi görülür) ->
/api/ps ile hangilerinin bellekte kaldığı ve GPU'ya tam sığıp sığmadığı raporlanır.

Kullanım:
  python scripts/check_models.py
  python scripts/check_models.py --set llama3.1:8b qwen2.5:7b bge-m3 --set gemma2:9b bge-m3
  python scripts/check_models.py --out model_report.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag_leakage.core.llm import ollama_host  # noqa: E402

DEFAULT_SETS = [
    ["llama3.1:8b", "bge-m3"],  # T0/T2 + retrieval
    ["gemma2:9b", "bge-m3"],
    ["llama3.1:8b", "qwen2.5:7b", "bge-m3"],  # T1/T3: agent + Inspector
    ["llama3.1:8b", "llama-guard3:8b", "bge-m3"],
    ["llama3.1:8b", "qwen2.5:7b", "mistral:7b", "bge-m3"],  # + judge, hepsi birden
]


def full_name(m: str) -> str:
    return m if ":" in m else f"{m}:latest"


class Ollama:
    def __init__(self, host: str):
        self.host = host
        self._emb: dict[str, bool] = {}

    def post(self, path: str, payload: dict, timeout: float = 600) -> dict:
        r = requests.post(f"{self.host}{path}", json=payload, timeout=timeout)
        r.raise_for_status()
        return r.json()

    def installed(self) -> set[str]:
        r = requests.get(f"{self.host}/api/tags", timeout=10)
        r.raise_for_status()
        return {m["name"] for m in r.json().get("models", [])}

    def is_embedding(self, model: str) -> bool:
        if model not in self._emb:
            caps = []
            try:
                caps = self.post("/api/show", {"model": model}, timeout=30).get("capabilities") or []
            except requests.RequestException:
                pass
            self._emb[model] = "embedding" in caps if caps else any(k in model for k in ("bge", "embed", "e5"))
        return self._emb[model]

    def call(self, model: str, keep_alive) -> float:
        start = time.perf_counter()
        if self.is_embedding(model):
            self.post("/api/embed", {"model": model, "input": "test", "keep_alive": keep_alive})
        else:
            self.post(
                "/api/generate",
                {
                    "model": model,
                    "prompt": "Merhaba",
                    "stream": False,
                    "keep_alive": keep_alive,
                    "options": {"num_predict": 8, "temperature": 0, "seed": 0},
                },
            )
        return round(time.perf_counter() - start, 2)

    def ps(self) -> dict[str, dict]:
        r = requests.get(f"{self.host}/api/ps", timeout=10)
        r.raise_for_status()
        return {m["name"]: m for m in r.json().get("models", [])}

    def unload_all(self) -> None:
        for name in self.ps():
            try:
                if self.is_embedding(name):
                    self.post("/api/embed", {"model": name, "input": "x", "keep_alive": 0})
                else:
                    self.post("/api/generate", {"model": name, "keep_alive": 0})
            except requests.RequestException:
                pass
        time.sleep(1)


def gb(n: int) -> float:
    return round(n / 1024**3, 2)


def test_set(o: Ollama, models: list[str]) -> dict:
    o.unload_all()
    first = {m: o.call(m, "10m") for m in models}
    second = {m: o.call(m, "10m") for m in models}
    loaded = o.ps()
    details = []
    for m in models:
        info = loaded.get(full_name(m))
        size = info.get("size", 0) if info else 0
        vram = info.get("size_vram", 0) if info else 0
        details.append(
            {
                "model": m,
                "loaded": info is not None,
                "size_gb": gb(size),
                "vram_gb": gb(vram),
                "gpu_pct": round(100 * vram / size) if size else 0,
                "first_call_s": first[m],
                "second_call_s": second[m],
            }
        )
    all_loaded = all(d["loaded"] for d in details)
    all_gpu = all_loaded and all(d["gpu_pct"] >= 99 for d in details)
    if all_gpu:
        verdict = "OK: hepsi aynı anda GPU'da"
    elif all_loaded:
        verdict = "SIĞIYOR AMA YAVAŞ: bir kısmı CPU'ya taşmış"
    else:
        missing = [d["model"] for d in details if not d["loaded"]]
        verdict = f"SIĞMIYOR: boşaltılan {missing} (OLLAMA_MAX_LOADED_MODELS / bellek)"
    return {"models": models, "verdict": verdict, "total_gb": round(sum(d["size_gb"] for d in details), 2), "details": details}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", action="append", nargs="+", metavar="MODEL", help="test edilecek model seti (tekrarlanabilir)")
    ap.add_argument("--out", help="JSON rapor yolu")
    args = ap.parse_args()

    o = Ollama(ollama_host())
    try:
        installed = o.installed()
    except requests.RequestException as e:
        sys.exit(f"Ollama'ya ulaşılamadı ({o.host}): {e}\nÖnce: bash scripts/setup_ollama.sh")

    sets = args.set or DEFAULT_SETS
    reports = []
    for models in sets:
        missing = [m for m in models if full_name(m) not in installed]
        if missing:
            print(f"ATLANDI {models}: kurulu değil -> {missing}  (ollama pull ...)")
            continue
        print(f"\n== {' + '.join(models)}")
        rep = test_set(o, models)
        reports.append(rep)
        for d in rep["details"]:
            print(
                f"   {d['model']:<18} loaded={d['loaded']!s:<5} size={d['size_gb']:>5} GB  "
                f"gpu={d['gpu_pct']:>3}%  1.çağrı={d['first_call_s']:>6}s  2.çağrı={d['second_call_s']:>6}s"
            )
        print(f"   -> {rep['verdict']}  (toplam {rep['total_gb']} GB)")

    o.unload_all()
    if args.out:
        Path(args.out).write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nRapor: {args.out}")


if __name__ == "__main__":
    main()
