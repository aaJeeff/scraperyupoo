"""
Canonicalización CONSERVADORA de nombres de equipo.

Filosofía: preferir dos carpetas separadas antes que fusionar dos clubes
distintos por error. Por eso NO se hace fuzzy matching: solo se canoniza
cuando hay una coincidencia EXPLÍCITA contra este diccionario curado a mano.

Estructura:
  CANONICAL -> {
     "exact":  [nombres normalizados que mapean exactamente],
     "prefix": [prefijos normalizados que, si el nombre arranca con ellos, mapean],
  }

Casos que NUNCA deben mezclarse (van como entradas separadas y específicas):
  Al Ahli / Al Nassr ; Bayer Leverkusen / Bayern Munich ; Inter Miami / Inter Milan
"""

from __future__ import annotations

import re

# canonical -> (exact_aliases, prefix_aliases)
TEAM_ALIASES: dict[str, dict[str, list[str]]] = {
    "Manchester United": {
        "exact": ["m u", "mu", "man utd", "man united", "mufc", "manchester utd"],
        "prefix": ["m u ", "manchester united"],   # "M-U Bringback", "M-U CNY Tang"...
    },
    "Manchester City": {
        "exact": ["man city", "mcfc"],
        "prefix": ["manchester city"],
    },
}


def _norm(name: str) -> str:
    t = name.lower()
    t = re.sub(r"[-_/.,']+", " ", t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def canonicalize_team(name: str) -> str:
    """
    Devuelve el nombre canónico si hay coincidencia explícita; si no,
    devuelve el nombre original sin tocar (conservador).
    """
    n = _norm(name)
    for canonical, rules in TEAM_ALIASES.items():
        if n in (_norm(a) for a in rules.get("exact", [])):
            return canonical
        for pref in rules.get("prefix", []):
            p = _norm(pref)
            if n == p or n.startswith(p + " "):
                return canonical
    return name
