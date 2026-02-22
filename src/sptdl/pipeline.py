"""End-to-end pipeline: ingest -> download -> sort -> export."""

from __future__ import annotations

from pathlib import Path

from rich.console import Console

from sptdl.models import Manifest, RunState

console = Console()

import logging
import time as _time

log = logging.getLogger(__name__)


def run_pipeline(
    *,
    spotify_url: str | None = None,
    csv_path: Path | None = None,
    profile_name: str = "open_format",
    style_prompt: str | None = None,
    out_dir: Path = Path("output"),
    ai_provider: str | None = None,
    no_ai: bool = False,
    concurrency: int = 4,
    resume: bool = False,
    dry_run: bool = False,
) -> None:
    """Execute the full spt-dl pipeline."""
    from sptdl.ai_sorter import sort_tracks_ai
    from sptdl.analyzer import analyze_tracks, get_profile
    from sptdl.downloader import download_tracks
    from sptdl.exporters.csv_export import export_csv
    from sptdl.exporters.m3u import export_m3u, export_m3u_by_bucket
    from sptdl.exporters.serato_crate import (
        export_serato_crates_by_bucket,
        serato_available,
    )
    from sptdl.matcher import match_tracks_to_files
    from sptdl.spotify_client import (
        deduplicate_tracks,
        ingest_csv,
        ingest_spotify_url,
        save_manifest,
    )
    from sptdl.state_store import load_state, save_state
    from sptdl.tagger import tag_tracks

    audio_dir = out_dir / "audio"
    export_dir = out_dir / "exports"
    manifest_path = out_dir / "manifest.json"
    plan_path = out_dir / "set_plan.json"

    # ── Resume or fresh start ─────────────────────────────────
    state: RunState | None = None
    if resume:
        state = load_state(out_dir)
        if state:
            console.print(
                f"[cyan]Reprise depuis phase:[/cyan] {state.phase}"
            )

    try:
        # ── Phase: ingest ─────────────────────────────────────────
        if state is None or state.phase == "ingest":
            console.print("\n[bold]== Phase 1: Ingestion ==[/bold]")
            log.info("Phase ingest: start (source=%s)", spotify_url or csv_path)

            if csv_path:
                manifest = ingest_csv(csv_path)
            elif spotify_url:
                manifest = ingest_spotify_url(spotify_url)
            else:
                console.print("[bold red]Erreur: aucune source specifiee[/bold red]")
                return

            manifest.tracks = deduplicate_tracks(manifest.tracks)
            log.info("Phase ingest: done (%d tracks)", len(manifest.tracks))

            if not dry_run:
                save_manifest(manifest, manifest_path)

            state = RunState(
                manifest_id=manifest.id,
                phase="download",
            )
            if not dry_run:
                save_state(state, out_dir)
        else:
            from sptdl.spotify_client import load_manifest
            manifest = load_manifest(manifest_path)

        # ── Phase: download ───────────────────────────────────────
        if state.phase in ("download", "match", "tag"):
            console.print(f"\n[bold]== Phase 2: Telechargement ({len(manifest.tracks)} pistes) ==[/bold]")
            log.info("Phase download: start (%d tracks)", len(manifest.tracks))

            if dry_run:
                console.print("[dim]--dry-run: telechargement simule[/dim]")
                download_results = {}
                state.phase = "analyze"
            else:
                download_results = download_tracks(
                    manifest.tracks,
                    audio_dir,
                    concurrency=concurrency,
                    max_retries=3,
                    existing_results=state.downloads if state.downloads else None,
                )

                # Match unmatched
                unmatched = [
                    t for t in manifest.tracks
                    if download_results.get(t.track_uri) is None
                    or download_results[t.track_uri].status == "failed"
                ]
                if unmatched:
                    console.print(
                        f"Matching [cyan]{len(unmatched)}[/cyan] pistes non resolues..."
                    )
                    matched = match_tracks_to_files(unmatched, audio_dir)
                    download_results.update(matched)

                # Tag
                tag_tracks(manifest.tracks, download_results)

                # Save state
                ok = sum(1 for r in download_results.values() if r.status == "completed")
                fail = sum(1 for r in download_results.values() if r.status == "failed")
                log.info("Phase download: done (%d ok, %d failed)", ok, fail)
                state.downloads = download_results
                state.phase = "analyze"
                save_state(state, out_dir)
        else:
            download_results = state.downloads

        # ── Phase: analyze + sort ─────────────────────────────────
        if state.phase in ("analyze", "sort"):
            console.print("\n[bold]== Phase 3: Analyse + Tri ==[/bold]")
            log.info("Phase analyze+sort: start (profile=%s)", profile_name)

            dj_profile = get_profile(profile_name)
            console.print(f"Profil: [cyan]{dj_profile.name}[/cyan] - {dj_profile.description}")

            # Match tracks to files for analysis
            if not download_results:
                download_results = match_tracks_to_files(manifest.tracks, audio_dir)

            features = analyze_tracks(manifest.tracks, download_results)
            state.features = features

            if dry_run:
                console.print("[dim]--dry-run: tri simule[/dim]")
                decisions = []
            else:
                decisions = sort_tracks_ai(
                    manifest.tracks,
                    features,
                    dj_profile,
                    style_prompt=style_prompt,
                    provider_name=ai_provider,
                    no_ai=no_ai,
                )

                # Save plan
                import json as json_mod
                plan_data = [d.model_dump(mode="json") for d in decisions]
                plan_path.parent.mkdir(parents=True, exist_ok=True)
                with open(plan_path, "w", encoding="utf-8") as f:
                    json_mod.dump(plan_data, f, ensure_ascii=False, indent=2)
                console.print(f"Plan de set: [cyan]{plan_path}[/cyan]")

            log.info("Phase analyze+sort: done (%d decisions)", len(decisions))
            state.sort_decisions = decisions
            state.phase = "export"
            if not dry_run:
                save_state(state, out_dir)
        else:
            decisions = state.sort_decisions
            features = state.features

        # ── Phase: export ─────────────────────────────────────────
        if state.phase == "export" and decisions:
            console.print("\n[bold]== Phase 4: Export ==[/bold]")
            log.info("Phase export: start")

            if not download_results:
                download_results = match_tracks_to_files(manifest.tracks, audio_dir)
            if not features:
                features = analyze_tracks(manifest.tracks, download_results)

            if not dry_run:
                # CSV
                export_csv(
                    decisions, manifest.tracks, features, download_results,
                    export_dir / "set_plan.csv",
                )

                # M3U (always)
                export_m3u(
                    decisions, manifest.tracks, download_results,
                    export_dir / "set_plan.m3u8",
                )
                export_m3u_by_bucket(
                    decisions, manifest.tracks, download_results, export_dir,
                )

                # Serato (best effort)
                if serato_available():
                    export_serato_crates_by_bucket(
                        decisions, manifest.tracks, download_results, export_dir,
                    )
                else:
                    console.print(
                        "[dim]Serato non detecte, export crate ignore[/dim]"
                    )

            log.info("Phase export: done")
            state.phase = "done"
            if not dry_run:
                save_state(state, out_dir)

        log.info("Pipeline complete")
    except Exception:
        log.exception("Pipeline failed with unhandled error")
        raise

    # ── Summary ───────────────────────────────────────────────
    console.print("\n[bold green]== Pipeline termine ==[/bold green]")
    if download_results:
        ok = sum(1 for r in download_results.values() if r.status == "completed")
        fail = sum(1 for r in download_results.values() if r.status == "failed")
        console.print(
            f"  Audio: [green]{ok}[/green] OK, [red]{fail}[/red] echecs"
        )
    if decisions:
        console.print(f"  Tri: [cyan]{len(decisions)}[/cyan] decisions")
    console.print(f"  Sortie: [cyan]{out_dir}[/cyan]")
