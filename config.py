"""
Configuración centralizada del scraper.
Editá BASE_URL con la URL del catálogo que querés scrapear.
"""

# ── URL base del sitio ──────────────────────────────────────────────────────
BASE_URL = "https://minkang.x.yupoo.com"          # ← Cambiá si el usuario es distinto
CATALOG_SEARCH = BASE_URL + "/search/album?page="  # paginación

# ── Scraping ────────────────────────────────────────────────────────────────
MAX_PAGES        = 50       # máximo de páginas a escanear
REQUEST_TIMEOUT  = 15       # segundos por request
RETRY_ATTEMPTS   = 3        # reintentos ante fallo
RETRY_DELAY      = 2.0      # segundos entre reintentos
DELAY_BETWEEN_PRODUCTS = 1.0  # pausa entre productos (ser amable con el servidor)

# ── Salida (disco E:) ───────────────────────────────────────────────────────
STORAGE_ROOT  = r"E:\tangoimagenes"
OUTPUT_DIR    = STORAGE_ROOT
PROGRESS_FILE = STORAGE_ROOT + r"\progress.json"
LOG_FILE      = STORAGE_ROOT + r"\scraper.log"
HASH_STORE_FILE = STORAGE_ROOT + r"\image_hashes.json"
MANIFEST_FILE   = STORAGE_ROOT + r"\_manifest.jsonl"   # album_id, url, title, carpeta


def ensure_storage_dirs() -> None:
    """Crea la carpeta raíz en E: si no existe."""
    from pathlib import Path
    Path(STORAGE_ROOT).mkdir(parents=True, exist_ok=True)

# ── Clasificación ───────────────────────────────────────────────────────────
# Categorías de primer nivel: "Selecciones" o "Clubes"
USE_CATEGORY_PREFIX = True   # True → /Selecciones/Argentina/2022/
                              # False → /Argentina/2022/
NO_YEAR_FOLDER = "General"   # carpeta cuando el título no trae año

# ── Headers para parecer un navegador real ──────────────────────────────────
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-AR,es;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}
