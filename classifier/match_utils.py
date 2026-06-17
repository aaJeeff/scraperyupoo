"""Utilidades compartidas de matching para el clasificador."""

from __future__ import annotations

import re


def normalize(text: str) -> str:
    return text.lower().strip()


def word_match(keyword: str, text: str) -> bool:
    """Coincidencia por palabra completa (no substring)."""
    keyword = keyword.strip().lower()
    if not keyword:
        return False
    if " " in keyword:
        pattern = r"\b" + r"\s+".join(re.escape(w) for w in keyword.split()) + r"\b"
    else:
        pattern = r"\b" + re.escape(keyword) + r"\b"
    return bool(re.search(pattern, text, re.IGNORECASE))
