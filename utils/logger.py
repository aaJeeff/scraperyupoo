"""Logger centralizado para todo el scraper."""

import logging
import sys
from pathlib import Path

import config


def get_logger(name: str = "scraper") -> logging.Logger:
    logger = logging.getLogger(name)

    if logger.handlers:
        return logger  # ya configurado

    logger.setLevel(logging.DEBUG)

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)-8s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Consola
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    # Archivo
    Path(config.LOG_FILE).parent.mkdir(parents=True, exist_ok=True)
    fh = logging.FileHandler(config.LOG_FILE, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger
