"""
migrate_teams.py — Unifica carpetas de equipo según alias explícitos.

Recorre Categoria/EQUIPO/... y, si el nombre de equipo tiene un alias canónico
(team_aliases.py), renombra/fusiona hacia el canónico. Conservador: solo toca
nombres con coincidencia EXPLÍCITA (no fuzzy).

Uso:
    python migrate_teams.py           # DRY-RUN
    python migrate_teams.py --apply   # aplica
"""

from __future__ import annotations

import csv
import sys
from datetime import datetime
from pathlib import Path

import config
from classifier.team_aliases import canonicalize_team

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_REPORT: list[tuple] = []

# Categorías cuyo segundo nivel es el nombre de equipo
_TEAM_CATEGORIES = {"Clubes", "Selecciones", "Kits Niños", "Shorts",
                    "Rompevientos", "Parches", "Varios"}


def _next_index(folder: Path) -> int:
    mx = 0
    for f in folder.iterdir():
        if f.is_file() and f.suffix.lower() in _IMAGE_EXTS and f.stem.isdigit():
            mx = max(mx, int(f.stem))
    return mx


def _merge_tree(src: Path, dst: Path, apply: bool) -> int:
    """Fusiona src dentro de dst recursivamente, renumerando imágenes."""
    moved = 0
    for sub in sorted(src.iterdir()):
        if sub.is_dir():
            moved += _merge_tree(sub, dst / sub.name, apply)
        elif sub.suffix.lower() in _IMAGE_EXTS:
            if apply:
                dst.mkdir(parents=True, exist_ok=True)
            idx = (_next_index(dst) if (apply and dst.exists()) else 0) + 1
            ext = ".jpg" if sub.suffix.lower() == ".jpeg" else sub.suffix.lower()
            if apply:
                sub.rename(dst / f"{idx:03d}{ext}")
            moved += 1
    return moved


def main() -> None:
    apply = "--apply" in sys.argv
    root = Path(config.OUTPUT_DIR)
    print(f"{'APLICANDO' if apply else 'DRY-RUN'} — unificación de equipos\n")

    renamed = merged = 0
    for cat_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        if cat_dir.name.startswith("_") or cat_dir.name not in _TEAM_CATEGORIES:
            continue
        for team_dir in sorted(p for p in cat_dir.iterdir() if p.is_dir()):
            canon = canonicalize_team(team_dir.name)
            if canon == team_dir.name:
                continue
            target = cat_dir / canon
            rel_src = team_dir.relative_to(root)
            rel_dst = target.relative_to(root)

            if target.exists():
                n = _merge_tree(team_dir, target, apply)
                print(f"  FUSIONA  {rel_src}  ->  {rel_dst}  ({n} imgs)")
                _REPORT.append(("fusiona", str(rel_src), str(rel_dst), n))
                if apply:
                    _rmtree_if_empty(team_dir)
                merged += 1
            else:
                print(f"  RENOMBRA {rel_src}  ->  {rel_dst}")
                _REPORT.append(("renombra", str(rel_src), str(rel_dst), ""))
                if apply:
                    team_dir.rename(target)
                renamed += 1

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    report = root / f"_migrate_teams_{'apply' if apply else 'dryrun'}_{ts}.csv"
    with open(report, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["accion", "origen", "destino", "imgs_movidas"])
        w.writerows(_REPORT)

    print(f"\n{'='*60}")
    print(f"Renombradas: {renamed} | Fusionadas: {merged}")
    print(f"Reporte: {report}")
    if not apply:
        print("\nDRY-RUN. Para aplicar:  python migrate_teams.py --apply")
    print(f"{'='*60}")


def _rmtree_if_empty(folder: Path) -> None:
    for sub in sorted((p for p in folder.rglob("*") if p.is_dir()), reverse=True):
        try:
            sub.rmdir()
        except OSError:
            pass
    try:
        folder.rmdir()
    except OSError:
        pass


if __name__ == "__main__":
    main()
