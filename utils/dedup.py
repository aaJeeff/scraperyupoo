"""
Deduplicación de imágenes basada en hash MD5 del contenido.
Evita descargar o guardar la misma imagen dos veces,
incluso si la URL cambia.
"""

import hashlib
import json
from pathlib import Path
from typing import Optional

import config
from utils.logger import get_logger

log = get_logger()

_hashes: set[str] = set()
_loaded = False


def _load() -> None:
    global _hashes, _loaded
    if _loaded:
        return
    p = Path(config.HASH_STORE_FILE)
    if p.exists():
        _hashes = set(json.loads(p.read_text(encoding="utf-8-sig")))
        log.debug(f"Hash store cargado: {len(_hashes)} hashes desde {p}")
    _loaded = True


def _save() -> None:
    p = Path(config.HASH_STORE_FILE)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(list(_hashes)), encoding="utf-8")


def md5_of(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def is_duplicate(data: bytes) -> bool:
    """Devuelve True si el contenido ya fue descargado antes."""
    _load()
    return md5_of(data) in _hashes


def register(data: bytes) -> str:
    """Registra el hash y persiste. Devuelve el hash."""
    _load()
    h = md5_of(data)
    if h not in _hashes:
        _hashes.add(h)
        _save()
    return h


def already_registered(data: bytes) -> bool:
    """Alias semántico: True si ya existe, sin registrar."""
    _load()
    return md5_of(data) in _hashes
