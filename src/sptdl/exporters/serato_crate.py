"""Serato DJ crate exporter (best effort).

Writes binary .crate files compatible with Serato DJ Pro / Lite.
Serato stores crates in ~/Music/_Serato_/SubCrates/ on macOS.

Binary format reference (reverse-engineered):
  - File header: vrsn tag with version string
  - Each track: otrk container with ptrk file-path entry
  - All strings are UTF-16BE encoded
  - All lengths are 4-byte big-endian unsigned integers

This is a best-effort implementation. If anything fails, the caller
should fall back to M3U export.
"""

from __future__ import annotations

import struct
from pathlib import Path

from rich.console import Console

from sptdl.models import DownloadResult, SortDecision, TrackRecord

console = Console()

# ── Serato paths ───────────────────────────────────────────────────

_SERATO_ROOT = Path.home() / "Music" / "_Serato_"
_SUBCRATES_DIR = _SERATO_ROOT / "SubCrates"

_VERSION_STRING = "81.0/Serato ScratchLive Crate"


# ── Binary helpers ─────────────────────────────────────────────────


def _encode_utf16be(text: str) -> bytes:
    """Encode a string as UTF-16 big-endian (no BOM)."""
    return text.encode("utf-16-be")


def _build_vrsn_tag() -> bytes:
    """Build the file header vrsn tag.

    Format: b'vrsn' + uint32 length + UTF-16BE version string
    """
    version_bytes = _encode_utf16be(_VERSION_STRING)
    return b"vrsn" + struct.pack(">I", len(version_bytes)) + version_bytes


def _build_ptrk_tag(file_path: str) -> bytes:
    """Build a ptrk (path-to-track) tag.

    Format: b'ptrk' + uint32 length + UTF-16BE file path
    """
    path_bytes = _encode_utf16be(file_path)
    return b"ptrk" + struct.pack(">I", len(path_bytes)) + path_bytes


def _build_otrk_tag(file_path: str) -> bytes:
    """Build an otrk (outer-track) container tag.

    Format: b'otrk' + uint32 length + ptrk inner content
    """
    inner = _build_ptrk_tag(file_path)
    return b"otrk" + struct.pack(">I", len(inner)) + inner


def _build_crate_bytes(file_paths: list[str]) -> bytes:
    """Assemble a complete Serato .crate file as bytes."""
    buf = bytearray()
    buf.extend(_build_vrsn_tag())
    for fp in file_paths:
        buf.extend(_build_otrk_tag(fp))
    return bytes(buf)


# ── Public API ─────────────────────────────────────────────────────


def serato_available() -> bool:
    """Check whether the Serato directory structure exists on this system."""
    return _SERATO_ROOT.is_dir()


def export_serato_crate(
    decisions: list[SortDecision],
    tracks: list[TrackRecord],
    download_results: dict[str, DownloadResult],
    crate_name: str,
    out_path: Path | None = None,
) -> tuple[Path | None, int, int]:
    """Export a Serato .crate file from sort decisions.

    Parameters
    ----------
    decisions:
        Sort decisions (will be ordered by rank).
    tracks:
        Track catalogue for metadata lookup.
    download_results:
        Download results keyed by track_uri, used to resolve local paths.
    crate_name:
        Name of the Serato crate (becomes the filename).
    out_path:
        Explicit output path. If ``None``, writes to the default Serato
        SubCrates directory.

    Returns
    -------
    tuple[Path | None, int, int]
        (path_written, tracks_included, tracks_skipped).
        ``path_written`` is ``None`` when the export fails entirely.
    """
    try:
        # Build a quick lookup for track metadata
        track_map: dict[str, TrackRecord] = {t.track_uri: t for t in tracks}

        # Sort decisions by rank
        sorted_decisions = sorted(decisions, key=lambda d: d.rank)

        included: list[str] = []
        skipped = 0

        for decision in sorted_decisions:
            uri = decision.track_uri
            result = download_results.get(uri)

            # Skip tracks without a successful download / local file
            if result is None or result.local_path is None:
                track_info = track_map.get(uri)
                label = track_info.title if track_info else uri
                console.print(
                    f"  [dim]SKIP[/dim] {label} -- no local file"
                )
                skipped += 1
                continue

            if result.status not in ("completed", "skipped"):
                track_info = track_map.get(uri)
                label = track_info.title if track_info else uri
                console.print(
                    f"  [dim]SKIP[/dim] {label} -- status {result.status}"
                )
                skipped += 1
                continue

            # Resolve to absolute path string for Serato
            local_path = result.local_path.resolve()
            if not local_path.exists():
                track_info = track_map.get(uri)
                label = track_info.title if track_info else uri
                console.print(
                    f"  [dim]SKIP[/dim] {label} -- file not found: {local_path}"
                )
                skipped += 1
                continue

            included.append(str(local_path))

        if not included:
            console.print(
                "[yellow]Serato crate vide, aucun fichier valide[/yellow]"
            )
            return (None, 0, skipped)

        # Build the binary payload
        crate_bytes = _build_crate_bytes(included)

        # Determine output path
        if out_path is None:
            out_path = _SUBCRATES_DIR / f"{crate_name}.crate"

        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(crate_bytes)

        console.print(
            f"[green]Serato crate ecrit:[/green] {out_path} "
            f"({len(included)} pistes, {skipped} ignorees)"
        )
        return (out_path, len(included), skipped)

    except Exception as exc:  # noqa: BLE001
        console.print(
            f"[red]Erreur export Serato crate:[/red] {exc}"
        )
        return (None, 0, len(decisions))


def export_serato_crates_by_bucket(
    decisions: list[SortDecision],
    tracks: list[TrackRecord],
    download_results: dict[str, DownloadResult],
    out_dir: Path | None = None,
) -> dict[str, Path]:
    """Create one Serato crate per target_bucket.

    Parameters
    ----------
    decisions:
        All sort decisions (will be grouped by ``target_bucket``).
    tracks:
        Track catalogue for metadata lookup.
    download_results:
        Download results keyed by track_uri.
    out_dir:
        Output directory. If ``None``, writes to the default Serato
        SubCrates directory.

    Returns
    -------
    dict[str, Path]
        Mapping of bucket name to the written crate path.
        Buckets that failed to export are omitted.
    """
    # Group decisions by bucket
    buckets: dict[str, list[SortDecision]] = {}
    for d in decisions:
        bucket = d.target_bucket or "default"
        buckets.setdefault(bucket, []).append(d)

    console.print(
        f"[cyan]Export Serato:[/cyan] {len(buckets)} bucket(s) "
        f"a partir de {len(decisions)} decisions"
    )

    result_map: dict[str, Path] = {}

    for bucket_name, bucket_decisions in buckets.items():
        # Sanitise bucket name for filesystem use
        safe_name = (
            bucket_name.replace("/", "-")
            .replace("\\", "-")
            .replace(":", "-")
            .strip()
        )
        if not safe_name:
            safe_name = "default"

        crate_out = (Path(out_dir) / f"{safe_name}.crate") if out_dir else None

        path, included, skipped = export_serato_crate(
            decisions=bucket_decisions,
            tracks=tracks,
            download_results=download_results,
            crate_name=safe_name,
            out_path=crate_out,
        )

        if path is not None:
            result_map[bucket_name] = path

    if result_map:
        console.print(
            f"[green]Serato export OK:[/green] "
            f"{len(result_map)}/{len(buckets)} crate(s) ecrits"
        )
    else:
        console.print(
            "[yellow]Aucun crate Serato genere[/yellow]"
        )

    return result_map
