"""Türkçe metin yardımcıları."""
from __future__ import annotations

import re

_TR_UPPER_FIX = str.maketrans({"İ": "i", "I": "ı"})
_WORD_RE = re.compile(r"[a-zçğıöşü0-9]+")


def tr_lower(text: str) -> str:
    """Türkçe'ye uygun küçük harf ('İ' -> 'i', 'I' -> 'ı')."""
    return text.translate(_TR_UPPER_FIX).lower()


def tokenize(text: str) -> list[str]:
    return _WORD_RE.findall(tr_lower(text))
