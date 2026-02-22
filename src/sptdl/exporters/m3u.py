"""M3U8 playlist exporter for DJ set plans."""

from __future__ import annotations

from pathlib import Path

from rich.console import Console

from sptdl.models import DownloadResult, SortDecision, TrackRecord

console = Console()


# ── M3U Export ────────────────────────────────────────────────────


def export_m3u(
    decisions: list[SortDecision],
    tracks: list[TrackRecord],
    download_results: dict[str, DownloadResult],
    out_path: Path,
) -> tuple[Path, int, int]:
    """Export an extended M3U8 playlist from sort decisions.

    Returns (path_written, tracks_included, tracks_skipped).
    """
    track_map: dict[str, TrackRecord] = {t.track_uri: t for t in tracks}
    sorted_decisions = sorted(decisions, key=lambda d: d.rank)

    out_path.parent.mkdir(parents=True, exist_ok=True)

    included = 0
    skipped = 0

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")

        for decision in sorted_decisions:
            track = track_map.get(decision.track_uri)
            if track is None:
                skipped += 1
                continue

            dr = download_results.get(decision.track_uri)
            if dr is None or dr.local_path is None:
                skipped += 1
                continue

            local_path = dr.local_path.resolve()
            if not local_path.exists():
                skipped += 1
                continue

            # Duration in whole seconds
            duration_sec = track.duration_ms // 1000 if track.duration_ms > 0 else -1
            artists_str = "; ".join(track.artists) if track.artists else "Unknown"
            display = f"{artists_str} - {track.title}"

            f.write(f"#EXTINF:{duration_sec},{display}\n")
            f.write(f"{local_path}\n")
            included += 1

    console.print(
        f"[green]M3U exporte:[/green] {out_path} "
        f"({included} pistes, {skipped} ignorees)"
    )
    return (out_path, included, skipped)


def export_m3u_by_bucket(
    decisions: list[SortDecision],
    tracks: list[TrackRecord],
    download_results: dict[str, DownloadResult],
    out_dir: Path,
) -> dict[str, Path]:
    """Create one M3U8 per target_bucket.

    Returns a mapping of bucket name to M3U path.
    """
    buckets: dict[str, list[SortDecision]] = {}
    for d in decisions:
        bucket = d.target_bucket or "default"
        buckets.setdefault(bucket, []).append(d)

    console.print(
        f"[cyan]Export M3U:[/cyan] {len(buckets)} bucket(s) "
        f"a partir de {len(decisions)} decisions"
    )

    result_map: dict[str, Path] = {}

    for bucket_name, bucket_decisions in buckets.items():
        safe_name = _sanitize_filename(bucket_name)
        m3u_path = out_dir / f"{safe_name}.m3u8"

        path, included, skipped = export_m3u(
            decisions=bucket_decisions,
            tracks=tracks,
            download_results=download_results,
            out_path=m3u_path,
        )
        result_map[bucket_name] = path

    return result_map


def _sanitize_filename(name: str) -> str:
    """Replace path-unsafe characters for use as filename."""
    unsafe = "/\\:*?\"<>|"
    result = name
    for ch in unsafe:
        result = result.replace(ch, "_")
    return result.strip() or "default"
