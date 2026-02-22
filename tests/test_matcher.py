"""Tests for the matcher module."""

from __future__ import annotations

from pathlib import Path

import pytest

from sptdl.matcher import (
    MATCH_THRESHOLD,
    find_best_match,
    match_tracks_to_files,
    normalize,
    score_match,
    strip_youtube_noise,
)
from sptdl.models import TrackRecord


# ── normalize ──────────────────────────────────────────────────────


def test_normalize_basic():
    assert normalize("Hello World") == "hello world"


def test_normalize_accents():
    assert normalize("Résumé Café") == "resume cafe"


def test_normalize_feat_variants():
    assert "feat" in normalize("Song feat. Artist")
    assert "feat" in normalize("Song ft. Artist")
    assert "feat" in normalize("Song featuring Artist")


def test_normalize_punctuation():
    result = normalize("Don't Stop (The Music)")
    assert "'" not in result
    assert "(" not in result


def test_normalize_ampersand():
    assert normalize("Tom & Jerry") == "tom jerry"


# ── strip_youtube_noise ────────────────────────────────────────────


def test_strip_official_video():
    assert "My Song" in strip_youtube_noise("My Song (Official Video)")


def test_strip_official_music_video():
    assert "My Song" in strip_youtube_noise("My Song [Official Music Video]")


def test_strip_clip_officiel():
    assert "Ma Chanson" in strip_youtube_noise("Ma Chanson (Clip Officiel)")


def test_strip_audio():
    assert "Track" in strip_youtube_noise("Track (Audio)")


def test_no_noise_unchanged():
    assert strip_youtube_noise("Just a Normal Title") == "Just a Normal Title"


# ── score_match ────────────────────────────────────────────────────


def _make_track(title: str, artists: list[str] | None = None) -> TrackRecord:
    return TrackRecord(
        track_uri=f"spotify:track:test",
        title=title,
        artists=artists or ["Test Artist"],
    )


def test_exact_match_high_score():
    track = _make_track("Stayin' Alive", ["Bee Gees"])
    score = score_match(track, "Bee Gees - Stayin' Alive.mp3")
    assert score > 0.7


def test_no_match_low_score():
    track = _make_track("Bohemian Rhapsody", ["Queen"])
    score = score_match(track, "Daft Punk - Around The World.opus")
    assert score < MATCH_THRESHOLD


def test_youtube_noise_stripped():
    track = _make_track("Hot Stuff", ["Donna Summer"])
    score_clean = score_match(track, "Donna Summer - Hot Stuff.mp3")
    score_noisy = score_match(
        track, "Donna Summer - Hot Stuff (Official Video).mp3"
    )
    # Should both be above threshold
    assert score_clean > MATCH_THRESHOLD
    assert score_noisy > MATCH_THRESHOLD


def test_remaster_variant():
    track = _make_track("September - Remastered", ["Earth, Wind & Fire"])
    score = score_match(track, "Earth Wind Fire September.opus")
    assert score > MATCH_THRESHOLD


# ── find_best_match ────────────────────────────────────────────────


def test_find_best_match_found():
    track = _make_track("Stayin' Alive", ["Bee Gees"])
    files = {
        "random_track.mp3",
        "Bee Gees - Stayin' Alive.mp3",
        "some_other_song.opus",
    }
    match_name, score = find_best_match(track, files)
    assert match_name == "Bee Gees - Stayin' Alive.mp3"
    assert score > MATCH_THRESHOLD


def test_find_best_match_not_found():
    track = _make_track("Nonexistent Song", ["Nobody"])
    files = {
        "Daft Punk - Around The World.opus",
        "Queen - Bohemian Rhapsody.mp3",
    }
    match_name, score = find_best_match(track, files)
    assert match_name is None
    assert score < MATCH_THRESHOLD


def test_match_tracks_to_files_missing_audio_dir(tmp_path: Path):
    track = _make_track("Stayin' Alive", ["Bee Gees"])
    missing_dir = tmp_path / "does-not-exist"
    results = match_tracks_to_files([track], missing_dir)
    assert track.track_uri in results
    assert results[track.track_uri].status == "failed"
    assert "Audio directory not found" in results[track.track_uri].error
