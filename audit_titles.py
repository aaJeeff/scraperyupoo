"""
audit_titles.py — Auditoría exacta por re-scrapeo de títulos.

Toma las URLs ya procesadas (progress.json), re-baja SOLO el título de cada
álbum (HTML liviano, sin imágenes), las reclasifica con las reglas nuevas y
genera un reporte CSV marcando:
  - BABY  : productos que NO deberían existir (excluidos por las reglas nuevas)
  - KIDS  : productos que deberían estar en 'Kits Niños'
  - cambios de temporada / equipo respecto a la categoría vieja

NO borra ni mueve nada. Solo reporta para que decidas.

Uso:
    python audit_titles.py                 # audita todo (con --workers)
    python audit_titles.py --workers 8
    python audit_titles.py --limit 200     # prueba con los primeros 200
"""

from __future__ import annotations

import argparse
import csv
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup

import config
from scraper.browser import fetch_html
from scraper.product import _extract_title
from classifier.product_rules import should_skip_product
from classifier.tagger import tag_product
from utils.logger import get_logger

log = get_logger()


def _load_done_urls() -> list[str]:
    p = Path(config.PROGRESS_FILE)
    state = json.loads(p.read_text(encoding="utf-8-sig"))
    return list(dict.fromkeys(state.get("done", [])))


def _audit_one(url: str) -> dict | None:
    html = fetch_html(url)
    if html is None:
        return {"url": url, "title": "", "flag": "ERROR_FETCH",
                "categoria": "", "equipo": "", "anio": ""}
    soup = BeautifulSoup(html, "html.parser")
    title = _extract_title(soup)

    skip, reason = should_skip_product(title)
    tag = tag_product(title)

    if skip:
        flag = "BABY"
    elif tag.categoria == "Kits Niños":
        flag = "KIDS"
    else:
        flag = "OK"

    return {
        "url": url, "title": title, "flag": flag,
        "categoria": tag.categoria, "equipo": tag.equipo, "anio": tag.anio,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    urls = _load_done_urls()
    if args.limit:
        urls = urls[: args.limit]
    log.info(f"Auditando {len(urls)} álbumes con {args.workers} workers...")

    rows: list[dict] = []
    done = 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futures = {ex.submit(_audit_one, u): u for u in urls}
        for fut in as_completed(futures):
            r = fut.result()
            if r:
                rows.append(r)
            done += 1
            if done % 200 == 0:
                log.info(f"  {done}/{len(urls)}...")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    report = Path(config.OUTPUT_DIR) / f"_audit_titles_{ts}.csv"
    with open(report, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["flag", "url", "title", "categoria", "equipo", "anio"])
        w.writeheader()
        for r in sorted(rows, key=lambda x: x["flag"]):
            w.writerow(r)

    baby = sum(1 for r in rows if r["flag"] == "BABY")
    kids = sum(1 for r in rows if r["flag"] == "KIDS")
    err = sum(1 for r in rows if r["flag"] == "ERROR_FETCH")
    print(f"\n{'='*60}")
    print(f"Auditados: {len(rows)}")
    print(f"  BABY (excluir):     {baby}")
    print(f"  KIDS (a Kits Niños):{kids}")
    print(f"  Errores de fetch:   {err}")
    print(f"Reporte: {report}")
    print(f"{'='*60}")
    print("Nota: este reporte NO borra ni mueve nada. Revisá el CSV y decidí.")


if __name__ == "__main__":
    main()
