"""Spotify ingestion: CSV parsing and OAuth API client."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from rich.console import Console

from sptdl.models import Manifest, TrackRecord

console = Console()

import logging

log = logging.getLogger(__name__)


# ── CSV ingestion ───────────────────────────────────────────────────


def ingest_csv(csv_path: Path) -> Manifest:
    """Parse a Spotify CSV export (Exportify format) into a Manifest.

    Supports two CSV formats:
    - Full Exportify: has Track URI, ISRC, Album, etc.
    - Minimal sorted: has Track Name, Artist Name(s), Playlist
    """
    log.info("Ingesting CSV: %s", csv_path)
    tracks: list[TrackRecord] = []

    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f"CSV vide ou invalide: {csv_path}")

        fields = set(reader.fieldnames)

        for rank, row in enumerate(reader, 1):
            track = _parse_csv_row(row, fields, rank)
            if track:
                tracks.append(track)

    manifest = Manifest(
        source="csv",
        source_ref=str(csv_path),
        tracks=tracks,
    )
    log.info("CSV ingested: %d tracks from %s", len(tracks), csv_path.name)
    console.print(
        f"[green]{len(tracks)}[/green] pistes chargees depuis [cyan]{csv_path.name}[/cyan]"
    )
    return manifest


def _parse_csv_row(
    row: dict[str, str], fields: set[str], rank: int
) -> TrackRecord | None:
    """Parse a single CSV row into a TrackRecord."""
    # Extract title
    title = row.get("Track Name", "").strip()
    if not title:
        return None

    # Extract artists (comma-separated)
    artists_raw = row.get("Artist Name(s)", "").strip()
    artists = [a.strip() for a in artists_raw.split(",") if a.strip()]

    # Track URI
    track_uri = row.get("Track URI", "").strip() or f"local:csv:{rank}"

    # ISRC
    isrc = row.get("ISRC", "").strip() or None

    # Album
    album = row.get("Album Name", "").strip()

    # Duration
    duration_str = row.get("Track Duration (ms)", "0").strip()
    try:
        duration_ms = int(duration_str)
    except ValueError:
        duration_ms = 0

    # Playlist source (from sorted CSV)
    playlist_source = row.get("Playlist", "").strip()

    # Album art
    album_art_url = row.get("Album Image URL", "").strip()

    # Popularity
    pop_str = row.get("Popularity", "0").strip()
    try:
        popularity = int(pop_str)
    except ValueError:
        popularity = 0

    # Explicit
    explicit = row.get("Explicit", "").strip().lower() == "true"

    # Added at
    added_at = row.get("Added At", "").strip()

    return TrackRecord(
        track_uri=track_uri,
        isrc=isrc,
        title=title,
        artists=artists,
        album=album,
        duration_ms=duration_ms,
        playlist_source=playlist_source,
        source_rank=rank,
        album_art_url=album_art_url,
        popularity=popularity,
        explicit=explicit,
        added_at=added_at,
    )


# ── Spotify API ingestion ──────────────────────────────────────────


def ingest_spotify_url(url: str) -> Manifest:
    """Fetch tracks from a Spotify playlist/album URL via the API.

    Requires Spotify OAuth credentials in config.
    """
    import spotipy
    from spotipy.oauth2 import SpotifyOAuth

    from sptdl.config import ensure_config

    log.info("Ingesting Spotify URL: %s", url)

    config = ensure_config()
    if not config.spotify.client_id:
        raise RuntimeError(
            "Spotify client_id non configure. "
            "Lancez 'sptdl auth spotify' ou configurez ~/.config/sptdl/config.toml"
        )

    sp = spotipy.Spotify(
        auth_manager=SpotifyOAuth(
            client_id=config.spotify.client_id,
            client_secret=config.spotify.client_secret,
            redirect_uri=config.spotify.redirect_uri,
            scope="playlist-read-private playlist-read-collaborative user-library-read",
            cache_path=str(
                Path.home() / ".config" / "sptdl" / ".spotify_cache"
            ),
        )
    )

    # Parse URL to determine type
    spotify_id, resource_type = _parse_spotify_url(url)

    try:
        if resource_type == "playlist":
            tracks = _fetch_playlist_tracks(sp, spotify_id)
        elif resource_type == "album":
            tracks = _fetch_album_tracks(sp, spotify_id)
        else:
            raise ValueError(f"Type de ressource Spotify non supporte: {resource_type}")
    except spotipy.SpotifyException as exc:
        log.error("Spotify API error (HTTP %d): %s", exc.http_status, exc)
        if exc.http_status == 403 and resource_type == "playlist":
            raise RuntimeError(
                "Acces refuse aux items de cette playlist Spotify (403). "
                "Verifiez le compte connecte, les droits/partage de la playlist, "
                "et Users and Access dans le dashboard Spotify (mode dev)."
            ) from exc
        raise

    manifest = Manifest(
        source="spotify_url",
        source_ref=url,
        tracks=tracks,
    )
    log.info("Spotify ingested: %d tracks", len(tracks))
    console.print(
        f"[green]{len(tracks)}[/green] pistes chargees depuis Spotify"
    )
    return manifest


def _parse_spotify_url(url: str) -> tuple[str, str]:
    """Extract Spotify ID and resource type from a URL or URI."""
    # Handle spotify:playlist:xxx format
    if url.startswith("spotify:"):
        parts = url.split(":")
        if len(parts) >= 3:
            return parts[2], parts[1]

    # Handle https://open.spotify.com/playlist/xxx?si=...
    url = url.split("?")[0].rstrip("/")
    parts = url.split("/")

    for i, part in enumerate(parts):
        if part in ("playlist", "album", "track") and i + 1 < len(parts):
            spotify_id, resource_type = parts[i + 1], part
            log.debug("Parsed Spotify URL: id=%s, type=%s", spotify_id, resource_type)
            return spotify_id, resource_type

    raise ValueError(f"URL Spotify invalide: {url}")


def _fetch_playlist_tracks(sp: "spotipy.Spotify", playlist_id: str) -> list[TrackRecord]:
    """Fetch all tracks from a Spotify playlist, handling pagination."""
    tracks: list[TrackRecord] = []
    results = _playlist_items_request(sp, playlist_id)
    rank = 0
    rows_seen = 0
    rows_parsed = 0
    skipped_missing_payload = 0
    skipped_local = 0
    skipped_non_track = 0

    while results:
        for row in results.get("items", []):
            rows_seen += 1
            track_data = row.get("track") or row.get("item")
            if not isinstance(track_data, dict):
                skipped_missing_payload += 1
                continue
            if row.get("is_local") or track_data.get("is_local"):
                skipped_local += 1
                continue
            track_type = track_data.get("type")
            uri = track_data.get("uri", "")
            is_music_track = track_type == "track" or (
                not track_type and isinstance(uri, str) and uri.startswith("spotify:track:")
            )
            if not is_music_track:
                skipped_non_track += 1
                continue
            rank += 1
            rows_parsed += 1
            record = _spotify_track_to_record(track_data, row, rank)
            if record is None:
                continue
            tracks.append(record)

        if results.get("next"):
            results = sp.next(results)
        else:
            break

    log.info(
        (
            "Playlist items parsed: seen=%d parsed=%d "
            "(missing_payload=%d, local=%d, non_track=%d)"
        ),
        rows_seen,
        rows_parsed,
        skipped_missing_payload,
        skipped_local,
        skipped_non_track,
    )

    if rows_seen > 0 and rows_parsed == 0:
        message = (
            "Aucune piste Spotify exploitable trouvee dans cette playlist. "
            "Le payload peut etre inattendu (track/item absent) ou la playlist "
            "ne contient que des episodes/local files."
        )
        log.error(
            (
                "Playlist parse failure: rows_seen=%d parsed=%d "
                "(missing_payload=%d, local=%d, non_track=%d)"
            ),
            rows_seen,
            rows_parsed,
            skipped_missing_payload,
            skipped_local,
            skipped_non_track,
        )
        raise RuntimeError(message)

    return tracks


def _playlist_items_request(sp: "spotipy.Spotify", playlist_id: str) -> dict:
    """Request playlist items via the true /items endpoint.

    Some Spotipy versions map ``playlist_items`` to ``/tracks`` internally.
    We force ``/items`` through the low-level API path to avoid that behavior.
    """
    if hasattr(sp, "_get"):
        get_id = getattr(sp, "_get_id", None)
        playlist_ref = get_id("playlist", playlist_id) if callable(get_id) else playlist_id
        return sp._get(f"playlists/{playlist_ref}/items")
    return sp.playlist_items(playlist_id)


def _fetch_album_tracks(sp: "spotipy.Spotify", album_id: str) -> list[TrackRecord]:
    """Fetch all tracks from a Spotify album."""
    album = sp.album(album_id)
    tracks: list[TrackRecord] = []
    results = album.get("tracks", {})
    album_name = album.get("name", "")
    album_art = ""
    if album.get("images"):
        album_art = album["images"][0].get("url", "")
    rank = 0

    while results:
        for track_data in results.get("items", []):
            name = track_data.get("name", "").strip()
            track_artists = [a["name"] for a in track_data.get("artists", []) if a.get("name", "").strip()]
            if not name or not track_artists:
                log.warning("Skipping album track: uri=%s", track_data.get("uri"))
                continue
            rank += 1
            tracks.append(
                TrackRecord(
                    track_uri=track_data.get("uri", ""),
                    isrc=None,
                    title=name,
                    artists=track_artists,
                    album=album_name,
                    duration_ms=track_data.get("duration_ms", 0),
                    source_rank=rank,
                    album_art_url=album_art,
                    explicit=track_data.get("explicit", False),
                )
            )

        if results.get("next"):
            results = sp.next(results)
        else:
            break

    return tracks


def _spotify_track_to_record(
    track: dict, item: dict, rank: int
) -> TrackRecord | None:
    """Convert a Spotify API track object to a TrackRecord.

    Returns ``None`` when the track has an empty title or no valid artists,
    which can happen with unavailable / region-locked catalogue entries.
    """
    title = (track.get("name") or "").strip()
    if not title:
        log.warning("Skipping track with empty name: uri=%s", track.get("uri"))
        return None
    artists = [a["name"] for a in track.get("artists", []) if a.get("name", "").strip()]
    if not artists:
        log.warning("Skipping track with no artists: uri=%s title=%s", track.get("uri"), title)
        return None

    album = track.get("album", {})
    album_art = ""
    if album.get("images"):
        album_art = album["images"][0].get("url", "")

    isrc = None
    ext_ids = track.get("external_ids", {})
    if ext_ids:
        isrc = ext_ids.get("isrc")

    return TrackRecord(
        track_uri=track.get("uri", ""),
        isrc=isrc,
        title=title,
        artists=artists,
        album=album.get("name", ""),
        duration_ms=track.get("duration_ms", 0),
        source_rank=rank,
        album_art_url=album_art,
        popularity=track.get("popularity", 0),
        explicit=track.get("explicit", False),
        added_at=item.get("added_at", ""),
    )


# ── Deduplication ──────────────────────────────────────────────────


def deduplicate_tracks(tracks: list[TrackRecord]) -> list[TrackRecord]:
    """Deduplicate tracks by URI, then ISRC, then fuzzy title+artist."""
    seen_uris: set[str] = set()
    seen_isrcs: set[str] = set()
    seen_fuzzy: set[str] = set()
    unique: list[TrackRecord] = []

    for track in tracks:
        # Check URI
        if track.track_uri:
            if track.track_uri in seen_uris:
                continue
            seen_uris.add(track.track_uri)

        # Check ISRC
        if track.isrc:
            if track.isrc in seen_isrcs:
                continue
            seen_isrcs.add(track.isrc)

        # Check fuzzy key (normalized title + first artist)
        fuzzy_key = _fuzzy_key(track)
        if fuzzy_key in seen_fuzzy:
            continue
        seen_fuzzy.add(fuzzy_key)

        unique.append(track)

    removed = len(tracks) - len(unique)
    if removed > 0:
        log.info("Dedup: %d -> %d tracks (%d removed)", len(tracks), len(unique), removed)
        console.print(f"[yellow]{removed}[/yellow] doublons retires")
    return unique


def _fuzzy_key(track: TrackRecord) -> str:
    """Generate a normalized key for fuzzy dedup."""
    title = track.title.lower().strip()
    artist = track.artists[0].lower().strip() if track.artists else ""
    # Remove common suffixes
    for suffix in (" - remastered", " - remaster", " - radio edit", " (remastered)"):
        title = title.replace(suffix, "")
    return f"{title}||{artist}"


# ── Manifest I/O ───────────────────────────────────────────────────


def save_manifest(manifest: Manifest, path: Path) -> None:
    """Save a manifest to a JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest.model_dump(mode="json"), f, ensure_ascii=False, indent=2)
    log.debug("Manifest saved: %s", path)
    console.print(f"Manifest sauvegarde: [cyan]{path}[/cyan]")


def load_manifest(path: Path) -> Manifest:
    """Load a manifest from a JSON file."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return Manifest.model_validate(data)
