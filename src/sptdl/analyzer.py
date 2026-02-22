"""Hybrid DJ audio analysis and preset profiles."""

from __future__ import annotations

from pathlib import Path

from rich.console import Console

from sptdl.models import AudioFeatures, DJProfile, DownloadResult, TrackRecord

console = Console()

import logging

log = logging.getLogger(__name__)


# ── DJ Profiles ─────────────────────────────────────────────────────

BUILTIN_PROFILES: dict[str, DJProfile] = {
    "warmup": DJProfile(
        name="warmup",
        description="Set d'ouverture: montee progressive en energie, genres accessibles",
        system_prompt=(
            "Tu tries les morceaux pour un set de warm-up DJ. "
            "Commence par les morceaux les plus calmes et accessibles, "
            "puis augmente progressivement l'energie et le tempo. "
            "Privilegie les transitions douces. "
            "Les morceaux tres energiques ou agressifs vont en fin de liste."
        ),
        buckets=["intro_chill", "montee_douce", "montee_progressive", "transition_peak"],
        energy_curve="ascending",
        bpm_range=(95, 128),
    ),
    "prime_time": DJProfile(
        name="prime_time",
        description="Peak time: energie maximale, dancefloor plein",
        system_prompt=(
            "Tu tries les morceaux pour un set prime time / peak hour. "
            "Tous les morceaux doivent etre a haute energie. "
            "Alterne entre hits reconnaissables et morceaux entrainants. "
            "Organise pour maintenir une energie constante avec des pics. "
            "Les morceaux les plus iconiques vont aux moments strategiques."
        ),
        buckets=["opener_peak", "hits_majeurs", "bangers", "climax"],
        energy_curve="peak_sustained",
        bpm_range=(120, 135),
    ),
    "closing": DJProfile(
        name="closing",
        description="Set de cloture: descente en energie, finir en beaute",
        system_prompt=(
            "Tu tries les morceaux pour un set de closing. "
            "Commence avec de l'energie puis descends progressivement. "
            "Finis avec des morceaux emotionnels ou nostalgiques. "
            "Les derniers morceaux doivent donner envie de revenir."
        ),
        buckets=["encore_energie", "descente", "emotionnel", "final"],
        energy_curve="descending",
        bpm_range=(100, 130),
    ),
    "open_format": DJProfile(
        name="open_format",
        description="Open format: melange de genres, adaptable a tout public",
        system_prompt=(
            "Tu tries les morceaux pour un set open format. "
            "Melange les genres intelligemment (pop, hip-hop, dance, latino, classiques). "
            "Organise par blocs thematiques avec des transitions genre-a-genre. "
            "Chaque bloc doit avoir 3-5 morceaux du meme univers. "
            "Varie l'energie entre les blocs."
        ),
        buckets=["classiques_80s_90s", "pop_dance", "hip_hop_rnb", "latino_tropical", "bangers_actuels"],
        energy_curve="wave",
    ),
}


def get_profile(name: str) -> DJProfile:
    """Get a DJ profile by name."""
    if name not in BUILTIN_PROFILES:
        available = ", ".join(BUILTIN_PROFILES.keys())
        raise ValueError(f"Profil inconnu: {name}. Disponibles: {available}")
    return BUILTIN_PROFILES[name]


def list_profiles() -> list[DJProfile]:
    """List all available DJ profiles."""
    return list(BUILTIN_PROFILES.values())


# ── Audio Analysis ──────────────────────────────────────────────────


def analyze_tracks(
    tracks: list[TrackRecord],
    download_results: dict[str, DownloadResult],
) -> dict[str, AudioFeatures]:
    """Analyze audio features for downloaded tracks.

    Uses a hybrid approach:
    - Spotify metadata (popularity, explicit) as energy/vibe proxies
    - Simple heuristics based on track metadata
    - File duration validation
    """
    results: dict[str, AudioFeatures] = {}
    log.info("Analyzing %d tracks", len(tracks))

    for track in tracks:
        dr = download_results.get(track.track_uri)
        if not dr or dr.status != "completed" or not dr.local_path:
            continue

        features = _analyze_single(track, dr.local_path)
        results[track.track_uri] = features

    log.info("Analysis done: %d tracks analyzed", len(results))
    console.print(f"Analyse: [green]{len(results)}[/green] pistes analysees")
    return results


def _analyze_single(track: TrackRecord, file_path: Path) -> AudioFeatures:
    """Analyze a single track. Uses heuristics + optional librosa if available."""
    features = AudioFeatures()

    # Estimate energy from Spotify popularity (rough proxy)
    features.energy = min(1.0, track.popularity / 100.0) if track.popularity else 0.5

    # Estimate danceability from title/genre hints
    features.danceability = _estimate_danceability(track)

    # Valence proxy (happy vs sad energy)
    features.valence_proxy = _estimate_valence(track)

    # Try to get BPM from file if librosa is available
    bpm = _try_detect_bpm(file_path)
    if bpm:
        features.bpm = bpm

    # Vocal/instrumental proxy from title
    features.vocal_instrumental = _estimate_vocal_instrumental(track)

    log.debug("Analyzed %s: energy=%.2f dance=%.2f bpm=%s", track.title, features.energy, features.danceability, features.bpm)
    return features


def _estimate_danceability(track: TrackRecord) -> float:
    """Estimate danceability from metadata heuristics."""
    title_lower = track.title.lower()
    artists_lower = " ".join(track.artists).lower()
    combined = f"{title_lower} {artists_lower}"

    score = 0.5  # Default

    # High danceability indicators
    dance_keywords = [
        "dance", "party", "groove", "funk", "disco", "club",
        "bounce", "booty", "shake", "move", "jam", "boom",
        "fiesta", "bailar", "danza", "samba", "gaou",
    ]
    for kw in dance_keywords:
        if kw in combined:
            score += 0.1

    # Low danceability indicators
    chill_keywords = ["chill", "slow", "ballad", "acoustic", "unplugged"]
    for kw in chill_keywords:
        if kw in combined:
            score -= 0.1

    return max(0.0, min(1.0, score))


def _estimate_valence(track: TrackRecord) -> float:
    """Estimate mood valence from metadata."""
    title_lower = track.title.lower()

    happy_keywords = [
        "happy", "love", "sun", "alive", "good", "fun",
        "excited", "fresh", "celebrate", "joy",
    ]
    sad_keywords = [
        "cry", "sad", "lost", "dark", "pain", "break",
        "lonely", "hurt", "demon", "devil",
    ]

    score = 0.5
    for kw in happy_keywords:
        if kw in title_lower:
            score += 0.08
    for kw in sad_keywords:
        if kw in title_lower:
            score -= 0.08

    return max(0.0, min(1.0, score))


def _estimate_vocal_instrumental(track: TrackRecord) -> float:
    """0 = vocal, 1 = instrumental."""
    title_lower = track.title.lower()
    instrumental_hints = ["instrumental", "remix", "dub mix", "extended"]
    for hint in instrumental_hints:
        if hint in title_lower:
            return 0.7
    return 0.2  # Most tracks are vocal


def _try_detect_bpm(file_path: Path) -> float | None:
    """Try to detect BPM using librosa if available. Returns None if not possible."""
    try:
        import librosa
        y, sr = librosa.load(str(file_path), duration=30)
        tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
        return float(tempo[0]) if hasattr(tempo, '__len__') else float(tempo)
    except ImportError:
        log.debug("librosa not available, skipping BPM detection")
        return None
    except Exception as e:
        log.debug("BPM detection failed for %s: %s", file_path, e)
        return None
