"""
Sesión HTTP centralizada con reintentos automáticos,
headers de navegador y manejo de errores.
"""

import time
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import config
from utils.logger import get_logger

log = get_logger()


def build_session() -> requests.Session:
    """Crea una sesión con retry automático en errores 5xx y de red."""
    session = requests.Session()
    session.headers.update(config.HEADERS)

    retry = Retry(
        total=config.RETRY_ATTEMPTS,
        backoff_factor=config.RETRY_DELAY,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "HEAD"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


# Sesión global reutilizable
_session: Optional[requests.Session] = None


def get_session() -> requests.Session:
    global _session
    if _session is None:
        _session = build_session()
    return _session


def fetch_html(url: str, retries: int = config.RETRY_ATTEMPTS) -> Optional[str]:
    """Descarga HTML de una URL. Devuelve None si falla definitivamente."""
    session = get_session()
    for attempt in range(1, retries + 1):
        try:
            resp = session.get(url, timeout=config.REQUEST_TIMEOUT)
            resp.raise_for_status()
            return resp.text
        except requests.RequestException as e:
            log.warning(f"[Intento {attempt}/{retries}] Error en {url}: {e}")
            if attempt < retries:
                time.sleep(config.RETRY_DELAY * attempt)
    log.error(f"Fallo definitivo al obtener: {url}")
    return None


def fetch_bytes(url: str, retries: int = config.RETRY_ATTEMPTS, referer: str = "") -> Optional[bytes]:
    """Descarga bytes (imagen). Devuelve None si falla definitivamente.
    Pasar referer=URL_del_album evita 403 en servidores que lo requieren."""
    session = get_session()
    headers = {"Referer": referer} if referer else {}
    for attempt in range(1, retries + 1):
        try:
            resp = session.get(url, timeout=config.REQUEST_TIMEOUT, headers=headers)
            resp.raise_for_status()
            return resp.content
        except requests.RequestException as e:
            log.warning(f"[Intento {attempt}/{retries}] Error imagen {url}: {e}")
            if attempt < retries:
                time.sleep(config.RETRY_DELAY * attempt)
    log.error(f"Fallo definitivo al descargar imagen: {url}")
    return None
