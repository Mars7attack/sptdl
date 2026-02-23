"""Tests for output path helpers."""

from __future__ import annotations

from pathlib import Path

from sptdl.paths import next_output_dir


def test_next_output_dir_returns_base_when_missing(tmp_path: Path):
    base = tmp_path / "output"
    assert next_output_dir(base) == base


def test_next_output_dir_increments_when_exists(tmp_path: Path):
    base = tmp_path / "output"
    base.mkdir()
    assert next_output_dir(base) == tmp_path / "output_1"


def test_next_output_dir_skips_taken_suffixes(tmp_path: Path):
    base = tmp_path / "output"
    base.mkdir()
    (tmp_path / "output_1").mkdir()
    (tmp_path / "output_2").mkdir()
    assert next_output_dir(base) == tmp_path / "output_3"


def test_next_output_dir_can_allow_existing(tmp_path: Path):
    base = tmp_path / "output"
    base.mkdir()
    assert next_output_dir(base, allow_existing=True) == base
