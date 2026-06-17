"""
dedupe_existing.py — Limpia duplicados de resolución ya descargados.

Problema: el scraper bajó la misma foto en varios tamaños (big/medium/small)
como archivos distintos. Tienen bytes distintos (el dedup por MD5 no los pesca)
pero son la MISMA imagen.

Este script, dentro de cada carpeta:
  1. Calcula un hash perceptual (average hash) de cada imagen.
  2. Agrupa las que son visualmente idénticas (misma foto, distinta resolución).
  3. Conserva la de MAYOR resolución y borra las demás.
  4. Renumera los archivos que quedan (001.jpg, 002.jpg, ...).

Uso:
    python dedupe_existing.py            # DRY-RUN: solo reporta, no borra
    python dedupe_existing.py --apply    # aplica los borrados
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from PIL import Image

import config

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_HAMMING_THRESHOLD = 4  # distancia <= esto => misma foto

# Filas del reporte: (carpeta, foto_n, accion, archivo, ancho, alto, bytes)
_REPORT_ROWS: list[tuple] = []


def average_hash(path: Path, size: int = 8) -> int | None:
    """Average hash de 64 bits sobre la imagen en gris reducida a 8x8."""
    try:
        with Image.open(path) as im:
            im = im.convert("L").resize((size, size), Image.LANCZOS)
            pixels = list(im.getdata())
    except Exception:
        return None
    avg = sum(pixels) / len(pixels)
    bits = 0
    for i, p in enumerate(pixels):
        if p >= avg:
            bits |= (1 << i)
    return bits


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def image_area(path: Path) -> int:
    try:
        with Image.open(path) as im:
            return im.width * im.height
    except Exception:
        return 0


def process_folder(folder: Path, apply: bool) -> tuple[int, int]:
    """Devuelve (archivos_borrados, archivos_conservados)."""
    files = sorted(
        f for f in folder.iterdir()
        if f.is_file() and f.suffix.lower() in _IMAGE_EXTS
    )
    if len(files) < 2:
        return 0, len(files)

    # Calcular hash + dimensiones de cada archivo
    info = []
    dims: dict[Path, tuple[int, int]] = {}
    for f in files:
        h = average_hash(f)
        if h is None:
            continue
        try:
            with Image.open(f) as im:
                dims[f] = (im.width, im.height)
                area = im.width * im.height
        except Exception:
            dims[f] = (0, 0)
            area = 0
        info.append((f, h, area))

    # Agrupar por similitud perceptual
    groups: list[list[tuple[Path, int, int]]] = []
    for item in info:
        placed = False
        for g in groups:
            if hamming(item[1], g[0][1]) <= _HAMMING_THRESHOLD:
                g.append(item)
                placed = True
                break
        if not placed:
            groups.append([item])

    rel = str(folder.relative_to(config.OUTPUT_DIR))
    to_delete: list[Path] = []
    for idx, g in enumerate(groups, 1):
        if len(g) == 1:
            continue
        # Conservar la de mayor resolución (mayor área; desempate: mayor archivo)
        g.sort(key=lambda x: (x[2], x[0].stat().st_size), reverse=True)
        for j, item in enumerate(g):
            f = item[0]
            w, ht = dims.get(f, (0, 0))
            accion = "CONSERVA" if j == 0 else "BORRA"
            _REPORT_ROWS.append((rel, idx, accion, f.name, w, ht, f.stat().st_size))
            if j > 0:
                to_delete.append(f)

    if to_delete:
        print(f"  [{rel}] {len(files)} -> {len(files)-len(to_delete)} "
              f"(borra {len(to_delete)} dup de resolución)")
        if apply:
            for f in to_delete:
                f.unlink()
            _renumber(folder)

    return len(to_delete), len(files) - len(to_delete)


def _renumber(folder: Path) -> None:
    """Renumera a 001.jpg, 002.jpg... sin huecos, preservando orden."""
    files = sorted(
        f for f in folder.iterdir()
        if f.is_file() and f.suffix.lower() in _IMAGE_EXTS
    )
    # Fase 1: a nombres temporales (evita colisiones)
    tmp = []
    for i, f in enumerate(files):
        ext = ".jpg" if f.suffix.lower() == ".jpeg" else f.suffix.lower()
        t = folder / f"__tmp_{i:05d}{ext}"
        f.rename(t)
        tmp.append((t, ext))
    # Fase 2: a nombres finales
    for i, (t, ext) in enumerate(tmp, start=1):
        t.rename(folder / f"{i:03d}{ext}")


def main() -> None:
    apply = "--apply" in sys.argv
    root = Path(config.OUTPUT_DIR)
    print(f"{'APLICANDO' if apply else 'DRY-RUN (no borra)'} — raíz: {root}\n")

    total_del = total_keep = folders_touched = 0
    for folder in sorted(p for p in root.rglob("*") if p.is_dir()):
        # Saltar carpetas internas (backups, reportes)
        if any(part.startswith("_backup") or part.startswith("_cleanup") for part in folder.parts):
            continue
        d, k = process_folder(folder, apply)
        if d:
            folders_touched += 1
        total_del += d
        total_keep += k

    # Escribir reporte CSV auditable
    from datetime import datetime
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    suffix = "apply" if apply else "dryrun"
    report = root / f"_cleanup_report_{suffix}_{ts}.csv"
    with open(report, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["carpeta", "foto_n", "accion", "archivo", "ancho", "alto", "bytes"])
        w.writerows(_REPORT_ROWS)

    print(f"\n{'='*60}")
    print(f"Carpetas con duplicados: {folders_touched}")
    print(f"Archivos {'borrados' if apply else 'a borrar'}:       {total_del}")
    print(f"Archivos que quedan:     {total_keep}")
    print(f"Reporte auditable:       {report}")
    if not apply:
        print("\nDRY-RUN. Para aplicar:  python dedupe_existing.py --apply")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
