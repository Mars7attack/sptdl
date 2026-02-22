"""Multi-provider AI sorter for DJ track classification."""

from __future__ import annotations

import json
from typing import Protocol

from rich.console import Console

from sptdl.models import AudioFeatures, DJProfile, SortDecision, TrackRecord

console = Console()

import logging

log = logging.getLogger(__name__)


# ── Provider Protocol ───────────────────────────────────────────────


class AIProvider(Protocol):
    """Interface commune pour les providers IA."""

    def sort_tracks(
        self,
        tracks: list[dict],
        profile: DJProfile,
        style_prompt: str | None,
    ) -> list[SortDecision]: ...


def _coerce_provider_track(raw: dict) -> tuple[TrackRecord, AudioFeatures]:
    """Normalize provider payloads that may use `uri` or `track_uri`."""
    track_uri = str(raw.get("track_uri") or raw.get("uri") or "")
    artists_raw = raw.get("artists")
    if isinstance(artists_raw, list):
        artists = [str(a) for a in artists_raw]
    elif artists_raw:
        artists = [str(artists_raw)]
    else:
        artists = []

    track = TrackRecord(
        track_uri=track_uri,
        title=str(raw.get("title", "")),
        artists=artists,
        album=str(raw.get("album", "")),
        duration_ms=int(raw.get("duration_ms", 0) or 0),
        popularity=int(raw.get("popularity", 0) or 0),
        explicit=bool(raw.get("explicit", False)),
    )
    features = AudioFeatures(
        bpm=float(raw.get("bpm", 0.0) or 0.0),
        energy=float(raw.get("energy", 0.0) or 0.0),
        danceability=float(raw.get("danceability", 0.0) or 0.0),
        valence_proxy=float(raw.get("valence", 0.0) or 0.0),
        vocal_instrumental=float(raw.get("vocal_instrumental", 0.0) or 0.0),
    )
    return track, features


def _prepare_provider_prompt_inputs(
    tracks: list[dict],
) -> tuple[list[TrackRecord], dict[str, AudioFeatures]]:
    """Build TrackRecord+features inputs used to build AI prompts."""
    track_records: list[TrackRecord] = []
    features: dict[str, AudioFeatures] = {}
    for raw in tracks:
        track, feat = _coerce_provider_track(raw)
        track_records.append(track)
        if track.track_uri:
            features[track.track_uri] = feat
    return track_records, features


# ── Prompt Building ─────────────────────────────────────────────────


def build_sort_prompt(
    tracks: list[TrackRecord],
    features: dict[str, AudioFeatures],
    profile: DJProfile,
    style_prompt: str | None = None,
) -> str:
    """Build the structured prompt for AI sorting."""
    track_data = []
    for t in tracks:
        feat = features.get(t.track_uri, AudioFeatures())
        track_data.append({
            "track_uri": t.track_uri,
            "title": t.title,
            "artists": t.artists,
            "album": t.album,
            "duration_ms": t.duration_ms,
            "popularity": t.popularity,
            "explicit": t.explicit,
            "bpm": feat.bpm,
            "energy": feat.energy,
            "danceability": feat.danceability,
            "valence": feat.valence_proxy,
            "vocal_instrumental": feat.vocal_instrumental,
        })

    buckets_str = ", ".join(f'"{b}"' for b in profile.buckets)

    prompt = f"""Tu es un DJ professionnel qui organise un set musical.

## Profil: {profile.name}
{profile.system_prompt}

## Buckets disponibles
{buckets_str}

## Courbe d'energie souhaitee
{profile.energy_curve or "libre"}

"""
    if profile.bpm_range:
        prompt += f"## Plage BPM cible: {profile.bpm_range[0]}-{profile.bpm_range[1]}\n\n"

    if style_prompt:
        prompt += f"""## Instructions supplementaires de l'utilisateur
{style_prompt}

"""

    prompt += f"""## Morceaux a trier
{json.dumps(track_data, ensure_ascii=False, indent=2)}

## Format de sortie requis
Reponds UNIQUEMENT avec un JSON valide (pas de markdown, pas de texte autour).
Le JSON doit etre un array d'objets avec exactement ces champs:
[
  {{
    "track_uri": "spotify:track:xxx",
    "rank": 1,
    "target_bucket": "nom_du_bucket",
    "transition_note": "note courte sur comment enchainer avec le morceau suivant",
    "ai_reason": "pourquoi ce morceau est place ici",
    "confidence": 0.85
  }}
]

Trie TOUS les {len(tracks)} morceaux. Le rank commence a 1.
"""
    return prompt


# ── Provider Implementations ────────────────────────────────────────


class ClaudeProvider:
    """Anthropic Claude API provider."""

    def __init__(self, api_key: str, model: str = "claude-sonnet-4-20250514"):
        self.api_key = api_key
        self.model = model

    def sort_tracks(
        self,
        tracks: list[dict],
        profile: DJProfile,
        style_prompt: str | None,
    ) -> list[SortDecision]:
        import anthropic

        client = anthropic.Anthropic(api_key=self.api_key)

        track_records, features = _prepare_provider_prompt_inputs(tracks)
        prompt = build_sort_prompt(track_records, features, profile, style_prompt)

        message = client.messages.create(
            model=self.model,
            max_tokens=8192,
            messages=[{"role": "user", "content": prompt}],
        )

        return _parse_ai_response(message.content[0].text, "claude")


class OpenAIProvider:
    """OpenAI API provider."""

    def __init__(self, api_key: str, model: str = "gpt-4o"):
        self.api_key = api_key
        self.model = model

    def sort_tracks(
        self,
        tracks: list[dict],
        profile: DJProfile,
        style_prompt: str | None,
    ) -> list[SortDecision]:
        import openai

        client = openai.OpenAI(api_key=self.api_key)

        track_records, features = _prepare_provider_prompt_inputs(tracks)
        prompt = build_sort_prompt(track_records, features, profile, style_prompt)

        response = client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=8192,
            response_format={"type": "json_object"},
        )

        text = response.choices[0].message.content or "[]"
        return _parse_ai_response(text, "openai")


class GeminiProvider:
    """Google Gemini API provider."""

    def __init__(self, api_key: str, model: str = "gemini-2.0-flash"):
        self.api_key = api_key
        self.model = model

    def sort_tracks(
        self,
        tracks: list[dict],
        profile: DJProfile,
        style_prompt: str | None,
    ) -> list[SortDecision]:
        import google.generativeai as genai

        genai.configure(api_key=self.api_key)
        model = genai.GenerativeModel(self.model)

        track_records, features = _prepare_provider_prompt_inputs(tracks)
        prompt = build_sort_prompt(track_records, features, profile, style_prompt)

        response = model.generate_content(prompt)
        return _parse_ai_response(response.text, "gemini")


# ── Response Parsing ────────────────────────────────────────────────


def _parse_ai_response(text: str, provider: str) -> list[SortDecision]:
    """Parse AI JSON response into SortDecision list."""
    # Strip markdown code fences if present
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:])
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        log.error("AI JSON parse error (%s): %s. Raw response: %s", provider, e, text[:2000])
        console.print(f"[red]Erreur parsing JSON IA ({provider}):[/red] {e}")
        console.print(f"[dim]Reponse brute: {text[:500]}[/dim]")
        return []

    # Handle both array and {"tracks": [...]} formats
    if isinstance(data, dict):
        for key in ("tracks", "results", "sorted", "decisions"):
            if key in data and isinstance(data[key], list):
                data = data[key]
                break
        else:
            log.error("Unexpected AI JSON format from %s: keys=%s", provider, list(data.keys()) if isinstance(data, dict) else type(data))
            console.print(f"[red]Format JSON inattendu de {provider}[/red]")
            return []

    decisions = []
    for item in data:
        try:
            decisions.append(SortDecision(
                track_uri=item.get("track_uri", ""),
                rank=item.get("rank", 0),
                target_bucket=item.get("target_bucket", ""),
                transition_note=item.get("transition_note", ""),
                ai_reason=item.get("ai_reason", ""),
                confidence=float(item.get("confidence", 0.0)),
                provider_used=provider,
            ))
        except (KeyError, ValueError) as e:
            log.warning("Invalid AI sort item: %s", e)
            console.print(f"[yellow]Warning: item invalide ignore: {e}[/yellow]")

    return decisions


# ── Heuristic Fallback ──────────────────────────────────────────────


def heuristic_sort(
    tracks: list[TrackRecord],
    features: dict[str, AudioFeatures],
    profile: DJProfile,
) -> list[SortDecision]:
    """Deterministic heuristic sort when AI is unavailable."""
    log.info("Heuristic sort: %d tracks, profile=%s", len(tracks), profile.name)
    # Score tracks by energy
    scored = []
    for track in tracks:
        feat = features.get(track.track_uri, AudioFeatures())
        score = feat.energy * 0.4 + feat.danceability * 0.3 + (feat.bpm / 200) * 0.3
        scored.append((track, feat, score))

    # Sort by energy curve
    if profile.energy_curve in ("ascending", ""):
        scored.sort(key=lambda x: x[2])
    elif profile.energy_curve == "descending":
        scored.sort(key=lambda x: -x[2])
    elif profile.energy_curve == "peak_sustained":
        scored.sort(key=lambda x: -x[2])
    elif profile.energy_curve == "wave":
        # Alternate high/low energy in blocks
        scored.sort(key=lambda x: x[2])
        mid = len(scored) // 2
        interleaved = []
        lo, hi = scored[:mid], scored[mid:]
        for i in range(max(len(lo), len(hi))):
            if i < len(lo):
                interleaved.append(lo[i])
            if i < len(hi):
                interleaved.append(hi[i])
        scored = [(t, f, s) for t, f, s in interleaved] if interleaved else scored

    # Assign to buckets evenly
    bucket_count = len(profile.buckets) or 1
    per_bucket = max(1, len(scored) // bucket_count)

    decisions = []
    for i, (track, feat, score) in enumerate(scored):
        bucket_idx = min(i // per_bucket, bucket_count - 1)
        decisions.append(SortDecision(
            track_uri=track.track_uri,
            rank=i + 1,
            target_bucket=profile.buckets[bucket_idx] if profile.buckets else "default",
            transition_note="",
            ai_reason=f"heuristique: energy={feat.energy:.2f}, dance={feat.danceability:.2f}",
            confidence=0.5,
            provider_used="heuristic",
        ))

    return decisions


# ── Main Sort Entry Point ───────────────────────────────────────────


def sort_tracks_ai(
    tracks: list[TrackRecord],
    features: dict[str, AudioFeatures],
    profile: DJProfile,
    style_prompt: str | None = None,
    provider_name: str | None = None,
    no_ai: bool = False,
    max_retries: int = 3,
) -> list[SortDecision]:
    """Sort tracks using AI or heuristic fallback.

    Args:
        tracks: Tracks to sort.
        features: Audio features per track.
        profile: DJ profile to use.
        style_prompt: Optional free-form instructions.
        provider_name: AI provider (claude, openai, gemini).
        no_ai: If True, use heuristic only.
        max_retries: Retry count for AI calls.
    """
    if no_ai:
        console.print("[yellow]Mode heuristique (--no-ai)[/yellow]")
        return heuristic_sort(tracks, features, profile)

    # Try to get AI provider
    provider, active_provider_name = _get_provider(provider_name)
    if provider is None:
        console.print("[yellow]Aucun provider IA configure, fallback heuristique[/yellow]")
        return heuristic_sort(tracks, features, profile)

    # Prepare track data for AI
    track_data = []
    for t in tracks:
        feat = features.get(t.track_uri, AudioFeatures())
        track_data.append({
            "track_uri": t.track_uri,
            "title": t.title,
            "artists": t.artists,
            "album": t.album,
            "duration_ms": t.duration_ms,
            "popularity": t.popularity,
            "explicit": t.explicit,
            "bpm": feat.bpm,
            "energy": feat.energy,
            "danceability": feat.danceability,
        })

    # Retry loop
    import time

    log.info("AI sort: using %s for %d tracks (profile=%s)", active_provider_name, len(tracks), profile.name)

    for attempt in range(max_retries):
        try:
            log.debug("AI sort attempt %d/%d", attempt + 1, max_retries)
            console.print(
                f"[cyan]Tri IA ({active_provider_name})...[/cyan]"
                + (f" tentative {attempt + 1}/{max_retries}" if attempt > 0 else "")
            )
            decisions = provider.sort_tracks(track_data, profile, style_prompt)
            if decisions:
                log.info("AI sort success: %d decisions from %s", len(decisions), active_provider_name)
                console.print(f"[green]Tri IA OK:[/green] {len(decisions)} decisions")
                return decisions
            log.warning("AI sort returned empty response, retrying")
            console.print("[yellow]Reponse IA vide, retry...[/yellow]")
        except Exception as e:
            log.error("AI sort error (attempt %d): %s", attempt + 1, e, exc_info=True)
            console.print(f"[yellow]Erreur IA: {e}[/yellow]")
            if attempt < max_retries - 1:
                wait = 2 ** attempt
                console.print(f"[dim]Retry dans {wait}s...[/dim]")
                time.sleep(wait)

    log.warning("AI unavailable after %d retries, falling back to heuristic", max_retries)
    console.print("[yellow]IA indisponible apres retries, fallback heuristique[/yellow]")
    return heuristic_sort(tracks, features, profile)


def _get_provider(name: str | None) -> tuple[AIProvider | None, str | None]:
    """Get an AI provider instance from config."""
    from sptdl.config import ensure_config

    config = ensure_config()
    provider_name = name or config.ai.default_provider

    if provider_name == "claude" and config.ai.anthropic_api_key:
        return ClaudeProvider(config.ai.anthropic_api_key), "claude"
    elif provider_name == "openai" and config.ai.openai_api_key:
        return OpenAIProvider(config.ai.openai_api_key), "openai"
    elif provider_name == "gemini" and config.ai.gemini_api_key:
        return GeminiProvider(config.ai.gemini_api_key), "gemini"

    # Check all providers as fallback
    if config.ai.anthropic_api_key:
        return ClaudeProvider(config.ai.anthropic_api_key), "claude"
    if config.ai.openai_api_key:
        return OpenAIProvider(config.ai.openai_api_key), "openai"
    if config.ai.gemini_api_key:
        return GeminiProvider(config.ai.gemini_api_key), "gemini"

    return None, None
