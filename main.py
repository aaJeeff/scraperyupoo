"""
main.py — Punto de entrada del scraper de Yupoo.

Uso:
    python main.py                      # catálogo completo via /categories
    python main.py --mode search        # fallback via /search/album (limitado)
    python main.py --pages 10           # limitar páginas por categoría (modo search)
    python main.py --workers 4          # descarga paralela (default: 3)
    python main.py --reset              # borra estado y empieza de cero
    python main.py --retry-failed       # reintenta productos fallidos
    python main.py --discover-only      # solo lista álbumes, no descarga
"""

import argparse
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from typing import Iterable

sys.path.insert(0, str(Path(__file__).parent))

import config
from scraper.catalog import iter_product_urls, iter_product_urls_search
from scraper.product import scrape_product
from scraper.downloader import download_product
from classifier.product_rules import should_skip_product
from state import progress
from utils.logger import get_logger
from utils.yupoo import normalize_product_url

log = get_logger()


def _safe_label(label: str) -> str:
    """Etiqueta segura para nombres de carpeta."""
    label = re.sub(r'[<>:"/\\|?*]', "", label).strip()
    label = re.sub(r"\s+", " ", label)
    return label or date.today().isoformat()


def _update_output_root(label: str | None = None) -> Path:
    folder = _safe_label(label) if label else date.today().isoformat()
    return Path(config.STORAGE_ROOT) / "_actualizaciones" / folder


def _iter_manual_urls(urls: Iterable[str], urls_file: str | None = None) -> list[str]:
    found: list[str] = []

    for raw in urls:
        raw = raw.strip()
        if raw:
            found.append(normalize_product_url(raw))

    if urls_file:
        path = Path(urls_file)
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            raw = line.strip()
            if not raw or raw.startswith("#"):
                continue
            found.append(normalize_product_url(raw))

    # Deduplicar manteniendo orden, por album ID/path.
    seen: set[str] = set()
    result: list[str] = []
    for url in found:
        key = url.split("?", 1)[0].rstrip("/")
        if key not in seen:
            seen.add(key)
            result.append(url)
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Procesamiento de un solo producto (usado por el pool de threads)
# ─────────────────────────────────────────────────────────────────────────────

def process_one(
    product_url: str,
    *,
    output_root: Path | str | None = None,
    respect_progress: bool = True,
) -> dict:
    """
    Procesa un producto completo: scraping + descarga.
    Devuelve un dict con el resultado para el resumen.
    """
    result = {"url": product_url, "status": "ok", "downloaded": 0}

    if respect_progress and progress.is_processed(product_url):
        result["status"] = "skipped"
        return result

    product_data = scrape_product(product_url)
    if product_data is None:
        progress.mark_failed(product_url, "scraping_failed")
        result["status"] = "failed"
        return result

    # Exclusión de productos para bebés: no se descarga, se marca skipped
    skip, reason = should_skip_product(product_data.title)
    if skip:
        progress.mark_skipped(product_url, reason)
        result["status"] = "skipped"
        return result

    n = download_product(product_data, output_root=output_root)
    result["downloaded"] = n

    progress.mark_done(product_url)
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Runner principal
# ─────────────────────────────────────────────────────────────────────────────

def run(
    mode: str,
    max_pages: int,
    workers: int,
    discover_only: bool,
    *,
    output_root: Path | str | None = None,
) -> None:
    config.ensure_storage_dirs()
    log.info("=" * 60)
    log.info("Iniciando scraper de Yupoo")
    log.info(f"Base URL  : {config.BASE_URL}")
    log.info(f"Modo      : {mode}")
    log.info(f"Workers   : {workers}")
    log.info(f"Salida    : {output_root or config.OUTPUT_DIR}")
    log.info("=" * 60)

    # Elegir fuente de URLs
    if mode == "search":
        log.warning("Modo 'search': limitado a ~5 páginas por Yupoo. Usar 'categories' para el catálogo completo.")
        url_source = iter_product_urls_search(max_pages=max_pages)
    else:
        url_source = iter_product_urls()

    if discover_only:
        _run_discover_only(url_source)
        return

    if workers == 1:
        _run_sequential(url_source, output_root=output_root)
    else:
        _run_parallel(url_source, workers=workers, output_root=output_root)


def _run_sequential(
    url_source,
    *,
    output_root: Path | str | None = None,
    respect_progress: bool = True,
) -> None:
    """Procesamiento secuencial (workers=1)."""
    totals = {"processed": 0, "skipped": 0, "downloaded": 0, "failed": 0}

    for product_url in url_source:
        result = process_one(
            product_url,
            output_root=output_root,
            respect_progress=respect_progress,
        )

        if result["status"] == "skipped":
            totals["skipped"] += 1
            log.debug(f"[YA HECHO] {product_url}")
        elif result["status"] == "failed":
            totals["failed"] += 1
            log.error(f"[FALLO] {product_url}")
        else:
            totals["processed"] += 1
            totals["downloaded"] += result["downloaded"]
            log.info(f"[OK] {product_url} — {result['downloaded']} imgs")

        time.sleep(config.DELAY_BETWEEN_PRODUCTS)

    _print_summary(totals)


def _run_parallel(
    url_source,
    workers: int,
    *,
    output_root: Path | str | None = None,
    respect_progress: bool = True,
) -> None:
    """
    Procesamiento paralelo con ThreadPoolExecutor.
    Recoge URLs en lotes para no acumular todo en memoria.
    """
    BATCH_SIZE = workers * 10  # procesar en lotes de N productos
    totals = {"processed": 0, "skipped": 0, "downloaded": 0, "failed": 0}

    batch: list[str] = []

    def flush_batch(batch: list[str]) -> None:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(
                    process_one,
                    url,
                    output_root=output_root,
                    respect_progress=respect_progress,
                ): url
                for url in batch
            }
            for future in as_completed(futures):
                try:
                    result = future.result()
                    if result["status"] == "skipped":
                        totals["skipped"] += 1
                    elif result["status"] == "failed":
                        totals["failed"] += 1
                        log.error(f"[FALLO] {result['url']}")
                    else:
                        totals["processed"] += 1
                        totals["downloaded"] += result["downloaded"]
                        log.info(f"[OK] {result['url']} — {result['downloaded']} imgs")
                except Exception as e:
                    totals["failed"] += 1
                    log.error(f"Excepción inesperada: {e}")

    for product_url in url_source:
        batch.append(product_url)
        if len(batch) >= BATCH_SIZE:
            flush_batch(batch)
            batch.clear()
            # Log de progreso periódico
            total_done = totals["processed"] + totals["skipped"] + totals["failed"]
            log.info(f"─ Progreso: {total_done} tratados | {totals['downloaded']} imgs descargadas")

    if batch:
        flush_batch(batch)

    _print_summary(totals)


def _run_discover_only(url_source) -> None:
    """Solo lista las URLs descubiertas, sin descargar."""
    out_file = Path("data/discovered_albums.txt")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with open(out_file, "w", encoding="utf-8") as f:
        for url in url_source:
            f.write(url + "\n")
            count += 1
            if count % 100 == 0:
                log.info(f"Descubiertos: {count} álbumes...")
    log.info(f"Total descubiertos: {count} álbumes → {out_file}")


def _print_summary(totals: dict) -> None:
    log.info("\n" + "=" * 60)
    log.info("RESUMEN FINAL")
    log.info(f"  Procesados nuevos  : {totals['processed']}")
    log.info(f"  Ya estaban listos  : {totals['skipped']}")
    log.info(f"  Imágenes bajadas   : {totals['downloaded']}")
    log.info(f"  Fallos             : {totals['failed']}")
    log.info("=" * 60)


def run_manual(
    urls: list[str],
    *,
    workers: int,
    output_root: Path | str,
    respect_progress: bool,
) -> None:
    """Descarga una lista manual de álbumes."""
    Path(output_root).mkdir(parents=True, exist_ok=True)
    log.info("=" * 60)
    log.info("Iniciando descarga manual de álbumes")
    log.info(f"URLs      : {len(urls)}")
    log.info(f"Workers   : {workers}")
    log.info(f"Salida    : {output_root}")
    log.info(f"Progress  : {'respetar' if respect_progress else 'ignorar'}")
    log.info("=" * 60)

    if workers == 1:
        _run_sequential(
            urls,
            output_root=output_root,
            respect_progress=respect_progress,
        )
    else:
        _run_parallel(
            urls,
            workers=workers,
            output_root=output_root,
            respect_progress=respect_progress,
        )


# ─────────────────────────────────────────────────────────────────────────────
# Retry de fallidos
# ─────────────────────────────────────────────────────────────────────────────

def retry_failed(workers: int) -> None:
    failed = progress.get_failed()
    if not failed:
        log.info("No hay productos fallidos.")
        return

    log.info(f"Reintentando {len(failed)} productos fallidos...")
    urls = [e["url"] for e in failed]

    if workers == 1:
        for url in urls:
            result = process_one(url)
            log.info(f"{'[OK]' if result['status']=='ok' else '[FALLO]'} {url}")
            time.sleep(config.DELAY_BETWEEN_PRODUCTS)
    else:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futures = {ex.submit(process_one, u): u for u in urls}
            for future in as_completed(futures):
                result = future.result()
                log.info(f"{'[OK]' if result['status']=='ok' else '[FALLO]'} {result['url']}")


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scraper de camisetas de fútbol en Yupoo",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  python main.py                        # catálogo completo (recomendado)
  python main.py --workers 5            # 5 productos en paralelo
  python main.py --urls URL1 URL2        # descarga manual en carpeta de actualización
  python main.py --urls-file links.txt   # descarga manual desde archivo
  python main.py --update-folder         # catálogo completo en _actualizaciones/AAAA-MM-DD
  python main.py --mode search          # fallback /search/album (limitado)
  python main.py --discover-only        # solo lista URLs, no descarga
  python main.py --reset                # reinicia estado
  python main.py --retry-failed         # reintenta fallidos
        """
    )
    parser.add_argument(
        "--mode", choices=["categories", "search"], default="categories",
        help="Fuente del catálogo: 'categories' (completo) o 'search' (limitado a ~580)"
    )
    parser.add_argument(
        "--pages", type=int, default=config.MAX_PAGES,
        help=f"Máximo páginas por categoría (default: {config.MAX_PAGES}, solo aplica en modo 'search')"
    )
    parser.add_argument(
        "--workers", type=int, default=3,
        help="Número de productos en paralelo (default: 3, máximo recomendado: 6)"
    )
    parser.add_argument(
        "--urls", nargs="*", default=[],
        help="URLs de álbumes a descargar manualmente"
    )
    parser.add_argument(
        "--urls-file",
        help="Archivo .txt con una URL de álbum por línea (# permite comentarios)"
    )
    parser.add_argument(
        "--update-folder", action="store_true",
        help="Guarda esta corrida en E:\\tangoimagenes\\_actualizaciones\\FECHA"
    )
    parser.add_argument(
        "--update-label",
        help="Nombre personalizado para la carpeta dentro de _actualizaciones"
    )
    parser.add_argument(
        "--respect-progress", action="store_true",
        help="En modo manual, saltea URLs ya marcadas como procesadas"
    )
    parser.add_argument(
        "--reset", action="store_true",
        help="Borra el estado de progreso y empieza desde cero"
    )
    parser.add_argument(
        "--retry-failed", action="store_true",
        help="Reintenta solo los productos que fallaron"
    )
    parser.add_argument(
        "--discover-only", action="store_true",
        help="Solo descubre y lista URLs de álbumes, sin descargar imágenes"
    )
    args = parser.parse_args()

    if args.reset:
        progress.reset()
        log.info("Estado reiniciado.")

    manual_urls = _iter_manual_urls(args.urls, args.urls_file)
    if manual_urls:
        output_root = _update_output_root(args.update_label)
        run_manual(
            manual_urls,
            workers=args.workers,
            output_root=output_root,
            respect_progress=args.respect_progress,
        )
        return

    output_root = _update_output_root(args.update_label) if args.update_folder else None

    if args.retry_failed:
        retry_failed(workers=args.workers)
    else:
        run(
            mode=args.mode,
            max_pages=args.pages,
            workers=args.workers,
            discover_only=args.discover_only,
            output_root=output_root,
        )


if __name__ == "__main__":
    main()
