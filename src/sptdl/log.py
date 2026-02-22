"""Centralized logging configuration for spt-dl."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOG_FORMAT = "[%(asctime)s] [%(name)s] [%(levelname)-5s] %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_MAX_BYTES = 5 * 1024 * 1024  # 5 MB
_BACKUP_COUNT = 4  # keep 4 old files + current = 5 total


def setup_logging(output_dir: Path) -> None:
    """Configure the ``sptdl`` logger hierarchy with a rotating file handler.

    The file handler always logs at DEBUG level so every detail is captured
    for post-mortem diagnosis.  Call this once at startup (CLI or TUI).
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("sptdl")

    # Prevent duplicate handlers on repeated calls
    if any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        return

    logger.setLevel(logging.DEBUG)

    handler = RotatingFileHandler(
        output_dir / "sptdl.log",
        maxBytes=_MAX_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))

    logger.addHandler(handler)
