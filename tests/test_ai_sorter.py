"""Tests for the AI sorter response parsing and heuristic sort."""

from __future__ import annotations

import json

import pytest

from sptdl.ai_sorter import (
    _coerce_provider_track,
    _parse_ai_response,
    build_sort_prompt,
    heuristic_sort,
    sort_tracks_ai,
)
from sptdl.models import AudioFeatures, DJProfile, SortDecision, TrackRecord


# ── Helpers ────────────────────────────────────────────────────────


def _make_track(uri: str, title: str, artists: list[str] | None = None) -> TrackRecord:
    return TrackRecord(
        track_uri=uri,
        title=title,
        artists=artists or ["Artist"],
    )


def _make_profile() -> DJProfile:
    return DJProfile(
        name="test",
        description="Test profile",
        system_prompt="Sort for testing",
        buckets=["a", "b"],
        energy_curve="ascending",
    )


# ── _parse_ai_response ────────────────────────────────────────────


def test_parse_valid_array():
    data = [
        {
            "track_uri": "spotify:track:1",
            "rank": 1,
            "target_bucket": "a",
            "transition_note": "smooth",
            "ai_reason": "energy match",
            "confidence": 0.9,
        }
    ]
    decisions = _parse_ai_response(json.dumps(data), "test")
    assert len(decisions) == 1
    assert decisions[0].track_uri == "spotify:track:1"
    assert decisions[0].rank == 1
    assert decisions[0].confidence == 0.9
    assert decisions[0].provider_used == "test"


def test_parse_wrapped_in_tracks_key():
    data = {
        "tracks": [
            {
                "track_uri": "spotify:track:1",
                "rank": 1,
                "target_bucket": "b",
                "transition_note": "",
                "ai_reason": "test",
                "confidence": 0.8,
            }
        ]
    }
    decisions = _parse_ai_response(json.dumps(data), "claude")
    assert len(decisions) == 1
    assert decisions[0].target_bucket == "b"


def test_parse_with_markdown_fences():
    text = """```json
[{"track_uri": "spotify:track:1", "rank": 1, "target_bucket": "a",
  "transition_note": "", "ai_reason": "", "confidence": 0.5}]
```"""
    decisions = _parse_ai_response(text, "gemini")
    assert len(decisions) == 1


def test_parse_invalid_json():
    decisions = _parse_ai_response("not valid json {{{", "test")
    assert decisions == []


def test_parse_empty_array():
    decisions = _parse_ai_response("[]", "test")
    assert decisions == []


def test_parse_missing_fields_uses_defaults():
    data = [{"track_uri": "spotify:track:1"}]
    decisions = _parse_ai_response(json.dumps(data), "test")
    assert len(decisions) == 1
    assert decisions[0].rank == 0
    assert decisions[0].confidence == 0.0


# ── heuristic_sort ─────────────────────────────────────────────────


def test_heuristic_sort_ascending_energy():
    tracks = [
        _make_track("uri:1", "High Energy"),
        _make_track("uri:2", "Low Energy"),
        _make_track("uri:3", "Mid Energy"),
    ]
    features = {
        "uri:1": AudioFeatures(energy=0.9, danceability=0.8, bpm=130),
        "uri:2": AudioFeatures(energy=0.2, danceability=0.3, bpm=90),
        "uri:3": AudioFeatures(energy=0.5, danceability=0.5, bpm=110),
    }
    profile = _make_profile()  # ascending

    decisions = heuristic_sort(tracks, features, profile)
    assert len(decisions) == 3
    # Ascending: lowest energy first
    assert decisions[0].rank == 1
    assert decisions[0].track_uri == "uri:2"
    assert decisions[2].track_uri == "uri:1"
    assert all(d.provider_used == "heuristic" for d in decisions)


def test_heuristic_sort_assigns_buckets():
    tracks = [_make_track(f"uri:{i}", f"Track {i}") for i in range(4)]
    features = {
        f"uri:{i}": AudioFeatures(energy=i * 0.25, danceability=0.5, bpm=120)
        for i in range(4)
    }
    profile = _make_profile()  # has 2 buckets: ["a", "b"]

    decisions = heuristic_sort(tracks, features, profile)
    assert len(decisions) == 4
    # First 2 tracks should be in bucket "a", last 2 in bucket "b"
    buckets = [d.target_bucket for d in decisions]
    assert "a" in buckets
    assert "b" in buckets


# ── build_sort_prompt ──────────────────────────────────────────────


def test_build_sort_prompt_contains_key_elements():
    tracks = [_make_track("uri:1", "Test Song", ["DJ Test"])]
    features = {"uri:1": AudioFeatures(bpm=128, energy=0.8)}
    profile = _make_profile()

    prompt = build_sort_prompt(tracks, features, profile)
    assert "test" in prompt.lower()
    assert "Test Song" in prompt
    assert "ascending" in prompt or "libre" in prompt
    assert "JSON" in prompt


def test_coerce_provider_track_accepts_uri_fallback():
    track, feat = _coerce_provider_track({
        "uri": "spotify:track:abc",
        "title": "Song",
        "artists": ["Artist"],
        "bpm": 124,
        "energy": 0.7,
        "danceability": 0.8,
    })
    assert track.track_uri == "spotify:track:abc"
    assert feat.bpm == 124
    assert feat.energy == 0.7


def test_sort_tracks_ai_uses_track_uri_payload(monkeypatch):
    tracks = [_make_track("spotify:track:1", "Song One")]
    features = {"spotify:track:1": AudioFeatures(bpm=123, energy=0.6, danceability=0.7)}
    profile = _make_profile()

    class FakeProvider:
        def __init__(self):
            self.seen = None

        def sort_tracks(self, payload, profile, style_prompt):  # noqa: ANN001
            self.seen = payload
            return [
                SortDecision(
                    track_uri="spotify:track:1",
                    rank=1,
                    target_bucket="a",
                    transition_note="",
                    ai_reason="ok",
                    confidence=0.9,
                    provider_used="fake",
                )
            ]

    provider = FakeProvider()
    monkeypatch.setattr(
        "sptdl.ai_sorter._get_provider",
        lambda _: (provider, "fake"),
    )

    decisions = sort_tracks_ai(tracks, features, profile, provider_name="gemini")
    assert len(decisions) == 1
    assert provider.seen is not None
    assert provider.seen[0]["track_uri"] == "spotify:track:1"
