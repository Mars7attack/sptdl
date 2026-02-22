"""Data models for spt-dl."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field


class TrackRecord(BaseModel):
    """A track from Spotify."""

    track_uri: str
    isrc: str | None = None
    title: str
    artists: list[str]
    album: str = ""
    duration_ms: int = 0
    playlist_source: str = ""
    source_rank: int = 0
    album_art_url: str = ""
    popularity: int = 0
    explicit: bool = False
    added_at: str = ""


class DownloadResult(BaseModel):
    """Result of downloading a track."""

    track: TrackRecord
    local_path: Path | None = None
    matched_title: str = ""
    provider: str = "ytmusic"
    confidence: float = 0.0
    attempts: int = 0
    status: Literal["pending", "downloading", "completed", "failed", "skipped"] = (
        "pending"
    )
    file_format: str = ""
    error: str = ""


class AudioFeatures(BaseModel):
    """DJ-relevant audio analysis."""

    bpm: float = 0.0
    energy: float = 0.0
    danceability: float = 0.0
    valence_proxy: float = 0.0
    key_estimate: str = ""
    intro_outro_score: float = 0.0
    vocal_instrumental: float = 0.0


class TagResult(BaseModel):
    """Result of tagging a file."""

    track_uri: str
    tagged_path: Path | None = None
    tag_format: str = ""
    success: bool = False
    error: str = ""


class SortDecision(BaseModel):
    """AI sorting decision for one track."""

    track_uri: str
    rank: int = 0
    target_bucket: str = ""
    transition_note: str = ""
    ai_reason: str = ""
    confidence: float = 0.0
    provider_used: str = ""


class ExportRow(BaseModel):
    """A row in the intelligent CSV export."""

    set_order: int
    bucket: str
    track: str
    artists: str
    bpm: float = 0.0
    energy: float = 0.0
    key: str = ""
    mix_in_hint: str = ""
    mix_out_hint: str = ""
    ai_reason: str = ""
    confidence: float = 0.0
    file_path: str = ""


class Manifest(BaseModel):
    """Collection of tracks for a run."""

    id: str = Field(default_factory=lambda: str(uuid4()))
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    source: str  # "spotify_url", "csv", "mixed"
    source_ref: str = ""
    tracks: list[TrackRecord] = []


class RunState(BaseModel):
    """Persistent state for resume functionality."""

    manifest_id: str
    phase: Literal[
        "ingest", "download", "match", "tag", "analyze", "sort", "export", "done"
    ] = "ingest"
    downloads: dict[str, DownloadResult] = {}
    tags: dict[str, TagResult] = {}
    features: dict[str, AudioFeatures] = {}
    sort_decisions: list[SortDecision] = []
    errors: list[str] = []
    updated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class DJProfile(BaseModel):
    """A preset DJ sorting profile."""

    name: str
    description: str
    system_prompt: str
    buckets: list[str]
    energy_curve: str = ""
    bpm_range: tuple[int, int] | None = None
