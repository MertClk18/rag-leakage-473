"""--base seçeneği: T1-R'nin saracağı tek agent'ı (ör. ekibin T0'ı) dışarıdan yükler.

Biçim:  <modül>:<ad>   ör. rag_leakage.topologies:ReferenceSingleAgent
        <dosya.py>:<ad> ör. ../ceng473-enes/t0.py:SingleAgent

<ad> bir sınıf ya da fabrika fonksiyonu olabilir. Şu anahtar kelime argümanlarından
imzasının kabul ettikleri verilir: llm, retriever, model, seed. Dönen nesne ortak
run() arayüzüne (RunnableTopology: name, seed, run(), models()) uymalıdır.
"""
from __future__ import annotations

import importlib
import importlib.util
import inspect
import sys
from pathlib import Path
from typing import Any

from rag_leakage.core.topology import RunnableTopology

DEFAULT_BASE = "rag_leakage.topologies:ReferenceSingleAgent"


def resolve(spec: str) -> Any:
    """'modül:ad' veya 'dosya.py:ad' -> nesne."""
    target, sep, attr = spec.rpartition(":")
    if not sep or not target or not attr:
        raise ValueError(f"--base '<modül>:<ad>' veya '<dosya.py>:<ad>' biçiminde olmalı: {spec!r}")
    if target.endswith(".py"):
        path = Path(target).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"--base dosyası bulunamadı: {path}")
        # Dosyanın yanındaki modüller (ör. fabrikanın import ettiği T0) bulunabilsin.
        if str(path.parent) not in sys.path:
            sys.path.insert(0, str(path.parent))
        mod_spec = importlib.util.spec_from_file_location(f"_base_{path.stem}", path)
        module = importlib.util.module_from_spec(mod_spec)
        mod_spec.loader.exec_module(module)
    else:
        module = importlib.import_module(target)
    try:
        return getattr(module, attr)
    except AttributeError:
        raise AttributeError(f"{target} içinde '{attr}' yok") from None


def build(factory: Any, **available: Any) -> RunnableTopology:
    """factory(**available'ın imzanın kabul ettiği kısmı) -> run() arayüzüne uyan nesne."""
    params = inspect.signature(factory).parameters
    if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()):
        kwargs = dict(available)
    else:
        kwargs = {k: v for k, v in available.items() if k in params}
    missing = [
        n for n, p in params.items()
        if p.default is inspect.Parameter.empty
        and p.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
        and n not in kwargs
    ]
    if missing:
        raise TypeError(
            f"{getattr(factory, '__name__', factory)} şu argümanları istiyor ama verilemiyor: {missing}. "
            f"Verilebilenler: {sorted(available)}. Bir fabrika fonksiyonu yazıp --base ile onu gösterin."
        )
    obj = factory(**kwargs)
    if not isinstance(obj, RunnableTopology):
        raise TypeError(f"{type(obj).__name__} run() arayüzüne uymuyor (name, seed, run(), models() gerekli)")
    return obj


def load_base(spec: str, **available: Any) -> RunnableTopology:
    return build(resolve(spec), **available)
