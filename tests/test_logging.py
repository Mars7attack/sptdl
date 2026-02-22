"""Tests for the logging setup module."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from sptdl.log import setup_logging


@pytest.fixture(autouse=True)
def _clean_sptdl_logger():
    """Remove all handlers from the sptdl logger between tests."""
    yield
    logger = logging.getLogger("sptdl")
    for handler in logger.handlers[:]:
        handler.close()
        logger.removeHandler(handler)


def test_setup_logging_creates_log_file(tmp_path):
    """setup_logging should create a log file and configure the sptdl logger."""
    setup_logging(tmp_path)
    log = logging.getLogger("sptdl.test_module")
    log.info("hello from test")

    # Flush handlers
    for h in logging.getLogger("sptdl").handlers:
        h.flush()

    log_file = tmp_path / "sptdl.log"
    assert log_file.exists()
    content = log_file.read_text()
    assert "hello from test" in content
    assert "sptdl.test_module" in content
    assert "INFO" in content


def test_setup_logging_debug_goes_to_file(tmp_path):
    """File handler should capture DEBUG even without explicit level arg."""
    setup_logging(tmp_path)
    log = logging.getLogger("sptdl.debug_test")
    log.debug("debug message")

    for h in logging.getLogger("sptdl").handlers:
        h.flush()

    content = (tmp_path / "sptdl.log").read_text()
    assert "debug message" in content


def test_setup_logging_format_includes_timestamp(tmp_path):
    """Log format should include a bracketed timestamp."""
    setup_logging(tmp_path)
    log = logging.getLogger("sptdl.fmt_test")
    log.info("fmt check")

    for h in logging.getLogger("sptdl").handlers:
        h.flush()

    content = (tmp_path / "sptdl.log").read_text()
    import re
    assert re.search(r"\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", content)


def test_setup_logging_idempotent(tmp_path):
    """Calling setup_logging twice should not duplicate handlers."""
    setup_logging(tmp_path)
    setup_logging(tmp_path)
    logger = logging.getLogger("sptdl")
    file_handlers = [h for h in logger.handlers
                     if isinstance(h, logging.FileHandler)]
    assert len(file_handlers) == 1


def test_log_module_names_all_present(tmp_path):
    """All instrumented modules should produce log output under the sptdl namespace."""
    setup_logging(tmp_path)

    modules = [
        "sptdl.pipeline",
        "sptdl.spotify_client",
        "sptdl.downloader",
        "sptdl.tagger",
        "sptdl.matcher",
        "sptdl.analyzer",
        "sptdl.ai_sorter",
        "sptdl.state_store",
    ]
    for mod in modules:
        logging.getLogger(mod).info("probe from %s", mod)

    for h in logging.getLogger("sptdl").handlers:
        h.flush()

    content = (tmp_path / "sptdl.log").read_text()
    for mod in modules:
        assert mod in content, f"Expected {mod} in log file"
