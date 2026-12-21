"""Structured logging setup for SentriX AI backend."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from app.config import PROJECT_ROOT

LOG_DIR = PROJECT_ROOT / "data" / "logs"


def get_logger(name: str = "sentrix") -> logging.Logger:
    """Configure and return a structured logger without exposing secrets."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    logger.addHandler(console)

    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(LOG_DIR / "sentrix-backend.log", encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except OSError:
        pass

    logger.propagate = False
    return logger
