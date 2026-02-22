"""Concurrent audio downloader using yt-dlp.

Downloads tracks found via YouTube Music search, with retry logic
and exponential backoff. Designed for the spt-dl DJ CLI tool.
"""

from __future__ import annotations

import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from rich.console import Console

from sptdl.models import DownloadResult, TrackRecord

console = Console()

import logging

log = logging.getLogger(__name__)

# yt-dlp base flags matching the original download.py behaviour
_YDL_BASE_FLAGS: list[str] = [
    "--extract-audio",
    "--audio-quality", "0",
    "--no-playlist",
    "--embed-metadata",
    "--embed-thumbnail",
    "--convert-thumbnails", "jpg",
]


def _build_search_queries(track: TrackRecord) -> list[str]:
    """Return search queries in priority order.

    Strategy:
      1. Full query  -- ``ytmsearch1:{title} {artist}``
      2. Title-only  -- ``ytmsearch1:{title}``  (fallback when the
         combined query returns a bad match or errors out)
    """
    artist_str = " ".join(track.artists)
    queries = [f"ytmsearch1:{track.title} {artist_str}"]
    if artist_str:
        # Only add the title-only fallback when there *is* an artist
        # string to drop -- otherwise the two queries are identical.
        queries.append(f"ytmsearch1:{track.title}")
    return queries


def _run_ytdlp(query: str, audio_dir: Path) -> Path:
    """Execute yt-dlp for *query* and return the resolved output path.

    Raises ``subprocess.CalledProcessError`` on failure.
    """
    output_template = str(audio_dir / "%(title)s.%(ext)s")

    # Download
    dl_cmd: list[str] = [
        "yt-dlp",
        *_YDL_BASE_FLAGS,
        "-o", output_template,
        query,
    ]
    subprocess.run(dl_cmd, check=True, capture_output=True, text=True)

    # Resolve the actual filename yt-dlp wrote (extension may differ
    # from the search result because of --extract-audio conversion).
    print_cmd: list[str] = [
        "yt-dlp",
        "--print", "filename",
        "--extract-audio",
        "-o", output_template,
        "--no-download",
        query,
    ]
    result = subprocess.run(print_cmd, check=True, capture_output=True, text=True)
    printed_path = Path(result.stdout.strip())

    # yt-dlp --print filename returns the *pre-conversion* name (e.g.
    # .webm).  The actual file on disk has the converted extension.
    # Walk through common audio extensions to find the real file.
    if printed_path.exists():
        return printed_path

    for ext in ("opus", "m4a", "mp3", "ogg", "wav", "flac", "webm"):
        candidate = printed_path.with_suffix(f".{ext}")
        if candidate.exists():
            return candidate

    # Last resort: the printed path is our best guess even if it
    # doesn't exist yet (edge case for very slow filesystems).
    return printed_path


def _find_existing_file(track: TrackRecord, audio_dir: Path) -> Path | None:
    """Check whether a file for *track* already exists in *audio_dir*.

    We look for files whose stem matches the track title (yt-dlp uses
    ``%(title)s`` which is the YouTube video title, so we also do a
    case-insensitive glob as a best-effort heuristic).
    """
    if not audio_dir.exists():
        return None
    # Quick exact-stem check across common extensions
    for ext in ("opus", "m4a", "mp3", "ogg", "wav", "flac", "webm"):
        candidate = audio_dir / f"{track.title}.{ext}"
        if candidate.exists():
            return candidate
    return None


def _download_single(
    track: TrackRecord,
    audio_dir: Path,
    max_retries: int,
) -> DownloadResult:
    """Download a single track with retry logic.

    Tries each search query in order.  On failure, retries with
    exponential backoff before moving on to the next query variant.
    """
    # Check for already-downloaded file
    existing = _find_existing_file(track, audio_dir)
    if existing is not None:
        log.debug("Skipping %s - already exists at %s", track.title, existing)
        console.print(
            f"  [dim]SKIP[/dim] {track.title} -- already exists"
        )
        return DownloadResult(
            track=track,
            local_path=existing,
            status="skipped",
            file_format=existing.suffix.lstrip("."),
            attempts=0,
        )

    queries = _build_search_queries(track)
    last_error = ""
    total_attempts = 0
    log.info("Downloading: %s - %s", track.title, " ".join(track.artists))

    for query in queries:
        for attempt in range(1, max_retries + 1):
            total_attempts += 1
            log.debug("yt-dlp query: %s", query)
            try:
                path = _run_ytdlp(query, audio_dir)
                log.debug("yt-dlp succeeded: %s -> %s", track.title, path)
                console.print(
                    f"  [green]OK[/green] {track.title} "
                    f"[dim](attempt {total_attempts})[/dim]"
                )
                return DownloadResult(
                    track=track,
                    local_path=path,
                    matched_title=path.stem,
                    provider="ytmusic",
                    attempts=total_attempts,
                    status="completed",
                    file_format=path.suffix.lstrip("."),
                )
            except subprocess.CalledProcessError as exc:
                last_error = (exc.stderr or str(exc))[:300]
                log.warning("yt-dlp attempt %d failed for %s: %s", total_attempts, track.title, exc.stderr or str(exc))
                if attempt < max_retries:
                    backoff = 2 ** (attempt - 1)  # 1s, 2s, 4s ...
                    console.print(
                        f"  [yellow]RETRY[/yellow] {track.title} "
                        f"[dim](attempt {total_attempts}, "
                        f"backoff {backoff}s)[/dim]"
                    )
                    time.sleep(backoff)

    # All queries and retries exhausted
    log.error("Download failed after %d attempts: %s - %s. Last error: %s", total_attempts, track.title, " ".join(track.artists), last_error)
    console.print(f"  [red]FAIL[/red] {track.title} -- {last_error[:80]}")
    return DownloadResult(
        track=track,
        status="failed",
        attempts=total_attempts,
        error=last_error,
    )


def download_tracks(
    tracks: list[TrackRecord],
    audio_dir: Path,
    concurrency: int = 4,
    max_retries: int = 3,
    existing_results: dict[str, DownloadResult] | None = None,
) -> dict[str, DownloadResult]:
    """Download all tracks concurrently.

    Parameters
    ----------
    tracks:
        List of tracks to download.
    audio_dir:
        Directory where audio files are saved.
    concurrency:
        Max number of parallel yt-dlp subprocesses.
    max_retries:
        Per-query retry limit (with exponential backoff).
    existing_results:
        Previously completed results to carry forward (for resume
        support).  Tracks whose URI appears here with status
        ``"completed"`` or ``"skipped"`` will not be re-downloaded.

    Returns
    -------
    dict[str, DownloadResult]
        Mapping of ``track_uri -> DownloadResult`` for every track.
    """
    audio_dir.mkdir(parents=True, exist_ok=True)

    results: dict[str, DownloadResult] = dict(existing_results or {})

    # Filter out tracks that were already successfully processed in a
    # previous run (resume support).
    to_download: list[TrackRecord] = []
    for t in tracks:
        prev = results.get(t.track_uri)
        if prev is not None and prev.status in ("completed", "skipped"):
            continue
        to_download.append(t)

    if not to_download:
        console.print("[bold green]All tracks already downloaded.[/bold green]")
        return results

    console.print(
        f"[bold]Downloading {len(to_download)} track(s) "
        f"({concurrency} workers, max {max_retries} retries) ...[/bold]"
    )
    log.info("Starting download batch: %d tracks, %d workers, max %d retries", len(to_download), concurrency, max_retries)

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        future_to_track = {
            pool.submit(_download_single, track, audio_dir, max_retries): track
            for track in to_download
        }

        for future in as_completed(future_to_track):
            track = future_to_track[future]
            try:
                result = future.result()
            except Exception as exc:  # noqa: BLE001
                log.error("Thread error for %s: %s", track.title, exc, exc_info=True)
                result = DownloadResult(
                    track=track,
                    status="failed",
                    error=str(exc)[:300],
                )
                console.print(
                    f"  [red]ERROR[/red] {track.title} -- {exc}"
                )
            results[track.track_uri] = result

    # Summary
    completed = sum(1 for r in results.values() if r.status == "completed")
    skipped = sum(1 for r in results.values() if r.status == "skipped")
    failed = sum(1 for r in results.values() if r.status == "failed")
    console.print(
        f"\n[bold]Done:[/bold] {completed} downloaded, "
        f"{skipped} skipped, {failed} failed "
        f"(out of {len(results)} total)"
    )
    log.info("Download batch done: %d completed, %d skipped, %d failed", completed, skipped, failed)

    return results
