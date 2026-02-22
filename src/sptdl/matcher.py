"""Intelligent fuzzy matching between Spotify track records and downloaded audio files."""

from __future__ import annotations

import logging
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from sptdl.models import DownloadResult, TrackRecord

log = logging.getLogger(__name__)

MATCH_THRESHOLD = 0.40

AUDIO_EXTENSIONS = frozenset({".mp3", ".opus", ".m4a", ".webm", ".ogg", ".wav", ".flac"})

# Patterns to strip YouTube decorations from filenames.
YOUTUBE_NOISE = [
    r"\(official\s*(music\s*)?video\)",
    r"\(official\s*(hd\s*)?video\)",
    r"\(official\s*lyric\s*video\)",
    r"\(official\s*audio\)",
    r"\(official\s*visualiser\)",
    r"\(clip\s*officiel(\s*hd)?\)",
    r"\(audio\s*officiel\)",
    r"\(video\s*oficial\)",
    r"\(video\)",
    r"\(audio\)",
    r"\(visualizer\)",
    r"\(lyrics?\)",
    r"\[official\s*(music\s*)?video\]",
    r"\[official\s*(4k\s*)?(music\s*)?video\]",
    r"\[4k\s*remaster\]",
    r"\[hd\]",
    r"\bofficial\s*(music\s*)?(video|audio)\s*(hd)?\b",
    r"\bclip\s*officiel(\s*(hd|remasterise))?\b",
    r"\bclip\s*original\b",
    r"\boriginal\s*video\b",
    r"\bvideo\s*hq\b",
    r"\bwith\s*\(lyrics?\)",
    r"\bwith\s*subtitles\b",
    r"#\w+",
]


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

def normalize(text: str) -> str:
    """Normalize text: no accents, lowercase, no punctuation."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.lower()
    text = re.sub(r"\b(feat\.?|ft\.?|featuring)\b", "feat", text)
    text = text.replace("&", " ")
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def strip_youtube_noise(text: str) -> str:
    """Remove YouTube decorations from a filename title."""
    for pattern in YOUTUBE_NOISE:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE)
    return text.strip()


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

def _get_track_variants(title: str) -> list[str]:
    """Return the full title plus the part before ' - ' if present.

    Spotify titles often look like ``Song Name - Remastered 2024`` -- the base
    portion before the dash is usually a better matching candidate.
    """
    variants = [title]
    if " - " in title:
        base = title.split(" - ", 1)[0].strip()
        if len(base) >= 3:
            variants.append(base)
    return variants


def _artists_string(track: TrackRecord) -> str:
    """Join the artist list into a single string (matches CSV convention)."""
    return ", ".join(track.artists)


def score_match(track: TrackRecord, filename: str) -> float:
    """Score how well a filename matches a track record.

    Uses the same multi-signal algorithm from *organize.py*:
      - 0.30  SequenceMatcher on the full query (title + artists) vs filename
      - 0.25  SequenceMatcher on the title alone vs filename
      - 0.25  Word overlap  (query words found in filename)
      - 0.10  Word coverage (filename words found in query)
      - 0.10  Bonus if the primary artist appears as a substring

    The *best* score across title variants (full title and pre-dash base) is
    returned so that ``Song - Remaster`` still matches ``Song``.
    """
    artist_str = _artists_string(track)
    variants = _get_track_variants(track.title)

    # Strip the extension, then clean YouTube noise.
    fname_stem = Path(filename).stem
    fname_cleaned = strip_youtube_noise(fname_stem)

    n_fname = normalize(fname_cleaned)

    best = 0.0
    for variant in variants:
        n_track = normalize(variant)
        n_artist = normalize(artist_str)
        n_query = normalize(variant + " " + artist_str)

        # Signal 1: SequenceMatcher full query vs filename
        sm_full = SequenceMatcher(None, n_query, n_fname).ratio()

        # Signal 2: SequenceMatcher track title vs filename
        sm_track = SequenceMatcher(None, n_track, n_fname).ratio()

        # Signal 3: Word overlap (query words present in filename)
        q_words = set(n_query.split())
        f_words = set(n_fname.split())
        word_overlap = len(q_words & f_words) / len(q_words) if q_words else 0

        # Signal 4: Word coverage (filename words present in query)
        word_coverage = len(q_words & f_words) / len(f_words) if f_words else 0

        # Bonus: primary artist present as substring
        primary_artist = normalize(
            artist_str.replace("\\", "").split(",")[0].strip()
        )
        artist_bonus = 0.10 if (len(primary_artist) >= 3 and primary_artist in n_fname) else 0

        score = (
            0.30 * sm_full
            + 0.25 * sm_track
            + 0.25 * word_overlap
            + 0.10 * word_coverage
            + artist_bonus
        )

        if score > best:
            best = score

    return best


def find_best_match(
    track: TrackRecord,
    available_files: set[str],
) -> tuple[str | None, float]:
    """Find the best matching filename for *track* among *available_files*.

    Returns ``(filename, score)`` when the score meets *MATCH_THRESHOLD*,
    otherwise ``(None, best_score)``.
    """
    best_file: str | None = None
    best_score = 0.0

    for filename in available_files:
        s = score_match(track, filename)
        if s > best_score:
            best_score = s
            best_file = filename

    if best_score >= MATCH_THRESHOLD:
        return best_file, best_score
    return None, best_score


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def match_tracks_to_files(
    tracks: list[TrackRecord],
    audio_dir: Path,
) -> dict[str, DownloadResult]:
    """Match tracks to audio files in *audio_dir*.

    Scans *audio_dir* for files with recognized audio extensions and greedily
    assigns the best match for each track (each file is consumed at most once).

    Returns a mapping of ``track_uri -> DownloadResult``.  Tracks that found a
    match get ``status='completed'`` with the ``confidence`` and ``local_path``
    filled in.  Tracks with no match above the threshold get
    ``status='failed'`` and an explanatory ``error``.
    """
    if not audio_dir.exists() or not audio_dir.is_dir():
        error = f"Audio directory not found: {audio_dir}"
        log.warning(error)
        return {
            track.track_uri: DownloadResult(
                track=track,
                status="failed",
                error=error,
            )
            for track in tracks
        }

    available: set[str] = set()
    file_lookup: dict[str, Path] = {}

    for entry in audio_dir.iterdir():
        if entry.is_file() and entry.suffix.lower() in AUDIO_EXTENSIONS:
            available.add(entry.name)
            file_lookup[entry.name] = entry

    log.info(
        "Matching %d tracks against %d audio files in %s",
        len(tracks),
        len(available),
        audio_dir,
    )

    results: dict[str, DownloadResult] = {}
    claimed: set[str] = set()

    for track in tracks:
        pool = available - claimed
        match_name, score = find_best_match(track, pool)

        if match_name is not None:
            claimed.add(match_name)
            matched_path = file_lookup[match_name]
            results[track.track_uri] = DownloadResult(
                track=track,
                local_path=matched_path,
                matched_title=Path(match_name).stem,
                confidence=round(score, 4),
                status="completed",
                file_format=matched_path.suffix.lstrip("."),
            )
            log.debug(
                "Matched %s - %s -> %s (%.2f)",
                track.title,
                _artists_string(track),
                match_name,
                score,
            )
        else:
            results[track.track_uri] = DownloadResult(
                track=track,
                confidence=round(score, 4),
                status="failed",
                error=f"No match above threshold ({score:.2f} < {MATCH_THRESHOLD})",
            )
            log.debug(
                "No match for %s - %s (best %.2f)",
                track.title,
                _artists_string(track),
                score,
            )

    matched = sum(1 for r in results.values() if r.status == "completed")
    log.info("Matched %d / %d tracks", matched, len(tracks))
    return results
