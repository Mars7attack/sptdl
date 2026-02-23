"""Tests for Spotify CSV ingestion and deduplication behavior."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest
from spotipy.exceptions import SpotifyException

from sptdl.spotify_client import (
    _fetch_playlist_tracks,
    _playlist_items_request,
    _spotify_track_to_record,
    deduplicate_tracks,
    ingest_csv,
    ingest_spotify_url,
)


def _write_csv(path: Path, rows: list[list[str]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Track Name", "Artist Name(s)", "Track URI"])
        writer.writerows(rows)


def test_ingest_csv_empty_track_uri_uses_rank_fallback(tmp_path: Path):
    csv_path = tmp_path / "tracks.csv"
    _write_csv(
        csv_path,
        [
            ["Song 1", "Artist 1", ""],
            ["Song 2", "Artist 2", ""],
        ],
    )

    manifest = ingest_csv(csv_path)

    assert manifest.tracks[0].track_uri == "local:csv:1"
    assert manifest.tracks[1].track_uri == "local:csv:2"


def test_deduplicate_tracks_keeps_distinct_rows_when_uri_is_blank_in_csv(tmp_path: Path):
    csv_path = tmp_path / "tracks.csv"
    _write_csv(
        csv_path,
        [
            ["Song 1", "Artist 1", ""],
            ["Song 2", "Artist 2", ""],
        ],
    )

    manifest = ingest_csv(csv_path)
    unique = deduplicate_tracks(manifest.tracks)

    assert len(unique) == 2


def _track_item(
    uri: str,
    name: str,
    *,
    added_at: str = "",
    payload_key: str = "track",
    track_type: str = "track",
    row_is_local: bool = False,
    track_is_local: bool = False,
    include_type: bool = True,
) -> dict:
    payload: dict[str, object] = {
        "uri": uri,
        "name": name,
        "artists": [{"name": "Artist"}],
        "album": {"name": "Album", "images": []},
        "duration_ms": 180000,
        "popularity": 42,
        "explicit": False,
    }
    if include_type:
        payload["type"] = track_type
    if track_is_local:
        payload["is_local"] = True
    return {
        "added_at": added_at,
        "is_local": row_is_local,
        payload_key: payload,
    }


class _FakeSpotifyItemsClient:
    def __init__(self, first_page: dict, next_page: dict | None = None):
        self.first_page = first_page
        self.next_page = next_page
        self.next_calls = 0

    def playlist_items(self, playlist_id: str):  # noqa: ANN001
        return self.first_page

    def next(self, results: dict):  # noqa: ANN001
        self.next_calls += 1
        return self.next_page


def test_fetch_playlist_tracks_items_filters_non_tracks_and_locals():
    first_page = {
        "items": [
            _track_item("spotify:track:1", "Track One", added_at="2026-01-01T00:00:00Z"),
            _track_item(
                "spotify:episode:1",
                "Podcast Ep",
                track_type="episode",
            ),
            _track_item(
                "spotify:track:local",
                "Local Track",
                row_is_local=True,
            ),
            {"is_local": False, "track": None},
        ],
        "next": None,
    }
    sp = _FakeSpotifyItemsClient(first_page)

    tracks = _fetch_playlist_tracks(sp, "playlist-id")

    assert len(tracks) == 1
    assert tracks[0].track_uri == "spotify:track:1"
    assert tracks[0].source_rank == 1
    assert tracks[0].added_at == "2026-01-01T00:00:00Z"


def test_fetch_playlist_tracks_items_supports_item_fallback_key():
    first_page = {
        "items": [
            _track_item(
                "spotify:track:item-fallback",
                "Fallback Track",
                payload_key="item",
                added_at="2026-01-02T00:00:00Z",
            )
        ],
        "next": None,
    }
    sp = _FakeSpotifyItemsClient(first_page)

    tracks = _fetch_playlist_tracks(sp, "playlist-id")

    assert len(tracks) == 1
    assert tracks[0].track_uri == "spotify:track:item-fallback"
    assert tracks[0].added_at == "2026-01-02T00:00:00Z"


def test_fetch_playlist_tracks_accepts_track_uri_when_type_missing():
    first_page = {
        "items": [
            _track_item(
                "spotify:track:no-type",
                "Untyped Track",
                include_type=False,
            )
        ],
        "next": None,
    }
    sp = _FakeSpotifyItemsClient(first_page)

    tracks = _fetch_playlist_tracks(sp, "playlist-id")

    assert len(tracks) == 1
    assert tracks[0].track_uri == "spotify:track:no-type"


def test_fetch_playlist_tracks_items_handles_pagination_over_100():
    first_page_tracks = [_track_item(f"spotify:track:{i}", f"Track {i}") for i in range(1, 101)]
    second_page_tracks = [_track_item("spotify:track:101", "Track 101")]

    first_page = {
        "items": first_page_tracks,
        "next": "https://api.spotify.com/v1/playlists/test/items?offset=100",
    }
    second_page = {"items": second_page_tracks, "next": None}
    sp = _FakeSpotifyItemsClient(first_page, second_page)

    tracks = _fetch_playlist_tracks(sp, "playlist-id")

    assert len(tracks) == 101
    assert tracks[0].source_rank == 1
    assert tracks[-1].source_rank == 101
    assert tracks[-1].track_uri == "spotify:track:101"
    assert sp.next_calls == 1


def test_fetch_playlist_tracks_empty_playlist_is_allowed():
    sp = _FakeSpotifyItemsClient({"items": [], "next": None})

    tracks = _fetch_playlist_tracks(sp, "playlist-id")

    assert tracks == []


def test_fetch_playlist_tracks_non_empty_without_parseable_tracks_raises():
    first_page = {
        "items": [
            {"is_local": False, "added_at": "2026-01-01T00:00:00Z"},
            _track_item(
                "spotify:episode:1",
                "Podcast Ep",
                track_type="episode",
            ),
            _track_item(
                "spotify:track:local",
                "Local Track",
                row_is_local=True,
            ),
        ],
        "next": None,
    }
    sp = _FakeSpotifyItemsClient(first_page)

    with pytest.raises(RuntimeError, match="Aucune piste Spotify exploitable"):
        _fetch_playlist_tracks(sp, "playlist-id")


def test_playlist_items_request_prefers_true_items_endpoint_when_available():
    class _FakeSpotify:
        def _get_id(self, kind: str, playlist_id: str) -> str:  # noqa: ANN001
            assert kind == "playlist"
            return playlist_id

        def _get(self, endpoint: str):  # noqa: ANN001
            assert endpoint == "playlists/pl123/items"
            return {"items": [], "next": None}

        def playlist_items(self, playlist_id: str):  # noqa: ANN001
            raise AssertionError("playlist_items should not be called when _get is available")

    sp = _FakeSpotify()
    results = _playlist_items_request(sp, "pl123")
    assert results["items"] == []


def test_ingest_spotify_url_403_raises_explicit_runtime_error(monkeypatch):
    class _CfgSpotify:
        client_id = "id"
        client_secret = "secret"
        redirect_uri = "http://127.0.0.1:8888/callback"

    class _Cfg:
        spotify = _CfgSpotify()

    monkeypatch.setattr("sptdl.config.ensure_config", lambda: _Cfg())

    class _FakeOAuth:
        def __init__(self, **kwargs):  # noqa: ANN003
            pass

    class _FakeSpotify:
        def __init__(self, **kwargs):  # noqa: ANN003
            pass

        def playlist_items(self, playlist_id: str):  # noqa: ANN001
            raise SpotifyException(403, -1, "Forbidden")

    monkeypatch.setattr("spotipy.oauth2.SpotifyOAuth", _FakeOAuth)
    monkeypatch.setattr("spotipy.Spotify", _FakeSpotify)

    with pytest.raises(RuntimeError, match="Acces refuse aux items"):
        ingest_spotify_url("https://open.spotify.com/playlist/4ChkFshwGaVmpXt7wTJCw3")


def test_ingest_spotify_url_non_403_spotify_errors_are_propagated(monkeypatch):
    class _CfgSpotify:
        client_id = "id"
        client_secret = "secret"
        redirect_uri = "http://127.0.0.1:8888/callback"

    class _Cfg:
        spotify = _CfgSpotify()

    monkeypatch.setattr("sptdl.config.ensure_config", lambda: _Cfg())

    class _FakeOAuth:
        def __init__(self, **kwargs):  # noqa: ANN003
            pass

    class _FakeSpotify:
        def __init__(self, **kwargs):  # noqa: ANN003
            pass

        def playlist_items(self, playlist_id: str):  # noqa: ANN001
            raise SpotifyException(500, -1, "Server Error")

    monkeypatch.setattr("spotipy.oauth2.SpotifyOAuth", _FakeOAuth)
    monkeypatch.setattr("spotipy.Spotify", _FakeSpotify)

    with pytest.raises(SpotifyException):
        ingest_spotify_url("https://open.spotify.com/playlist/4ChkFshwGaVmpXt7wTJCw3")


def test_spotify_track_to_record_skips_empty_name():
    """Track with empty name should return None."""
    track = {
        "uri": "spotify:track:empty",
        "name": "",
        "artists": [{"name": "Artist"}],
        "album": {"name": "Album", "images": []},
        "duration_ms": 180000,
        "popularity": 42,
        "explicit": False,
    }
    item = {"added_at": "2026-01-01T00:00:00Z"}
    result = _spotify_track_to_record(track, item, 1)
    assert result is None


def test_spotify_track_to_record_skips_empty_artists():
    """Track where all artists have empty names should return None."""
    track = {
        "uri": "spotify:track:no-artist",
        "name": "Valid Title",
        "artists": [{"name": ""}, {"name": "  "}],
        "album": {"name": "Album", "images": []},
        "duration_ms": 180000,
        "popularity": 42,
        "explicit": False,
    }
    item = {"added_at": "2026-01-01T00:00:00Z"}
    result = _spotify_track_to_record(track, item, 1)
    assert result is None


def test_spotify_track_to_record_skips_no_artists_list():
    """Track with no artists list should return None."""
    track = {
        "uri": "spotify:track:no-list",
        "name": "Valid Title",
        "artists": [],
        "album": {"name": "Album", "images": []},
        "duration_ms": 180000,
        "popularity": 42,
        "explicit": False,
    }
    item = {"added_at": "2026-01-01T00:00:00Z"}
    result = _spotify_track_to_record(track, item, 1)
    assert result is None


def test_fetch_playlist_tracks_skips_empty_name_tracks():
    """Playlist tracks with empty names should be filtered out."""
    first_page = {
        "items": [
            _track_item("spotify:track:1", "Good Track"),
            _track_item("spotify:track:2", ""),  # empty name
        ],
        "next": None,
    }
    sp = _FakeSpotifyItemsClient(first_page)
    tracks = _fetch_playlist_tracks(sp, "playlist-id")
    assert len(tracks) == 1
    assert tracks[0].title == "Good Track"
