"""
Estado persistente: guarda qué productos ya fueron procesados
para poder reanudar si el script se corta.
"""

import json
from pathlib import Path
from typing import Set

import config
from utils.logger import get_logger

log = get_logger()

_state: dict = {}
_loaded = False


def _load() -> None:
    global _state, _loaded
    if _loaded:
        return
    p = Path(config.PROGRESS_FILE)
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        _state = json.loads(p.read_text(encoding="utf-8-sig"))
        _state.setdefault("done", [])
        _state.setdefault("failed", [])
        _state.setdefault("skipped", [])
        log.info(
            f"Estado cargado: {len(_state['done'])} hechos, "
            f"{len(_state['skipped'])} omitidos."
        )
    else:
        _state = {"done": [], "failed": [], "skipped": []}
    _loaded = True


def _save() -> None:
    Path(config.PROGRESS_FILE).write_text(
        json.dumps(_state, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def is_done(product_url: str) -> bool:
    _load()
    return product_url in _state.get("done", [])


def is_skipped(product_url: str) -> bool:
    _load()
    return product_url in _state.get("skipped", [])


def is_processed(product_url: str) -> bool:
    """True si ya se descargó o se omitió a propósito (baby, etc.)."""
    return is_done(product_url) or is_skipped(product_url)


def mark_skipped(product_url: str, reason: str = "") -> None:
    _load()
    _state.setdefault("skipped", [])
    if product_url not in _state["skipped"]:
        _state["skipped"].append(product_url)
        _save()


def mark_done(product_url: str) -> None:
    _load()
    if product_url not in _state["done"]:
        _state["done"].append(product_url)
        _save()


def mark_failed(product_url: str, reason: str = "") -> None:
    _load()
    entry = {"url": product_url, "reason": reason}
    _state.setdefault("failed", [])
    # no duplicar
    if not any(e["url"] == product_url for e in _state["failed"]):
        _state["failed"].append(entry)
        _save()


def get_failed() -> list:
    _load()
    return _state.get("failed", [])


def reset() -> None:
    """Borra el estado para empezar desde cero."""
    global _state, _loaded
    _state = {"done": [], "failed": [], "skipped": []}
    _loaded = True
    _save()
    log.info("Estado reiniciado.")
