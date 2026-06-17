"""
catalog.py — Descubrimiento completo del catálogo de Yupoo.

ESTRATEGIA CORRECTA:
  El endpoint /search/album?page=N solo expone ~5 páginas (~580 productos).
  El catálogo completo vive bajo /categories → subcategorías → álbumes.

Flujo:
  1. GET /categories                → extraer todas las categorías y subcategorías
  2. Para cada subcategoría         → paginar todas sus páginas (?page=N)
  3. Para cada página               → extraer links /albums/XXXXXXX
  4. Deduplicar globalmente y yield

Resultado: acceso a los 7000+ productos reales del catálogo.
"""

import re
import time
from collections import deque
from typing import Iterator
from urllib.parse import urljoin, urlparse, parse_qs, urlencode, urlunparse

from bs4 import BeautifulSoup

import config
from scraper.browser import fetch_html
from utils.logger import get_logger

log = get_logger()

# ── Selectores CSS conocidos de Yupoo ────────────────────────────────────────
# Clase de número de página en paginación
_RE_PAGINATION = re.compile(r'pagination', re.I)
_RE_PAGE_PARAM = re.compile(r'[?&]page=(\d+)')


# ─────────────────────────────────────────────────────────────────────────────
# Punto de entrada principal
# ─────────────────────────────────────────────────────────────────────────────

def iter_product_urls() -> Iterator[str]:
    """
    Generador que yield-ea URLs únicas de álbumes del catálogo completo.
    Recorre categorías → subcategorías → páginas → álbumes.
    """
    seen_albums:     set[str] = set()
    seen_categories: set[str] = set()

    # 1. Obtener árbol de categorías
    category_urls = _discover_categories(seen_categories)
    log.info(f"Categorías/subcategorías encontradas: {len(category_urls)}")

    total_albums = 0

    # 2. Para cada categoría, paginar y extraer álbumes
    for cat_url in category_urls:
        cat_label = _url_label(cat_url)
        albums_in_cat = 0

        for page_num in range(1, config.MAX_PAGES + 1):
            page_url = _set_page(cat_url, page_num)
            html = fetch_html(page_url)
            if html is None:
                log.warning(f"  No se pudo obtener {page_url}, saltando.")
                break

            soup = BeautifulSoup(html, "html.parser")
            albums_on_page = _extract_album_urls(soup, seen_albums)

            for album_url in albums_on_page:
                albums_in_cat += 1
                total_albums += 1
                yield album_url

            log.debug(f"  [{cat_label}] pág {page_num}: {len(albums_on_page)} álbumes nuevos")

            # Si la página no tiene álbumes, llegamos al final de esta categoría
            if not albums_on_page:
                break

            # Detectar si hay más páginas
            max_page = _detect_max_page(soup, page_url)
            if max_page and page_num >= max_page:
                log.debug(f"  [{cat_label}] última página: {page_num}/{max_page}")
                break

            time.sleep(0.3)  # pausa cortés entre páginas

        if albums_in_cat:
            log.info(f"  [{cat_label}] → {albums_in_cat} álbumes")

    log.info(f"Total álbumes descubiertos: {total_albums}")


# ─────────────────────────────────────────────────────────────────────────────
# Descubrimiento de categorías
# ─────────────────────────────────────────────────────────────────────────────

def _discover_categories(seen: set[str]) -> list[str]:
    """
    Scrapea /categories para obtener todas las categorías y subcategorías.
    Devuelve lista de URLs de subcategorías hoja (las que contienen álbumes).
    """
    root_url = config.BASE_URL + "/categories"
    log.info(f"Descubriendo categorías desde: {root_url}")

    # BFS sobre el árbol de categorías
    queue:    deque[str] = deque([root_url])
    leaf_categories: list[str] = []   # las que contienen álbumes

    while queue:
        url = queue.popleft()
        if url in seen:
            continue
        seen.add(url)

        html = fetch_html(url)
        if html is None:
            log.warning(f"  No se pudo obtener categoría: {url}")
            continue

        soup = BeautifulSoup(html, "html.parser")

        # Extraer subcategorías de esta página
        sub_cats  = _extract_category_links(soup)
        sub_new   = [u for u in sub_cats if u not in seen]

        # Extraer álbumes directos (algunas categorías hoja tienen álbumes)
        albums = _extract_album_urls(soup, set())  # solo para detectar si hay álbumes

        if albums:
            # Esta categoría tiene álbumes directos → es hoja
            leaf_categories.append(url)
            log.debug(f"  Hoja con álbumes: {_url_label(url)}")

        for sub_url in sub_new:
            queue.append(sub_url)
            # También las añadimos como posibles hojas (las procesamos más adelante)
            if sub_url not in seen:
                leaf_categories.append(sub_url)

        time.sleep(0.2)

    # Deduplicar manteniendo orden
    seen_final: set[str] = set()
    result: list[str] = []
    for u in leaf_categories:
        if u not in seen_final:
            seen_final.add(u)
            result.append(u)

    return result


def _extract_category_links(soup: BeautifulSoup) -> list[str]:
    """Extrae links de /categories/XXXXX de la página actual."""
    links: list[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        # Patrón: /categories/NÚMERO (con o sin ?isSubCate=true)
        if re.search(r'/categories/\d+', href):
            full = urljoin(config.BASE_URL, href)
            # Normalizar: quitar isSubCate y page para deduplicar
            full = _normalize_category_url(full)
            links.append(full)
    return links


def _normalize_category_url(url: str) -> str:
    """
    Normaliza la URL de categoría eliminando solo el parámetro 'page'.
    PRESERVA ?isSubCate=true — sin él las subcategorías devuelven 404.
    """
    parsed = urlparse(url)
    # Reconstruir query sin 'page', pero manteniendo isSubCate y otros
    params = {}
    if parsed.query:
        for part in parsed.query.split("&"):
            if "=" in part:
                k, v = part.split("=", 1)
                if k != "page":
                    params[k] = v
            elif part and part != "page":
                params[part] = ""
    query = "&".join(f"{k}={v}" if v else k for k, v in params.items())
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, '', query, ''))


# ─────────────────────────────────────────────────────────────────────────────
# Extracción de álbumes de una página de categoría
# ─────────────────────────────────────────────────────────────────────────────

def _extract_album_urls(soup: BeautifulSoup, seen: set[str]) -> list[str]:
    """Extrae URLs nuevas de álbumes (/albums/XXXXXXX) del HTML."""
    found: list[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/albums/" not in href:
            continue
        full = urljoin(config.BASE_URL, href)
        # Normalizar: quitar fragmento; preservar query (uid, etc.) o añadir uid=1
        full = full.split("#")[0].rstrip("/")
        parsed = urlparse(full)
        if not parsed.query:
            # Yupoo requiere ?uid=1 en muchos álbumes; sin él puede dar 404
            full = full + "?uid=1"
        # Clave de deduplicación = solo path (sin query)
        dedup_key = parsed.scheme + "://" + parsed.netloc + parsed.path.rstrip("/")
        if dedup_key not in seen:
            seen.add(dedup_key)
            found.append(full)
    return found


# ─────────────────────────────────────────────────────────────────────────────
# Paginación
# ─────────────────────────────────────────────────────────────────────────────

def _set_page(url: str, page: int) -> str:
    """Añade o reemplaza el parámetro ?page=N en la URL."""
    parsed = urlparse(url)
    # Reconstruir query
    params: dict[str, str] = {}
    if parsed.query:
        for part in parsed.query.split("&"):
            if "=" in part:
                k, v = part.split("=", 1)
                if k != "page":
                    params[k] = v
    if page > 1:
        params["page"] = str(page)
    query = urlencode(params)
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, '', query, ''))


def _detect_max_page(soup: BeautifulSoup, current_url: str) -> int | None:
    """
    Detecta el número máximo de páginas de la paginación.
    Yupoo usa selector .pagination__number o similar.
    """
    # Buscar todos los números de página en links de paginación
    page_nums: list[int] = []

    for a in soup.find_all("a", href=True):
        href = a["href"]
        m = _RE_PAGE_PARAM.search(href)
        if m:
            try:
                page_nums.append(int(m.group(1)))
            except ValueError:
                pass

    # También buscar en texto de elementos con clase pagination
    for el in soup.find_all(class_=_RE_PAGINATION):
        for m in re.finditer(r'\b(\d+)\b', el.get_text()):
            try:
                n = int(m.group(1))
                if 1 < n < 1000:  # número de página plausible
                    page_nums.append(n)
            except ValueError:
                pass

    return max(page_nums) if page_nums else None


# ─────────────────────────────────────────────────────────────────────────────
# Utilidades
# ─────────────────────────────────────────────────────────────────────────────

def _url_label(url: str) -> str:
    """Etiqueta corta para logs."""
    return urlparse(url).path.split("/")[-1] or url


# ─────────────────────────────────────────────────────────────────────────────
# Modo legado: /search/album paginado (como fallback o para tiendas sin /categories)
# ─────────────────────────────────────────────────────────────────────────────

def iter_product_urls_search(max_pages: int = config.MAX_PAGES) -> Iterator[str]:
    """
    Fallback: itera por /search/album?page=N.
    Útil si la tienda no tiene /categories organizado.
    ADVERTENCIA: Yupoo puede limitar a ~5 páginas en esta vista.
    """
    seen: set[str] = set()

    for page_num in range(1, max_pages + 1):
        url = config.CATALOG_SEARCH + str(page_num)
        log.info(f"[search] Escaneando página {page_num}: {url}")

        html = fetch_html(url)
        if html is None:
            break

        soup = BeautifulSoup(html, "html.parser")
        albums = _extract_album_urls(soup, seen)

        for u in albums:
            yield u

        log.info(f"  → {len(albums)} álbumes nuevos en página {page_num}")

        if not albums:
            log.info(f"Página {page_num} vacía. Fin.")
            break
