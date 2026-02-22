"""Intelligent CSV exporter for DJ set plans."""

from __future__ import annotations

import csv
from pathlib import Path

from rich.console import Console

from sptdl.models import (
    AudioFeatures,
    DownloadResult,
    ExportRow,
    SortDecision,
    TrackRecord,
)

console = Console()


# ── CSV Export ────────────────────────────────────────────────────


def export_csv(
    decisions: list[SortDecision],
    tracks: list[TrackRecord],
    features: dict[str, AudioFeatures],
    download_results: dict[str, DownloadResult],
    out_path: Path,
) -> Path:
    """Export an enriched DJ set CSV from sort decisions.

    Joins sort decisions with track metadata, audio features, and
    local file paths into a single CSV with all info a DJ needs.

    Returns the path written.
    """
    track_map: dict[str, TrackRecord] = {t.track_uri: t for t in tracks}
    sorted_decisions = sorted(decisions, key=lambda d: d.rank)

    rows = _build_rows(sorted_decisions, track_map, features, download_results)

    out_path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = list(ExportRow.model_fields.keys())
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row.model_dump())

    console.print(
        f"[green]CSV exporte:[/green] {out_path} ({len(rows)} pistes)"
    )
    return out_path


def _build_rows(
    sorted_decisions: list[SortDecision],
    track_map: dict[str, TrackRecord],
    features: dict[str, AudioFeatures],
    download_results: dict[str, DownloadResult],
) -> list[ExportRow]:
    """Build ExportRow list from sorted decisions + metadata."""
    rows: list[ExportRow] = []

    for i, decision in enumerate(sorted_decisions):
        track = track_map.get(decision.track_uri)
        if track is None:
            continue

        feat = features.get(decision.track_uri, AudioFeatures())
        dr = download_results.get(decision.track_uri)
        file_path = str(dr.local_path.resolve()) if dr and dr.local_path else ""

        # Mix hints: current decision's transition_note is our mix_in,
        # next decision's transition_note is our mix_out
        mix_in = decision.transition_note
        mix_out = ""
        if i + 1 < len(sorted_decisions):
            mix_out = sorted_decisions[i + 1].transition_note

        artists_str = "; ".join(track.artists) if track.artists else ""

        rows.append(ExportRow(
            set_order=decision.rank,
            bucket=decision.target_bucket,
            track=track.title,
            artists=artists_str,
            bpm=round(feat.bpm, 1),
            energy=round(feat.energy, 2),
            key=feat.key_estimate,
            mix_in_hint=mix_in,
            mix_out_hint=mix_out,
            ai_reason=decision.ai_reason,
            confidence=round(decision.confidence, 2),
            file_path=file_path,
        ))

    return rows
