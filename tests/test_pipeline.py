"""Tests for pipeline flow behavior."""

from __future__ import annotations

import csv
from pathlib import Path

from sptdl.pipeline import run_pipeline


def _write_min_csv(path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Track Name", "Artist Name(s)", "Playlist"])
        writer.writerow(["Song A", "Artist A", "P1"])


def test_run_pipeline_dry_run_reaches_analyze_phase(tmp_path: Path, capsys):
    csv_path = tmp_path / "tracks.csv"
    _write_min_csv(csv_path)

    run_pipeline(
        csv_path=csv_path,
        out_dir=tmp_path / "out",
        no_ai=True,
        dry_run=True,
    )

    captured = capsys.readouterr()
    assert "Phase 3: Analyse + Tri" in captured.out
