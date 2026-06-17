"""
Descargador de imágenes.
- Carpetas planas: Categoria/Equipo/Año/*.jpg
- Nombres secuenciales 3 dígitos: 001.jpg, 002.jpg, ...
- Evita duplicados por hash (contenido) y por existencia en disco.
- Compatible con archivos ya descargados por versiones anteriores.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from urllib.parse import urlparse

import config
from classifier.tagger import tag_product
from scraper.browser import fetch_bytes
from scraper.product import ProductData
from utils import dedup
from utils.logger import get_logger
from utils.yupoo import photo_download_candidates

log = get_logger()

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_manifest_lock = threading.Lock()


def _record_manifest(product: ProductData, carpeta: str) -> None:
    """Registra album→título→carpeta para futuras migraciones exactas."""
    entry = {
        "album_id": product.album_id,
        "url": product.url,
        "title": product.title,
        "carpeta": carpeta,
    }
    line = json.dumps(entry, ensure_ascii=False) + "\n"
    with _manifest_lock:
        with open(config.MANIFEST_FILE, "a", encoding="utf-8") as f:
            f.write(line)


def download_product(product: ProductData, output_root: Path | str | None = None) -> int:
    """
    Descarga todas las imágenes de un producto.
    Devuelve la cantidad de imágenes descargadas exitosamente.
    """
    if not product.image_urls:
        log.warning(f"Sin imágenes: {product.title}")
        return 0

    root = Path(output_root) if output_root is not None else Path(config.OUTPUT_DIR)
    tag = tag_product(product.title, use_prefix=config.USE_CATEGORY_PREFIX)
    dest_dir = root / tag.slug_carpeta
    dest_dir.mkdir(parents=True, exist_ok=True)

    try:
        manifest_folder = str(dest_dir.relative_to(Path(config.STORAGE_ROOT))).replace("\\", "/")
    except ValueError:
        manifest_folder = str(dest_dir).replace("\\", "/")

    log.info(f"  Destino: {manifest_folder}")
    _record_manifest(product, manifest_folder)

    downloaded = 0
    skipped_dup = 0
    skipped_exist = 0
    failed = 0

    for img_url in product.image_urls:
        ext = _get_extension(img_url)

        # Descargar la mejor resolución disponible (origin → big → medium)
        data = None
        for candidate in photo_download_candidates(img_url):
            data = fetch_bytes(candidate, referer=product.url)
            if data is not None:
                break
        if data is None:
            log.warning(f"    [FALLO] No se pudo descargar: {img_url}")
            failed += 1
            continue

        # Deduplicación por contenido (hash MD5) — detecta imágenes idénticas
        if dedup.is_duplicate(data):
            log.debug(f"    [DUP] Imagen duplicada (hash), saltando: {img_url}")
            skipped_dup += 1
            continue

        # Siguiente nombre disponible en la carpeta (001.jpg, 002.jpg, ...)
        filepath = _next_image_path(dest_dir, ext)
        filepath.write_bytes(data)
        dedup.register(data)
        downloaded += 1
        log.debug(f"    [OK] {filepath.name}")

    log.info(
        f"  → Descargadas: {downloaded} | "
        f"Duplicadas: {skipped_dup} | "
        f"Fallidas: {failed}"
    )
    return downloaded


def _next_image_path(dest_dir: Path, ext: str = ".jpg") -> Path:
    """
    Siguiente nombre disponible: 001.jpg, 002.jpg, ...
    Compatible con archivos existentes de cualquier versión anterior.
    """
    ext = ".jpg" if ext.lower() == ".jpeg" else ext.lower()
    max_num = 0
    for f in dest_dir.iterdir():
        if not f.is_file() or f.suffix.lower() not in _IMAGE_EXTS:
            continue
        m = re.match(r"^(\d+)$", f.stem)
        if m:
            max_num = max(max_num, int(m.group(1)))
    return dest_dir / f"{max_num + 1:03d}{ext}"


def _get_extension(url: str) -> str:
    """Extrae la extensión del archivo de la URL."""
    path = urlparse(url).path
    m = re.search(r"\.(jpg|jpeg|png|webp)$", path, re.IGNORECASE)
    if m:
        ext = m.group().lower()
        return ".jpg" if ext == ".jpeg" else ext
    return ".jpg"
