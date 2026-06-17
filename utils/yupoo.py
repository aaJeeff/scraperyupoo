"""
Utilidades específicas de Yupoo para URLs de fotos.

Clave del dedup: cada foto de Yupoo tiene una URL del tipo
    https://photo.yupoo.com/{user}/{hash}/{size}.jpg
donde {hash} identifica la FOTO y {size} es origin|big|medium|small.
La misma foto aparece en varios tamaños → hay que quedarse con UNA sola
(la mejor resolución) agrupando por {hash}.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse, urlunparse

import config

_RE_ALBUM_ID = re.compile(r"/albums/(\d+)")
_RE_PHOTO = re.compile(
    r"https?://photo\.yupoo\.com/([^/]+/([a-f0-9]+)/)(origin|big|medium|small)\.(jpg|jpeg|png|webp)",
    re.IGNORECASE,
)


def normalize_product_url(url: str) -> str:
    """
    Normaliza una URL de álbum preservando el query string (uid).
    Yupoo requiere ?uid=1 en muchos álbumes; quitarlo produce 404.
    """
    parsed = urlparse(urljoin(config.BASE_URL, url))
    path = parsed.path.rstrip("/")
    if not _RE_ALBUM_ID.search(path):
        return urlunparse(parsed._replace(fragment=""))

    query = parsed.query or "uid=1"
    return urlunparse(
        (parsed.scheme or "https", parsed.netloc, path, "", query, "")
    )


def best_photo_url(url: str) -> str:
    """Convierte una URL de foto Yupoo a origin.jpg (máxima resolución)."""
    m = _RE_PHOTO.search(url.strip())
    if not m:
        return url.strip()
    return f"https://photo.yupoo.com/{m.group(1)}origin.jpg"


def photo_download_candidates(url: str) -> list[str]:
    """URLs a probar en orden de mejor a peor: origin → big → medium."""
    m = _RE_PHOTO.search(url.strip())
    if not m:
        return [url.strip()]
    base = f"https://photo.yupoo.com/{m.group(1)}"
    return [f"{base}{size}.jpg" for size in ("origin", "big", "medium")]


def dedupe_photo_urls(urls: list[str]) -> list[str]:
    """
    Agrupa URLs de photo.yupoo.com por hash de imagen y conserva
    UNA sola URL por foto (en origin.jpg), en orden de aparición.
    Así se evita bajar la misma foto en varios tamaños.
    """
    ordered_hashes: list[str] = []
    best_by_hash: dict[str, str] = {}

    for raw in urls:
        url = raw.strip()
        if not url or "photo.yupoo.com" not in url:
            continue
        m = _RE_PHOTO.search(url)
        if not m:
            continue
        photo_hash = m.group(2)
        best_url = f"https://photo.yupoo.com/{m.group(1)}origin.jpg"
        if photo_hash not in best_by_hash:
            ordered_hashes.append(photo_hash)
            best_by_hash[photo_hash] = best_url

    return [best_by_hash[h] for h in ordered_hashes]
