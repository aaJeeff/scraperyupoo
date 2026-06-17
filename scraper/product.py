"""
Scraper de producto individual.
Extrae:
  - Título del producto
  - URLs de imágenes reales, UNA por foto (sin repetir tamaños)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from scraper.browser import fetch_html
from utils.logger import get_logger
from utils.yupoo import dedupe_photo_urls, normalize_product_url

log = get_logger()

_IMG_SRC_ATTRS = ("src", "data-src", "data-original", "data-lazy-src", "data-origin-src")
_RE_PHOTO_URL = re.compile(
    r"https?://photo\.yupoo\.com/[^\"'\s<>]+?\.(?:jpg|jpeg|png|webp)",
    re.IGNORECASE,
)


@dataclass
class ProductData:
    url: str
    title: str
    image_urls: list[str]
    album_id: str = ""


def scrape_product(product_url: str) -> Optional[ProductData]:
    """
    Descarga la página del producto y extrae título + URLs de imágenes
    (una por foto, ya deduplicadas por hash de Yupoo).
    """
    url = normalize_product_url(product_url)
    html = fetch_html(url)
    if html is None:
        return None

    soup = BeautifulSoup(html, "html.parser")

    title = _extract_title(soup)
    raw_urls = _collect_raw_photo_urls(soup)
    image_urls = dedupe_photo_urls(raw_urls)
    log.debug(f"Título: {title} | fotos únicas: {len(image_urls)} (de {len(raw_urls)} urls)")

    if not image_urls:
        log.warning(f"Sin imágenes en álbum: {url}")

    album_id = ""
    m = re.search(r"/albums/(\d+)", url)
    if m:
        album_id = m.group(1)

    return ProductData(url=url, title=title, image_urls=image_urls, album_id=album_id)


def _extract_title(soup: BeautifulSoup) -> str:
    """Extrae el título del álbum desde la estructura de Yupoo."""
    for sel in (
        ".showalbumheader__gallerytitle",
        ".album__title",
        "h2 span",
        "h2",
        "h1",
    ):
        el = soup.select_one(sel)
        if el and el.get_text(strip=True):
            return el.get_text(strip=True)

    title_tag = soup.find("title")
    if title_tag and title_tag.text.strip():
        raw = title_tag.text.strip()
        parts = raw.split(" - ")
        return parts[0].strip() if len(parts) >= 2 else raw

    og = soup.find("meta", property="og:title")
    if og and og.get("content"):
        return og["content"].strip()

    return "Sin titulo"


def _collect_raw_photo_urls(soup: BeautifulSoup) -> list[str]:
    """Recopila URLs crudas de fotos en orden DOM, incluyendo scripts embebidos."""
    urls: list[str] = []

    containers = soup.select(".showalbum__children, .showalbum, .album__photos")
    scope = containers if containers else [soup]

    for root in scope:
        for img in root.find_all("img"):
            for attr in _IMG_SRC_ATTRS:
                val = img.get(attr, "")
                if val:
                    urls.append(val if val.startswith("http") else urljoin("https://photo.yupoo.com/", val))

        for a in root.find_all("a", href=True):
            href = a["href"]
            if "photo.yupoo.com" in href or re.search(r"\.(jpg|jpeg|png|webp)", href, re.I):
                urls.append(href if href.startswith("http") else urljoin("https://photo.yupoo.com/", href))

    for script in soup.find_all("script"):
        text = script.string or ""
        urls.extend(_RE_PHOTO_URL.findall(text))

    return urls
