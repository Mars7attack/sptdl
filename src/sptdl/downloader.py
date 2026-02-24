"""Concurrent audio downloader using yt-dlp.

Downloads tracks found via strict YouTube Music song search, with retry
logic and exponential backoff.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any
import unicodedata
from urllib.parse import quote_plus

from rich.console import Console

from sptdl.models import DownloadResult, TrackRecord

console = Console()

import logging

log = logging.getLogger(__name__)

# yt-dlp base flags matching the original download.py behaviour
_YDL_BASE_FLAGS: list[str] = [
    "-f", "bestaudio[ext=m4a]/bestaudio",
    "--extract-audio",
    "--audio-format", "m4a",
    "--audio-quality", "0",
    "--no-playlist",
    "--embed-metadata",
    "--embed-thumbnail",
    "--convert-thumbnails", "jpg",
]

_YTMUSIC_SEARCH_BASE = "https://music.youtube.com/search?q="
_YTMUSIC_SEARCH_FRAGMENT = "#songs"
_YTMUSIC_WATCH_BASE = "https://music.youtube.com/watch?v="
_YTMUSIC_SEARCH_MAX_RESULTS = 5
_YTMUSIC_DOWNLOAD_TOP_K = 3
_YTMUSIC_MATCH_THRESHOLD = 0.55
_TOPIC_BONUS = 0.04
_ARTIST_MISMATCH_PENALTY = 0.20
_NOISE_TERMS = ("live", "clip", "lyrics", "karaoke", "cover")
_AUDIO_EXTENSIONS = ("opus", "m4a", "mp3", "ogg", "wav", "flac", "webm")
_TARGET_AUDIO_EXTENSION = "m4a"
_YTDLP_JS_ERROR_TOKEN = "no supported javascript runtime could be found"
_YTDLP_JS_RUNTIME_NAMES = ("node", "nodejs", "deno", "bun", "qjs", "quickjs")
_YTDLP_JS_RUNTIME_HINT = (
    "yt-dlp JavaScript runtime introuvable (node/deno/bun). "
    "Certaines recherches YouTube Music peuvent echouer."
)

_Candidate = dict[str, Any]


def _is_js_runtime_error(raw_error: str) -> bool:
    """Return True when stderr indicates yt-dlp JS runtime is missing."""
    return _YTDLP_JS_ERROR_TOKEN in raw_error.lower()


def _sanitize_error_text(raw_error: str, max_len: int = 300) -> str:
    """Reduce and redact subprocess stderr before writing to logs/state."""
    # Keep first non-empty line to avoid dumping verbose yt-dlp internals.
    lines = [line.strip() for line in raw_error.splitlines() if line.strip()]
    summary = lines[0] if lines else raw_error.strip()

    # Strip full URLs and common auth/signature query values.
    summary = re.sub(r"https?://\S+", "<url-redacted>", summary)
    summary = re.sub(
        r"(?i)(token|sig|signature|expires|x-amz-[a-z0-9-]+)=([^&\s]+)",
        r"\1=<redacted>",
        summary,
    )
    if _is_js_runtime_error(summary):
        return (
            "yt-dlp JavaScript runtime manquant. Installez node/deno/bun "
            "ou configurez --js-runtimes."
        )
    return summary[:max_len] if summary else "yt-dlp command failed"


def _build_ytmusic_search_url(query: str) -> str:
    """Build a YouTube Music songs-search URL for *query*."""
    return f"{_YTMUSIC_SEARCH_BASE}{quote_plus(query)}{_YTMUSIC_SEARCH_FRAGMENT}"


def _build_ytmusic_watch_url(video_id: str) -> str:
    """Build a YouTube Music watch URL from a resolved video ID."""
    return f"{_YTMUSIC_WATCH_BASE}{video_id}"


def _build_search_queries(track: TrackRecord) -> list[str]:
    """Return prioritized YouTube Music search URLs for a track."""
    title = track.title.strip()
    stripped_title = _strip_featured_suffix(title)
    artists = [a.strip() for a in track.artists if a.strip()]
    primary_artist = artists[0] if artists else ""
    all_artists = " ".join(artists).strip()

    raw_queries: list[str] = []
    if track.isrc:
        raw_queries.append(f"{track.isrc} {title} {primary_artist}".strip())
    raw_queries.append(f"{title} {all_artists}".strip())
    raw_queries.append(f"{title} {primary_artist}".strip())
    raw_queries.append(title)
    if stripped_title and stripped_title != title:
        raw_queries.append(f"{stripped_title} {all_artists}".strip())
        raw_queries.append(f"{stripped_title} {primary_artist}".strip())
        raw_queries.append(stripped_title)

    deduped: list[str] = []
    seen: set[str] = set()
    for query in raw_queries:
        if query and query not in seen:
            deduped.append(query)
            seen.add(query)

    return [_build_ytmusic_search_url(query) for query in deduped]


def _coerce_duration(raw: Any) -> int | None:
    """Best-effort coercion to positive integer seconds."""
    try:
        if raw is None:
            return None
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _parse_ytmusic_payload(raw_stdout: str, cmd: list[str]) -> dict[str, Any]:
    """Parse yt-dlp --dump-single-json stdout into a dict."""
    text = raw_stdout.strip()
    if not text:
        raise subprocess.CalledProcessError(
            returncode=1,
            cmd=cmd,
            stderr="yt-dlp returned empty YouTube Music search payload",
        )

    candidates = [text]
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) > 1:
        candidates = list(reversed(lines))

    for item in candidates:
        try:
            parsed = json.loads(item)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed

    raise subprocess.CalledProcessError(
        returncode=1,
        cmd=cmd,
        stderr="yt-dlp returned invalid YouTube Music JSON payload",
    )


def _extract_candidates(payload: dict[str, Any]) -> list[_Candidate]:
    """Extract normalized candidate entries from yt-dlp search payload."""
    entries: list[Any]
    raw_entries = payload.get("entries")
    if isinstance(raw_entries, list):
        entries = raw_entries
    else:
        entries = [payload]

    candidates: list[_Candidate] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        video_id = str(entry.get("id") or "").strip()
        title = str(entry.get("title") or "").strip()
        if not video_id or not title:
            continue
        candidates.append(
            {
                "id": video_id,
                "title": title,
                "uploader": str(entry.get("uploader") or "").strip(),
                "channel": str(entry.get("channel") or "").strip(),
                "duration": _coerce_duration(entry.get("duration")),
            }
        )
        if len(candidates) >= _YTMUSIC_SEARCH_MAX_RESULTS:
            break
    return candidates


def _resolve_ytmusic_candidates(search_url: str) -> list[_Candidate]:
    """Resolve top YouTube Music song candidates for *search_url*."""
    search_cmd: list[str] = [
        "yt-dlp",
        "--skip-download",
        "--dump-single-json",
        "--playlist-items", f"1:{_YTMUSIC_SEARCH_MAX_RESULTS}",
        search_url,
    ]
    proc = subprocess.run(search_cmd, check=True, capture_output=True, text=True)
    if proc.stderr:
        for line in proc.stderr.splitlines():
            if line.strip():
                log.debug("yt-dlp search stderr: %s", line.strip())
    payload = _parse_ytmusic_payload(proc.stdout, search_cmd)
    return _extract_candidates(payload)


def _normalize_text(text: str) -> str:
    """Normalize text for fuzzy matching."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.lower().replace("&", " ").replace("$", "s")
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _strip_featured_suffix(title: str) -> str:
    """Drop trailing featured-artist clauses from a title for query fallback."""
    cleaned = re.sub(
        r"\s*[\(\[]\s*(feat\.?|featuring|ft\.?)\s+[^)\]]*[\)\]]",
        "",
        title,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\s+(feat\.?|featuring|ft\.?)\s+.+$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", cleaned).strip()


def _artist_match_score(track: TrackRecord, normalized_blob: str) -> float:
    """Return artist confidence score in [0, 1]."""
    artists = [_normalize_text(a) for a in track.artists if _normalize_text(a)]
    if not artists:
        return 0.0
    compact_blob = normalized_blob.replace(" ", "")

    def _artist_matches(artist_name: str) -> bool:
        if not artist_name:
            return False
        if artist_name in normalized_blob:
            return True
        compact_artist = artist_name.replace(" ", "")
        return bool(compact_artist and compact_artist in compact_blob)

    primary = artists[0]
    if _artist_matches(primary):
        return 1.0
    for artist in artists[1:]:
        if _artist_matches(artist):
            return 0.75
    return 0.0


def _available_js_runtimes() -> list[str]:
    """Return JS runtimes found on PATH that yt-dlp can use."""
    available: list[str] = []
    for runtime in _YTDLP_JS_RUNTIME_NAMES:
        if shutil.which(runtime):
            available.append(runtime)
    return available


def _duration_score(track: TrackRecord, candidate_duration: int | None) -> float:
    """Return duration score in [0, 1] based on Spotify-vs-candidate delta."""
    if track.duration_ms <= 0 or candidate_duration is None:
        return 0.5
    expected = track.duration_ms / 1000
    delta = abs(expected - candidate_duration)
    return max(0.0, 1.0 - (delta / 60.0))


def _score_candidate_components(track: TrackRecord, candidate: _Candidate) -> dict[str, float]:
    """Compute weighted scoring components for a YouTube Music candidate."""
    normalized_track_title = _normalize_text(track.title)
    normalized_candidate_title = _normalize_text(str(candidate.get("title", "")))
    candidate_blob = _normalize_text(
        " ".join(
            [
                str(candidate.get("title", "")),
                str(candidate.get("uploader", "")),
                str(candidate.get("channel", "")),
            ]
        )
    )

    title_similarity = SequenceMatcher(
        None,
        normalized_track_title,
        normalized_candidate_title,
    ).ratio()
    artist_match = _artist_match_score(track, candidate_blob)
    duration_value = _duration_score(track, _coerce_duration(candidate.get("duration")))

    noise_penalty = 0.0
    for term in _NOISE_TERMS:
        if term in candidate_blob and term not in normalized_track_title:
            noise_penalty += 0.08
    noise_penalty = min(noise_penalty, 0.24)

    uploader_blob = (
        f"{candidate.get('uploader', '')} {candidate.get('channel', '')}"
    ).lower()
    topic_bonus = _TOPIC_BONUS if "- topic" in uploader_blob else 0.0

    artist_mismatch_penalty = 0.0
    if track.artists and artist_match == 0.0:
        artist_mismatch_penalty = _ARTIST_MISMATCH_PENALTY

    weighted = (0.60 * title_similarity) + (0.25 * artist_match) + (0.15 * duration_value)
    score = max(
        0.0,
        min(1.0, weighted + topic_bonus - noise_penalty - artist_mismatch_penalty),
    )

    return {
        "title_similarity": title_similarity,
        "artist_match": artist_match,
        "duration_score": duration_value,
        "noise_penalty": noise_penalty,
        "topic_bonus": topic_bonus,
        "artist_mismatch_penalty": artist_mismatch_penalty,
        "score": score,
    }


def _score_candidate(track: TrackRecord, candidate: _Candidate) -> float:
    """Return the final weighted score for a YouTube Music candidate."""
    return _score_candidate_components(track, candidate)["score"]


def _rank_candidates(track: TrackRecord, candidates: list[_Candidate]) -> list[tuple[_Candidate, float]]:
    """Rank candidates by descending score."""
    ranked = [(candidate, _score_candidate(track, candidate)) for candidate in candidates]
    ranked.sort(key=lambda item: item[1], reverse=True)
    return ranked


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
    proc = subprocess.run(dl_cmd, check=True, capture_output=True, text=True)
    if proc.stderr:
        for line in proc.stderr.splitlines():
            if line.strip():
                log.debug("yt-dlp stderr: %s", line.strip())

    # Resolve the actual filename yt-dlp wrote (extension may differ
    # from the search result because of --extract-audio conversion).
    print_cmd: list[str] = [
        "yt-dlp",
        "--print", "filename",
        "-f", "bestaudio[ext=m4a]/bestaudio",
        "--extract-audio",
        "--audio-format", "m4a",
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

    for ext in _AUDIO_EXTENSIONS:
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
    # m4a is the mandatory target format for downstream DJ software.
    candidate = audio_dir / f"{track.title}.{_TARGET_AUDIO_EXTENSION}"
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

    query_urls = _build_search_queries(track)
    last_error = ""
    total_attempts = 0
    search_attempts = 0
    resolved_any_candidate = False
    query_diagnostics: list[dict[str, Any]] = []
    log.info("Downloading: %s - %s", track.title, " ".join(track.artists))

    query_count = len(query_urls)
    for query_index, query_url in enumerate(query_urls, start=1):
        log.debug(
            "yt-music search query %d/%d for %s: %s",
            query_index,
            query_count,
            track.title,
            query_url,
        )
        candidates: list[_Candidate] | None = None
        for search_attempt in range(1, max_retries + 1):
            search_attempts += 1
            try:
                candidates = _resolve_ytmusic_candidates(query_url)
                break
            except subprocess.CalledProcessError as exc:
                last_error = _sanitize_error_text(exc.stderr or str(exc))
                log.warning(
                    "yt-dlp search attempt %d failed for %s: %s",
                    search_attempt,
                    track.title,
                    last_error,
                )
                if search_attempt < max_retries:
                    backoff = 2 ** (search_attempt - 1)
                    console.print(
                        f"  [yellow]RETRY[/yellow] {track.title} "
                        f"[dim](search backoff {backoff}s)[/dim]"
                    )
                    time.sleep(backoff)

        if candidates is None:
            continue

        ranked = _rank_candidates(track, candidates)
        if ranked:
            for candidate, score in ranked:
                components = _score_candidate_components(track, candidate)
                log.debug(
                    "yt-music candidate: track=%s query=%d/%d id=%s score=%.3f title=%.3f artist=%.3f "
                    "duration=%.3f noise=%.3f mismatch=%.3f topic=%.3f title_text=%r",
                    track.title,
                    query_index,
                    query_count,
                    candidate.get("id"),
                    score,
                    components["title_similarity"],
                    components["artist_match"],
                    components["duration_score"],
                    components["noise_penalty"],
                    components["artist_mismatch_penalty"],
                    components["topic_bonus"],
                    candidate.get("title", ""),
                )

        eligible = [
            (candidate, score)
            for candidate, score in ranked
            if score >= _YTMUSIC_MATCH_THRESHOLD
        ]
        best_candidate = ranked[0][0] if ranked else None
        best_score = ranked[0][1] if ranked else None
        query_diagnostics.append(
            {
                "query_index": query_index,
                "query_url": query_url,
                "candidate_count": len(ranked),
                "eligible_count": len(eligible),
                "best_id": str(best_candidate.get("id") or "") if best_candidate else "",
                "best_title": str(best_candidate.get("title") or "") if best_candidate else "",
                "best_score": best_score,
            }
        )
        if not eligible:
            if best_candidate is not None and best_score is not None:
                best_components = _score_candidate_components(track, best_candidate)
                log.debug(
                    "No candidates above threshold %.2f for track=%s query=%d/%d "
                    "best_id=%s best_score=%.3f best_title=%r title=%.3f artist=%.3f "
                    "duration=%.3f noise=%.3f mismatch=%.3f topic=%.3f",
                    _YTMUSIC_MATCH_THRESHOLD,
                    track.title,
                    query_index,
                    query_count,
                    best_candidate.get("id"),
                    best_score,
                    best_candidate.get("title", ""),
                    best_components["title_similarity"],
                    best_components["artist_match"],
                    best_components["duration_score"],
                    best_components["noise_penalty"],
                    best_components["artist_mismatch_penalty"],
                    best_components["topic_bonus"],
                )
            else:
                log.debug(
                    "No candidates returned for track=%s query=%d/%d (%s)",
                    track.title,
                    query_index,
                    query_count,
                    query_url,
                )
            continue

        resolved_any_candidate = True
        for candidate, score in eligible[:_YTMUSIC_DOWNLOAD_TOP_K]:
            video_id = str(candidate.get("id") or "").strip()
            if not video_id:
                continue
            watch_url = _build_ytmusic_watch_url(video_id)
            for attempt in range(1, max_retries + 1):
                total_attempts += 1
                log.debug(
                    "yt-dlp candidate attempt: track=%s id=%s score=%.3f url=%s",
                    track.title,
                    video_id,
                    score,
                    watch_url,
                )
                try:
                    path = _run_ytdlp(watch_url, audio_dir)
                    log.debug(
                        "yt-dlp succeeded: %s -> %s (id=%s, score=%.3f)",
                        track.title,
                        path,
                        video_id,
                        score,
                    )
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
                    last_error = _sanitize_error_text(exc.stderr or str(exc))
                    log.warning(
                        "yt-dlp attempt %d failed for %s (id=%s): %s",
                        total_attempts,
                        track.title,
                        video_id,
                        last_error,
                    )
                    if attempt < max_retries:
                        backoff = 2 ** (attempt - 1)
                        console.print(
                            f"  [yellow]RETRY[/yellow] {track.title} "
                            f"[dim](attempt {total_attempts}, "
                            f"backoff {backoff}s)[/dim]"
                        )
                        time.sleep(backoff)

    if not last_error and not resolved_any_candidate:
        last_error = "No suitable YouTube Music song match"
    elif not last_error:
        last_error = "yt-dlp command failed"

    if query_diagnostics:
        compact_summary: list[str] = []
        for item in query_diagnostics:
            best_score = item["best_score"]
            if best_score is None:
                compact_summary.append(f"q{item['query_index']}:no-candidates")
            else:
                compact_summary.append(
                    f"q{item['query_index']}:best={best_score:.3f}"
                )
        log.debug(
            "Failure diagnostics for %s: %s",
            track.title,
            "; ".join(compact_summary),
        )

    # All queries and retries exhausted
    log.error(
        "Download failed after %d download attempts and %d search attempts: %s - %s. "
        "Last error: %s",
        total_attempts,
        search_attempts,
        track.title,
        " ".join(track.artists),
        last_error,
    )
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

    detected_runtimes = _available_js_runtimes()
    if detected_runtimes:
        log.debug("Detected JS runtimes for yt-dlp: %s", ", ".join(detected_runtimes))
    else:
        log.warning(_YTDLP_JS_RUNTIME_HINT)
        console.print(f"[yellow]{_YTDLP_JS_RUNTIME_HINT}[/yellow]")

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
