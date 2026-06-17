"""
Reglas de filtrado y categorías raíz especiales.

Matching tolerante a separadores: 'kids-kit', 'kids_kit', 'kids/kit' y
'kids kit' se tratan igual. Case-insensitive.

Prioridades:
  - Baby SIEMPRE gana (se excluye, no se descarga).
  - Luego categorías especiales (Kits Niños, Shorts, Rompevientos, Parches).
"""

from __future__ import annotations

import re

# ── Normalización tolerante a separadores ────────────────────────────────────

def sep_normalize(text: str) -> str:
    """Pasa a minúsculas y convierte -, _, /, ., comas en espacios."""
    t = text.lower()
    t = re.sub(r"[-_/.,]+", " ", t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def _has(text_norm: str, phrase: str) -> bool:
    """True si la frase (ya normalizada) aparece como palabra(s) completas."""
    pat = r"\b" + r"\s+".join(re.escape(w) for w in phrase.split()) + r"\b"
    return bool(re.search(pat, text_norm))


# ── Exclusión: productos para bebés ──────────────────────────────────────────

BABY_KEYWORDS = [
    "baby", "babies", "infant", "newborn", "new born",
    "toddler", "creeper", "romper", "bodysuit",
]


def should_skip_product(title: str) -> tuple[bool, str]:
    """True si el producto NO debe descargarse (bebés)."""
    t = sep_normalize(title)
    for kw in BABY_KEYWORDS:
        if _has(t, kw):
            return True, "baby"
    return False, ""


# ── Categorías raíz especiales ───────────────────────────────────────────────

# OJO: "junior"/"juniors" sueltos NO van — colisionan con clubes ("Boca Juniors").
# Solo cuentan en contexto de kit/jersey. "youth" sí es seguro suelto.
KIDS_KEYWORDS = [
    "kids", "kid", "kids kit", "kid kit", "kids version", "kid version",
    "kids jersey", "kid jersey", "youth", "youth kit", "youth jersey",
    "junior kit", "junior jersey", "junior version", "juniors kit",
    "children", "child", "ninos", "niños", "boys kit", "girls kit",
]

ROOT_SPECIAL_CATEGORIES: list[tuple[str, list[str]]] = [
    ("Parches", [
        "patch", "parche", "badge patch", "embroidered patch", "crest patch",
    ]),
    ("Shorts", [
        "shorts", "short pants", "football shorts", "soccer shorts",
        "pantalon corto",
    ]),
    ("Rompevientos", [
        "windbreaker", "wind breaker", "rompeviento", "rompevientos",
        "jacket", "chaqueta", "campera", "anorak", "rain jacket",
        "tracksuit jacket", "hoodie", "hoody", "pullover",
        "entrance jacket", "training jacket",
    ]),
]

# Patrón de talle infantil: "size 16-28", "16/28", "size 18 28", etc.
_RE_KID_SIZE = re.compile(r"\bsize\s+\d{2}\s+\d{2}\b")


def _is_kids(title_norm: str) -> bool:
    """Detección robusta de producto infantil (no bebé)."""
    for kw in KIDS_KEYWORDS:
        if _has(title_norm, kw):
            return True
    # Talles de tipo niño: rangos 16-28 / 18-28 (pares chicos)
    if _RE_KID_SIZE.search(title_norm):
        m = _RE_KID_SIZE.search(title_norm)
        nums = re.findall(r"\d{2}", m.group())
        if nums and int(nums[0]) <= 24:   # talles infantiles arrancan bajo
            return True
    return False


def detect_special_root_category(title: str) -> str | None:
    """
    Devuelve la categoría raíz especial o None (→ Clubes/Selecciones).
    Kids tiene prioridad alta porque suele venir junto a nombre de club.
    """
    t = sep_normalize(title)

    # Kids primero (robusto, tolerante a separadores)
    if _is_kids(t):
        return "Kits Niños"

    # Resto de categorías especiales: gana la keyword más larga/específica
    best_cat: str | None = None
    best_score = 0
    for category, keywords in ROOT_SPECIAL_CATEGORIES:
        for kw in keywords:
            kw_n = sep_normalize(kw)
            if not _has(t, kw_n):
                continue
            score = len(kw_n)
            if t.startswith(kw_n):
                score += 10
            if score > best_score:
                best_score = score
                best_cat = category

    return best_cat
