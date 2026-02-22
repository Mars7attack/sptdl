"""Tests for CSV and M3U exporters."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from sptdl.exporters.csv_export import export_csv
from sptdl.exporters.m3u import export_m3u, _sanitize_filename
from sptdl.models import (
    AudioFeatures,
    DownloadResult,
    SortDecision,
    TrackRecord,
)


# ── Fixtures ───────────────────────────────────────────────────────


@pytest.fixture
def sample_tracks() -> list[TrackRecord]:
    return [
        TrackRecord(
            track_uri="uri:1",
            title="Song One",
            artists=["Artist A"],
            duration_ms=180000,
        ),
        TrackRecord(
            track_uri="uri:2",
            title="Song Two",
            artists=["Artist B", "Artist C"],
            duration_ms=240000,
        ),
    ]


@pytest.fixture
def sample_decisions() -> list[SortDecision]:
    return [
        SortDecision(
            track_uri="uri:2",
            rank=1,
            target_bucket="opener",
            transition_note="Start with energy",
            ai_reason="Good opener",
            confidence=0.9,
        ),
        SortDecision(
            track_uri="uri:1",
            rank=2,
            target_bucket="peak",
            transition_note="Build from previous",
            ai_reason="Peak energy",
            confidence=0.85,
        ),
    ]


@pytest.fixture
def sample_features() -> dict[str, AudioFeatures]:
    return {
        "uri:1": AudioFeatures(bpm=128, energy=0.8, key_estimate="Am"),
        "uri:2": AudioFeatures(bpm=122, energy=0.6, key_estimate="Cm"),
    }


@pytest.fixture
def sample_downloads(tmp_path: Path, sample_tracks: list[TrackRecord]) -> dict[str, DownloadResult]:
    # Create fake audio files
    f1 = tmp_path / "song_one.opus"
    f1.write_text("fake audio")
    f2 = tmp_path / "song_two.opus"
    f2.write_text("fake audio")

    return {
        "uri:1": DownloadResult(
            track=sample_tracks[0],
            local_path=f1,
            status="completed",
        ),
        "uri:2": DownloadResult(
            track=sample_tracks[1],
            local_path=f2,
            status="completed",
        ),
    }


# ── CSV Export ─────────────────────────────────────────────────────


def test_export_csv_creates_file(
    tmp_path, sample_decisions, sample_tracks, sample_features, sample_downloads
):
    out = tmp_path / "output" / "set.csv"
    result = export_csv(
        sample_decisions, sample_tracks, sample_features, sample_downloads, out
    )
    assert result == out
    assert out.exists()


def test_export_csv_correct_columns(
    tmp_path, sample_decisions, sample_tracks, sample_features, sample_downloads
):
    out = tmp_path / "set.csv"
    export_csv(
        sample_decisions, sample_tracks, sample_features, sample_downloads, out
    )

    with open(out, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        assert "set_order" in reader.fieldnames
        assert "bucket" in reader.fieldnames
        assert "track" in reader.fieldnames
        assert "ai_reason" in reader.fieldnames
        assert "file_path" in reader.fieldnames


def test_export_csv_sorted_by_rank(
    tmp_path, sample_decisions, sample_tracks, sample_features, sample_downloads
):
    out = tmp_path / "set.csv"
    export_csv(
        sample_decisions, sample_tracks, sample_features, sample_downloads, out
    )

    with open(out, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    assert len(rows) == 2
    assert rows[0]["set_order"] == "1"
    assert rows[0]["track"] == "Song Two"
    assert rows[1]["set_order"] == "2"
    assert rows[1]["track"] == "Song One"


def test_export_csv_mix_hints(
    tmp_path, sample_decisions, sample_tracks, sample_features, sample_downloads
):
    out = tmp_path / "set.csv"
    export_csv(
        sample_decisions, sample_tracks, sample_features, sample_downloads, out
    )

    with open(out, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    # First track's mix_in is its own transition_note
    assert rows[0]["mix_in_hint"] == "Start with energy"
    # First track's mix_out is the next track's transition_note
    assert rows[0]["mix_out_hint"] == "Build from previous"
    # Last track's mix_out is empty
    assert rows[1]["mix_out_hint"] == ""


# ── M3U Export ─────────────────────────────────────────────────────


def test_export_m3u_creates_file(
    tmp_path, sample_decisions, sample_tracks, sample_downloads
):
    out = tmp_path / "playlist.m3u8"
    path, included, skipped = export_m3u(
        sample_decisions, sample_tracks, sample_downloads, out
    )
    assert path == out
    assert out.exists()
    assert included == 2
    assert skipped == 0


def test_export_m3u_format(
    tmp_path, sample_decisions, sample_tracks, sample_downloads
):
    out = tmp_path / "playlist.m3u8"
    export_m3u(sample_decisions, sample_tracks, sample_downloads, out)

    content = out.read_text(encoding="utf-8")
    assert content.startswith("#EXTM3U\n")
    assert "#EXTINF:240,Artist B; Artist C - Song Two" in content
    assert "#EXTINF:180,Artist A - Song One" in content


def test_export_m3u_skips_missing_files(
    tmp_path, sample_decisions, sample_tracks
):
    # Make a download result with nonexistent path
    downloads = {
        "uri:1": DownloadResult(
            track=sample_tracks[0],
            local_path=tmp_path / "nonexistent.opus",
            status="completed",
        ),
        "uri:2": DownloadResult(
            track=sample_tracks[1],
            local_path=None,
            status="failed",
        ),
    }
    out = tmp_path / "playlist.m3u8"
    path, included, skipped = export_m3u(
        sample_decisions, sample_tracks, downloads, out
    )
    assert included == 0
    assert skipped == 2


# ── _sanitize_filename ─────────────────────────────────────────────


def test_sanitize_removes_slashes():
    assert _sanitize_filename("path/to/bucket") == "path_to_bucket"


def test_sanitize_removes_colons():
    assert _sanitize_filename("bucket:name") == "bucket_name"


def test_sanitize_empty_returns_default():
    assert _sanitize_filename("") == "default"
