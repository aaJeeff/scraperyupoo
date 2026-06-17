"""
apply_audit.py — Aplica las correcciones Baby/Kids detectadas por audit_titles.py.

Problema: los productos Baby/Kids están MEZCLADOS dentro de carpetas de equipo,
y en disco no hay forma directa de saber qué archivo es de qué álbum.

Solución exacta: para cada álbum marcado en el reporte de auditoría,
  1. Re-scrapea sus URLs de foto (origin).
  2. Descarga cada foto y le calcula el MD5.
  3. Busca ese MD5 en el índice de archivos en disco → ubica el archivo exacto.
  4. BABY → mueve el archivo a _REVISAR_BABY (NO borra).
     KIDS → mueve el archivo a Kits Niños/<equipo>/<temporada>.

Uso:
    python apply_audit.py                 # DRY-RUN (no mueve nada)
    python apply_audit.py --apply         # aplica
    python apply_audit.py --apply --only baby
    python apply_audit.py --apply --only kids
"""

from __future__ import annotations

import argparse
import csv
import hashlib
from datetime import datetime
from pathlib import Path

import config
from scraper.product import scrape_product
from scraper.browser import fetch_bytes
from classifier.tagger import tag_product
from utils.yupoo import photo_download_candidates
from utils.logger import get_logger

log = get_logger()

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_QUARANTINE = Path(config.OUTPUT_DIR) / "_REVISAR_BABY"
_REPORT: list[tuple] = []


def _latest_audit_csv() -> Path:
    root = Path(config.OUTPUT_DIR)
    candidates = sorted(root.glob("_audit_titles_*.csv"))
    if not candidates:
        raise SystemExit("No hay reporte _audit_titles_*.csv. Corré audit_titles.py primero.")
    return candidates[-1]


def _build_md5_index() -> dict[str, Path]:
    """md5(contenido) -> ruta, para todas las imágenes en disco."""
    root = Path(config.OUTPUT_DIR)
    index: dict[str, Path] = {}
    n = 0
    for f in root.rglob("*"):
        if not (f.is_file() and f.suffix.lower() in _IMAGE_EXTS):
            continue
        if any(p.startswith("_") for p in f.relative_to(root).parts):
            continue
        h = hashlib.md5(f.read_bytes()).hexdigest()
        index.setdefault(h, f)
        n += 1
    log.info(f"Índice de disco: {n} archivos, {len(index)} hashes únicos.")
    return index


def _next_index(folder: Path) -> int:
    mx = 0
    if folder.exists():
        for f in folder.iterdir():
            if f.is_file() and f.suffix.lower() in _IMAGE_EXTS and f.stem.isdigit():
                mx = max(mx, int(f.stem))
    return mx


def _album_photo_md5s(url: str) -> list[str]:
    """Re-scrapea el álbum y devuelve los MD5 de sus fotos (origin)."""
    pd = scrape_product(url)
    if pd is None:
        return []
    md5s = []
    for img_url in pd.image_urls:
        for cand in photo_download_candidates(img_url):
            data = fetch_bytes(cand, referer=pd.url)
            if data is not None:
                md5s.append(hashlib.md5(data).hexdigest())
                break
    return md5s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--only", choices=["baby", "kids"], default=None)
    args = ap.parse_args()

    csv_path = _latest_audit_csv()
    log.info(f"Usando reporte: {csv_path}")
    rows = list(csv.DictReader(open(csv_path, encoding="utf-8")))

    flags = {"baby", "kids"} if not args.only else {args.only}
    targets = [r for r in rows if r["flag"].lower() in flags]
    log.info(f"Álbumes a procesar: {len(targets)} ({', '.join(flags)})")

    index = _build_md5_index()
    root = Path(config.OUTPUT_DIR)
    moved = missing = 0

    for r in targets:
        url, title, flag = r["url"], r["title"], r["flag"].lower()
        md5s = _album_photo_md5s(url)
        if not md5s:
            log.warning(f"Sin fotos re-scrapeadas: {url}")
            continue

        if flag == "baby":
            dest = _QUARANTINE / (r.get("equipo") or "album")
        else:  # kids
            tag = tag_product(title)
            dest = root / tag.slug_carpeta

        for h in md5s:
            src = index.get(h)
            if src is None or not src.exists():
                missing += 1
                continue
            start = _next_index(dest) + 1 if args.apply else 0
            ext = ".jpg" if src.suffix.lower() == ".jpeg" else src.suffix.lower()
            target = dest / f"{start:03d}{ext}"
            _REPORT.append((flag, url, str(src.relative_to(root)),
                            str(dest.relative_to(root)), title[:60]))
            if args.apply:
                dest.mkdir(parents=True, exist_ok=True)
                src.rename(target)
                index[h] = target
            moved += 1

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    report = root / f"_apply_audit_{'apply' if args.apply else 'dryrun'}_{ts}.csv"
    with open(report, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["flag", "url", "origen", "destino", "titulo"])
        w.writerows(_REPORT)

    print(f"\n{'='*60}")
    print(f"Archivos {'movidos' if args.apply else 'a mover'}: {moved}")
    print(f"No encontrados en disco:  {missing}")
    print(f"Baby → carpeta revisión:  {_QUARANTINE}")
    print(f"Reporte: {report}")
    if not args.apply:
        print("\nDRY-RUN. Para aplicar:  python apply_audit.py --apply")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
