"""Audio metadata tagger using mutagen."""

from __future__ import annotations

import base64
from pathlib import Path
from urllib.parse import urlparse

import httpx
from rich.console import Console

from sptdl.models import DownloadResult, TagResult, TrackRecord

console = Console()

import logging

log = logging.getLogger(__name__)

AUDIO_EXTENSIONS = {".opus", ".ogg", ".m4a", ".mp4", ".mp3", ".flac", ".webm"}


def tag_tracks(
    tracks: list[TrackRecord],
    download_results: dict[str, DownloadResult],
) -> dict[str, TagResult]:
    """Tag all successfully downloaded tracks. Returns uri -> TagResult."""
    results: dict[str, TagResult] = {}

    for track in tracks:
        dr = download_results.get(track.track_uri)
        if not dr or dr.status != "completed" or not dr.local_path:
            continue

        result = tag_single(track, dr.local_path)
        results[track.track_uri] = result

    tagged = sum(1 for r in results.values() if r.success)
    failed = sum(1 for r in results.values() if not r.success)
    log.info("Tagging done: %d ok, %d failed", tagged, failed)
    console.print(
        f"Tags: [green]{tagged}[/green] OK"
        + (f", [red]{failed}[/red] erreurs" if failed else "")
    )
    return results


def tag_single(track: TrackRecord, file_path: Path) -> TagResult:
    """Tag a single audio file with Spotify metadata."""
    try:
        suffix = file_path.suffix.lower()

        # Download artwork
        artwork: bytes | None = None
        if track.album_art_url:
            artwork = _download_artwork(track.album_art_url)

        if suffix in (".opus",):
            tag_format = _tag_oggopus(track, file_path, artwork)
        elif suffix in (".ogg",):
            tag_format = _tag_oggvorbis(track, file_path, artwork)
        elif suffix in (".m4a", ".mp4"):
            tag_format = _tag_mp4(track, file_path, artwork)
        elif suffix in (".mp3",):
            tag_format = _tag_mp3(track, file_path, artwork)
        elif suffix in (".flac",):
            tag_format = _tag_flac(track, file_path, artwork)
        elif suffix in (".webm",):
            # webm is typically opus in a webm container; try oggopus approach
            tag_format = _tag_oggopus(track, file_path, artwork)
        else:
            return TagResult(
                track_uri=track.track_uri,
                tagged_path=file_path,
                error=f"Format non supporte: {suffix}",
            )

        log.debug("Tagged %s (%s format)", file_path.name, tag_format)
        return TagResult(
            track_uri=track.track_uri,
            tagged_path=file_path,
            tag_format=tag_format,
            success=True,
        )
    except Exception as e:
        log.warning("Tag failed for %s: %s", file_path.name, e, exc_info=True)
        console.print(
            f"[yellow]Warning:[/yellow] tag echoue pour {file_path.name}: {e}"
        )
        return TagResult(
            track_uri=track.track_uri,
            tagged_path=file_path,
            error=str(e),
        )


def _download_artwork(url: str) -> bytes | None:
    """Download album artwork from URL. Returns image bytes or None."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None

    try:
        resp = httpx.get(url, timeout=10, follow_redirects=True)
        resp.raise_for_status()
        return resp.content
    except Exception as e:
        log.debug("Artwork download failed for %s: %s", url, e)
        return None


def _artist_string(track: TrackRecord) -> str:
    return "; ".join(track.artists) if track.artists else ""


def _year_string(track: TrackRecord) -> str:
    if track.added_at and len(track.added_at) >= 4:
        return track.added_at[:4]
    return ""


# ── OggOpus ─────────────────────────────────────────────────────────


def _tag_oggopus(track: TrackRecord, path: Path, artwork: bytes | None) -> str:
    from mutagen.oggopus import OggOpus

    audio = OggOpus(path)
    _set_vorbis_tags(audio, track)
    if artwork:
        _embed_vorbis_picture(audio, artwork)
    audio.save()
    return "vorbis"


# ── OggVorbis ───────────────────────────────────────────────────────


def _tag_oggvorbis(track: TrackRecord, path: Path, artwork: bytes | None) -> str:
    from mutagen.oggvorbis import OggVorbis

    audio = OggVorbis(path)
    _set_vorbis_tags(audio, track)
    if artwork:
        _embed_vorbis_picture(audio, artwork)
    audio.save()
    return "vorbis"


def _set_vorbis_tags(audio: object, track: TrackRecord) -> None:
    """Set Vorbis comment tags (works for OggOpus, OggVorbis)."""
    audio["title"] = [track.title]  # type: ignore[index]
    audio["artist"] = [_artist_string(track)]  # type: ignore[index]
    audio["album"] = [track.album]  # type: ignore[index]
    audio["albumartist"] = [track.artists[0] if track.artists else ""]  # type: ignore[index]
    year = _year_string(track)
    if year:
        audio["date"] = [year]  # type: ignore[index]
    if track.source_rank:
        audio["tracknumber"] = [str(track.source_rank)]  # type: ignore[index]


def _embed_vorbis_picture(audio: object, artwork: bytes) -> None:
    """Embed artwork as a FLAC picture block in Vorbis comments."""
    from mutagen.flac import Picture

    pic = Picture()
    pic.type = 3  # Front cover
    pic.mime = "image/jpeg"
    pic.data = artwork

    encoded = base64.b64encode(pic.write()).decode("ascii")
    audio["metadata_block_picture"] = [encoded]  # type: ignore[index]


# ── MP4/M4A ─────────────────────────────────────────────────────────


def _tag_mp4(track: TrackRecord, path: Path, artwork: bytes | None) -> str:
    from mutagen.mp4 import MP4, MP4Cover

    audio = MP4(path)
    audio["\xa9nam"] = [track.title]
    audio["\xa9ART"] = [_artist_string(track)]
    audio["\xa9alb"] = [track.album]
    audio["aART"] = [track.artists[0] if track.artists else ""]
    year = _year_string(track)
    if year:
        audio["\xa9day"] = [year]
    if track.source_rank:
        audio["trkn"] = [(track.source_rank, 0)]

    if artwork:
        audio["covr"] = [
            MP4Cover(artwork, imageformat=MP4Cover.FORMAT_JPEG)
        ]

    audio.save()
    return "mp4"


# ── MP3 ─────────────────────────────────────────────────────────────


def _tag_mp3(track: TrackRecord, path: Path, artwork: bytes | None) -> str:
    from mutagen.id3 import APIC, ID3, TALB, TDRC, TIT2, TPE1, TPE2, TRCK
    from mutagen.mp3 import MP3

    audio = MP3(path)
    if audio.tags is None:
        audio.add_tags()

    tags = audio.tags
    assert tags is not None

    tags.add(TIT2(encoding=3, text=[track.title]))
    tags.add(TPE1(encoding=3, text=[_artist_string(track)]))
    tags.add(TALB(encoding=3, text=[track.album]))
    tags.add(TPE2(encoding=3, text=[track.artists[0] if track.artists else ""]))

    year = _year_string(track)
    if year:
        tags.add(TDRC(encoding=3, text=[year]))
    if track.source_rank:
        tags.add(TRCK(encoding=3, text=[str(track.source_rank)]))

    if artwork:
        tags.add(
            APIC(
                encoding=3,
                mime="image/jpeg",
                type=3,
                desc="Cover",
                data=artwork,
            )
        )

    audio.save()
    return "id3"


# ── FLAC ────────────────────────────────────────────────────────────


def _tag_flac(track: TrackRecord, path: Path, artwork: bytes | None) -> str:
    from mutagen.flac import FLAC, Picture

    audio = FLAC(path)
    audio["title"] = [track.title]
    audio["artist"] = [_artist_string(track)]
    audio["album"] = [track.album]
    audio["albumartist"] = [track.artists[0] if track.artists else ""]
    year = _year_string(track)
    if year:
        audio["date"] = [year]
    if track.source_rank:
        audio["tracknumber"] = [str(track.source_rank)]

    if artwork:
        pic = Picture()
        pic.type = 3
        pic.mime = "image/jpeg"
        pic.data = artwork
        audio.add_picture(pic)

    audio.save()
    return "vorbis"
