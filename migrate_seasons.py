"""
migrate_seasons.py — Corrige carpetas de año mal generadas por el bug del "20".

Recorre E:\tangoimagenes y renombra carpetas de año tipo 20YY (YY 27-99) a 19YY.
Si la carpeta destino ya existe, FUSIONA (mueve imágenes y renumera).

Uso:
    python migrate_seasons.py           # DRY-RUN: solo reporta
    python migrate_seasons.py --apply   # aplica
"""

from __future__ import annotations

import csv
import sys
from datetime import datetime
from pathlib import Path

import config
from classifier.season import fix_year_folder

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_REPORT: list[tuple] = []


def _next_index(folder: Path) -> int:
    mx = 0
    for f in folder.iterdir():
        if f.is_file() and f.suffix.lower() in _IMAGE_EXTS and f.stem.isdigit():
            mx = max(mx, int(f.stem))
    return mx


def _merge_into(src: Path, dst: Path, apply: bool) -> int:
    """Mueve imágenes de src a dst renumerando. Devuelve cuántas movió."""
    dst.mkdir(parents=True, exist_ok=True) if apply else None
    moved = 0
    start = _next_index(dst) if dst.exists() else 0
    for f in sorted(src.iterdir()):
        if not (f.is_file() and f.suffix.lower() in _IMAGE_EXTS):
            continue
        start += 1
        ext = ".jpg" if f.suffix.lower() == ".jpeg" else f.suffix.lower()
        target = dst / f"{start:03d}{ext}"
        if apply:
            f.rename(target)
        moved += 1
    return moved


def main() -> None:
    apply = "--apply" in sys.argv
    root = Path(config.OUTPUT_DIR)
    print(f"{'APLICANDO' if apply else 'DRY-RUN'} — corrección de temporadas\n")

    renamed = merged = 0
    # Buscar carpetas de año (nivel: Categoria/Equipo/AÑO)
    for year_dir in sorted(p for p in root.rglob("*") if p.is_dir()):
        if any(part.startswith("_") for part in year_dir.parts):
            continue
        fixed = fix_year_folder(year_dir.name)
        if fixed == year_dir.name:
            continue

        target = year_dir.parent / fixed
        rel_src = year_dir.relative_to(root)
        rel_dst = target.relative_to(root)

        if target.exists():
            n = _merge_into(year_dir, target, apply)
            print(f"  FUSIONA  {rel_src}  ->  {rel_dst}  ({n} imgs)")
            _REPORT.append(("fusiona", str(rel_src), str(rel_dst), n))
            if apply:
                try:
                    year_dir.rmdir()
                except OSError:
                    pass
            merged += 1
        else:
            print(f"  RENOMBRA {rel_src}  ->  {rel_dst}")
            _REPORT.append(("renombra", str(rel_src), str(rel_dst), ""))
            if apply:
                year_dir.rename(target)
            renamed += 1

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    report = root / f"_migrate_seasons_{'apply' if apply else 'dryrun'}_{ts}.csv"
    with open(report, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["accion", "origen", "destino", "imgs_movidas"])
        w.writerows(_REPORT)

    print(f"\n{'='*60}")
    print(f"Renombradas: {renamed} | Fusionadas: {merged}")
    print(f"Reporte: {report}")
    if not apply:
        print("\nDRY-RUN. Para aplicar:  python migrate_seasons.py --apply")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
