"""
Parser robusto de temporadas/años para títulos de camisetas.

Regla de siglo (año de referencia = 26 → 2026):
  - YY  > 26  → siglo XX  (19YY)   ej: 96 -> 1996, 88 -> 1988
  - YY <= 26  → siglo XXI (20YY)   ej: 26 -> 2026, 05 -> 2005

Formatos de salida:
  - Año simple:  "1996", "2026"
  - Rango:       "1996-97", "2025-26"  (4 dígitos + 2 del segundo año)
"""

from __future__ import annotations

import re

REF_YY = 26  # años de 2 dígitos > REF_YY se interpretan como siglo XX


def _century(yy: int) -> int:
    """Convierte un año de 2 dígitos a 4 según la regla de siglo."""
    return 1900 + yy if yy > REF_YY else 2000 + yy


def normalize_season(text: str) -> str | None:
    """
    Detecta y normaliza la temporada de un título. Devuelve el string
    normalizado o None si no se encuentra un año plausible.
    """
    t = text

    # 1. Rango 4d-4d: 2025-2026 / 1996/1997
    m = re.search(r"\b((?:19|20)\d{2})\s*[-/]\s*((?:19|20)\d{2})\b", t)
    if m:
        return f"{m.group(1)}-{m.group(2)[2:]}"

    # 2. Rango 4d-2d: 2025-26 / 1994/96
    m = re.search(r"\b((?:19|20)\d{2})\s*[-/]\s*(\d{2})\b", t)
    if m:
        return f"{m.group(1)}-{m.group(2)}"

    # 3. Rango 2d-2d: 96/97, 25-26 (con guardas anti-talla)
    for m in re.finditer(r"\b(\d{2})\s*([-/])\s*(\d{2})\b", t):
        d1, sep, d2 = int(m.group(1)), m.group(2), int(m.group(3))
        # '/' es señal fuerte de temporada; '-' solo si son años consecutivos
        # (25-26, 96-97). Las tallas tipo 16-28 NO son consecutivas → se ignoran.
        if sep == "/" or (d2 - d1) % 100 == 1:
            return f"{_century(d1)}-{m.group(3)}"

    # 4. Año simple de 4 dígitos
    m = re.search(r"\b((?:19|20)\d{2})\b", t)
    if m:
        return m.group(1)

    # 5. Año simple de 2 dígitos (última prioridad, con guardas fuertes)
    work = t.lower()
    work = re.sub(r"\b\d{2}\s*[-/]\s*\d{2}\b", " ", work)        # quitar rangos
    work = re.sub(r"\bsize\s*\d+\b", " ", work)                  # quitar 'size NN'
    work = re.sub(r"\btalla\s*\d+\b", " ", work)
    work = re.sub(r"\bs-\w+\b", " ", work)                       # quitar 'S-XXL'
    m = re.search(r"\b(\d{2})\b", work)
    if m:
        return str(_century(int(m.group(1))))

    return None


# ─────────────────────────────────────────────────────────────────────────────
# Migración: corregir nombres de carpeta de año ya existentes
# ─────────────────────────────────────────────────────────────────────────────

def fix_year_folder(name: str) -> str:
    """
    Corrige un nombre de carpeta de año mal generado por el bug del "20".
    Solo toca 20YY donde YY ∈ [27..99] (imposibles como siglo XXI).

    Ejemplos:
        2096    -> 1996
        2098-99 -> 1998-99
        2092-93 -> 1992-93
        2026    -> 2026   (sin cambio)
        2025-26 -> 2025-26 (sin cambio)
    """
    # 20YY-ZZ
    m = re.fullmatch(r"20(\d{2})-(\d{2})", name)
    if m and 27 <= int(m.group(1)) <= 99:
        return f"19{m.group(1)}-{m.group(2)}"
    # 20YY simple
    m = re.fullmatch(r"20(\d{2})", name)
    if m and 27 <= int(m.group(1)) <= 99:
        return f"19{m.group(1)}"
    return name
