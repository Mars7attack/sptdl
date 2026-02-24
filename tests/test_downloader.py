"""Tests for downloader YouTube Music query building and utilities."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote_plus

from sptdl.downloader import (
    _YTMUSIC_MATCH_THRESHOLD,
    _YTMUSIC_SEARCH_BASE,
    _available_js_runtimes,
    _build_ytmusic_search_url,
    _build_ytmusic_watch_url,
    _build_search_queries,
    _download_single,
    _find_existing_file,
    _rank_candidates,
    _sanitize_error_text,
    _score_candidate,
    _strip_featured_suffix,
)
from sptdl.models import TrackRecord


def _make_track(
    title: str = "Test Song",
    artists: list[str] | None = None,
    track_uri: str = "spotify:track:abc123",
    isrc: str | None = None,
    duration_ms: int = 180000,
) -> TrackRecord:
    return TrackRecord(
        track_uri=track_uri,
        isrc=isrc,
        title=title,
        artists=artists if artists is not None else ["Test Artist"],
        duration_ms=duration_ms,
    )


# -- URL helpers ----------------------------------------------------


def test_build_ytmusic_search_url_has_songs_fragment():
    query = "Blinding Lights The Weeknd"
    url = _build_ytmusic_search_url(query)
    assert url.startswith(_YTMUSIC_SEARCH_BASE)
    assert "#songs" in url
    assert quote_plus(query) in url


def test_build_ytmusic_watch_url():
    assert _build_ytmusic_watch_url("abc123") == "https://music.youtube.com/watch?v=abc123"


# -- _build_search_queries -----------------------------------------


def test_queries_use_ytmusic_urls_only():
    track = _make_track(title="Blinding Lights", artists=["The Weeknd"])
    queries = _build_search_queries(track)
    assert len(queries) == 2
    for query in queries:
        assert query.startswith(_YTMUSIC_SEARCH_BASE)
        assert "#songs" in query
        assert "ytsearch" not in query
        assert "ytmsearch" not in query


def test_queries_prioritize_isrc():
    track = _make_track(
        title="Around The World",
        artists=["Daft Punk"],
        isrc="FRZ110800020",
    )
    queries = _build_search_queries(track)
    assert quote_plus("FRZ110800020 Around The World Daft Punk") in queries[0]


def test_queries_encode_special_chars():
    track = _make_track(title="MON BÉBÉ (Remix)")
    queries = _build_search_queries(track)
    assert quote_plus("MON BÉBÉ (Remix) Test Artist") in queries[0]


def test_queries_dedupe_when_single_artist():
    track = _make_track(title="One More Time", artists=["Daft Punk"])
    queries = _build_search_queries(track)
    assert len(queries) == 2


def test_queries_include_feature_stripped_title_variant():
    track = _make_track(
        title="WUSYANAME (feat. Youngboy Never Broke Again & Ty Dolla $ign)",
        artists=["Tyler, The Creator", "YoungBoy Never Broke Again", "Ty Dolla $ign"],
    )
    queries = _build_search_queries(track)
    assert any("WUSYANAME+Tyler%2C+The+Creator" in query for query in queries)


def test_strip_featured_suffix_variants():
    assert _strip_featured_suffix("Track (feat. Artist)") == "Track"
    assert _strip_featured_suffix("Track ft. Artist") == "Track"


# -- Scoring --------------------------------------------------------


def test_scoring_prefers_official_song_over_live_clip():
    track = _make_track(title="Stayin Alive", artists=["Bee Gees"], duration_ms=240000)
    official = {
        "id": "a1",
        "title": "Stayin' Alive",
        "uploader": "Bee Gees - Topic",
        "channel": "Bee Gees - Topic",
        "duration": 240,
    }
    live_clip = {
        "id": "b1",
        "title": "Stayin' Alive (Live Clip)",
        "uploader": "Random Live Channel",
        "channel": "Random Live Channel",
        "duration": 240,
    }
    assert _score_candidate(track, official) > _score_candidate(track, live_clip)


def test_scoring_penalizes_duration_mismatch():
    track = _make_track(title="Toxic", artists=["Britney Spears"], duration_ms=200000)
    good = {
        "id": "good",
        "title": "Toxic",
        "uploader": "Britney Spears - Topic",
        "channel": "Britney Spears - Topic",
        "duration": 200,
    }
    bad = {
        "id": "bad",
        "title": "Toxic",
        "uploader": "Britney Spears - Topic",
        "channel": "Britney Spears - Topic",
        "duration": 110,
    }
    assert _score_candidate(track, good) > _score_candidate(track, bad)


def test_artist_mismatch_drops_below_threshold():
    track = _make_track(title="One More Time", artists=["Daft Punk"], duration_ms=320000)
    mismatch = {
        "id": "x1",
        "title": "One More Time",
        "uploader": "Different Artist",
        "channel": "Different Artist",
        "duration": 320,
    }
    assert _score_candidate(track, mismatch) < _YTMUSIC_MATCH_THRESHOLD


def test_scoring_handles_dollar_sign_artist_normalization():
    track = _make_track(title="Peso", artists=["A$AP Rocky"], duration_ms=172000)
    candidate = {
        "id": "peso1",
        "title": "Peso",
        "uploader": "ASAPRockyVEVO",
        "channel": "ASAPRockyVEVO",
        "duration": 172,
    }
    assert _score_candidate(track, candidate) >= _YTMUSIC_MATCH_THRESHOLD


# -- Candidate ranking ---------------------------------------------


def test_rank_candidates_selects_best_match_first():
    track = _make_track(title="Freed From Desire", artists=["GALA"], duration_ms=220000)
    candidates = [
        {
            "id": "live",
            "title": "Freed From Desire (Live)",
            "uploader": "Concert Upload",
            "channel": "Concert Upload",
            "duration": 220,
        },
        {
            "id": "official",
            "title": "Freed From Desire",
            "uploader": "GALA - Topic",
            "channel": "GALA - Topic",
            "duration": 220,
        },
    ]
    ranked = _rank_candidates(track, candidates)
    assert ranked[0][0]["id"] == "official"


def test_rank_candidates_rejects_all_under_threshold():
    track = _make_track(title="Song A", artists=["Artist A"], duration_ms=180000)
    candidates = [
        {
            "id": "foo",
            "title": "Unrelated",
            "uploader": "Someone Else",
            "channel": "Someone Else",
            "duration": 400,
        },
        {
            "id": "bar",
            "title": "Another Unrelated",
            "uploader": "Another Person",
            "channel": "Another Person",
            "duration": 60,
        },
    ]
    ranked = _rank_candidates(track, candidates)
    eligible = [item for item in ranked if item[1] >= _YTMUSIC_MATCH_THRESHOLD]
    assert eligible == []


# -- _download_single flow -----------------------------------------


def test_download_single_uses_ytmusic_watch_url(monkeypatch, tmp_path):
    track = _make_track(title="Get Lucky", artists=["Daft Punk"], duration_ms=248000)
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    output_file = audio_dir / "Get Lucky.opus"

    monkeypatch.setattr("sptdl.downloader._resolve_ytmusic_candidates", lambda _q: [
        {
            "id": "abc123",
            "title": "Get Lucky",
            "uploader": "Daft Punk - Topic",
            "channel": "Daft Punk - Topic",
            "duration": 248,
        }
    ])

    captured_urls: list[str] = []

    def _fake_run_ytdlp(url: str, _audio_dir: Path) -> Path:
        captured_urls.append(url)
        return output_file

    monkeypatch.setattr("sptdl.downloader._run_ytdlp", _fake_run_ytdlp)

    result = _download_single(track, audio_dir, max_retries=2)

    assert result.status == "completed"
    assert result.provider == "ytmusic"
    assert captured_urls == ["https://music.youtube.com/watch?v=abc123"]


def test_download_single_fails_with_explicit_no_match(monkeypatch, tmp_path):
    track = _make_track(title="Impossible Song", artists=["Nobody"], duration_ms=200000)
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()

    monkeypatch.setattr("sptdl.downloader._resolve_ytmusic_candidates", lambda _q: [])

    result = _download_single(track, audio_dir, max_retries=1)

    assert result.status == "failed"
    assert "No suitable YouTube Music song match" in result.error


# -- _sanitize_error_text ------------------------------------------


def test_sanitize_strips_urls():
    raw = "ERROR: Unable to download https://secret.com/video?token=abc"
    result = _sanitize_error_text(raw)
    assert "secret.com" not in result
    assert "<url-redacted>" in result


def test_sanitize_truncates():
    result = _sanitize_error_text("X" * 500, max_len=100)
    assert len(result) <= 100


def test_sanitize_empty_returns_fallback():
    assert _sanitize_error_text("") == "yt-dlp command failed"


def test_sanitize_js_runtime_error_is_actionable():
    raw = (
        "WARNING: [youtube] No supported JavaScript runtime could be found. "
        "Only deno is enabled by default"
    )
    result = _sanitize_error_text(raw)
    assert "JavaScript runtime manquant" in result


# -- JS runtime detection ------------------------------------------


def test_available_js_runtimes_detects_path(monkeypatch):
    monkeypatch.setattr(
        "sptdl.downloader.shutil.which",
        lambda runtime: "/usr/bin/node" if runtime == "node" else None,
    )
    assert _available_js_runtimes() == ["node"]


# -- _find_existing_file -------------------------------------------


def test_find_existing_returns_none_missing_dir(tmp_path):
    track = _make_track(title="Song")
    assert _find_existing_file(track, tmp_path / "nonexistent") is None


def test_find_existing_returns_path(tmp_path):
    track = _make_track(title="MySong")
    (tmp_path / "MySong.m4a").touch()
    result = _find_existing_file(track, tmp_path)
    assert result is not None
    assert result.name == "MySong.m4a"


def test_find_existing_returns_none_no_match(tmp_path):
    track = _make_track(title="MySong")
    (tmp_path / "OtherSong.opus").touch()
    assert _find_existing_file(track, tmp_path) is None
