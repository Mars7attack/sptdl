"""Main Textual application — DJ Console."""

from __future__ import annotations

from pathlib import Path

from textual.app import App

from sptdl.tui.screens.dashboard import DashboardScreen
from sptdl.tui.screens.wizard import PipelineConfig, WizardScreen
from sptdl.tui.theme import APP_CSS


class SptdlApp(App):
    """SPT-DL DJ Console — interactive terminal interface."""

    CSS = APP_CSS
    TITLE = "SPT-DL DJ Console"

    def on_mount(self) -> None:
        self.push_screen(WizardScreen())

    def on_wizard_screen_launch_requested(
        self, message: WizardScreen.LaunchRequested
    ) -> None:
        """Transition from wizard to dashboard and run pipeline."""
        config = message.config
        dashboard = DashboardScreen()
        self.switch_screen(dashboard)
        self.run_worker(
            lambda: self._run_pipeline(config, dashboard),
            name="pipeline",
            exclusive=True,
            thread=True,
        )

    def _run_pipeline(
        self, config: PipelineConfig, dashboard: DashboardScreen
    ) -> None:
        """Execute the pipeline with real-time TUI updates."""
        import os

        from sptdl.spotify_client import (
            deduplicate_tracks,
            ingest_csv,
            ingest_spotify_url,
            save_manifest,
        )

        # ── Save API key if requested ──────────────────────
        if config.ai_api_key and config.save_api_key and config.ai_provider:
            from sptdl.config import save_api_key_to_dotenv
            save_api_key_to_dotenv(config.ai_provider, config.ai_api_key)

        # ── Set API key in env for this run ────────────────
        if config.ai_api_key and config.ai_provider:
            env_map = {
                "claude": "SPTDL_ANTHROPIC_API_KEY",
                "openai": "SPTDL_OPENAI_API_KEY",
                "gemini": "SPTDL_GEMINI_API_KEY",
            }
            env_var = env_map.get(config.ai_provider)
            if env_var:
                os.environ[env_var] = config.ai_api_key

        out_dir = Path("output")
        from sptdl.log import setup_logging
        setup_logging(out_dir)
        audio_dir = out_dir / "audio"
        export_dir = out_dir / "exports"
        manifest_path = out_dir / "manifest.json"

        # ── Phase 1: Ingest ────────────────────────────────
        dashboard.update_vu("ingest", 0, 1, "LIVE")
        try:
            if config.source_type == "csv":
                manifest = ingest_csv(Path(config.source_value))
            else:
                manifest = ingest_spotify_url(config.source_value)
            manifest.tracks = deduplicate_tracks(manifest.tracks)
            save_manifest(manifest, manifest_path)
        except Exception as exc:
            self.notify(f"Erreur ingestion: {exc}", severity="error")
            return

        track_count = len(manifest.tracks)
        dashboard.update_vu("ingest", track_count, track_count, "DONE")

        # ── Phase 2: Download ──────────────────────────────
        dashboard.update_vu("download", 0, track_count, "LIVE")

        from sptdl.downloader import download_tracks
        from sptdl.matcher import match_tracks_to_files
        from sptdl.tagger import tag_tracks

        download_results = download_tracks(
            manifest.tracks,
            audio_dir,
            concurrency=4,
            max_retries=3,
        )

        ok_count = 0
        fail_count = 0
        for track in manifest.tracks:
            dr = download_results.get(track.track_uri)
            if dr and dr.status == "completed":
                ok_count += 1
                title = f"{', '.join(track.artists)} - {track.title}"
                dashboard.add_track_entry(title, "ok")
            elif dr and dr.status == "failed":
                fail_count += 1
                title = f"{', '.join(track.artists)} - {track.title}"
                dashboard.add_track_entry(title, "failed")
            dashboard.update_vu("download", ok_count + fail_count, track_count)

        unmatched = [
            t for t in manifest.tracks
            if download_results.get(t.track_uri) is None
            or download_results[t.track_uri].status == "failed"
        ]
        if unmatched:
            matched = match_tracks_to_files(unmatched, audio_dir)
            download_results.update(matched)

        tag_tracks(manifest.tracks, download_results)
        dashboard.update_vu("download", track_count, track_count, "DONE")

        # ── Phase 3: Sort ──────────────────────────────────
        dashboard.update_vu("sort", 0, track_count, "LIVE")

        from sptdl.ai_sorter import sort_tracks_ai
        from sptdl.analyzer import analyze_tracks, get_profile

        dj_profile = get_profile(config.profile_name)
        features = analyze_tracks(manifest.tracks, download_results)
        dashboard.update_vu("sort", track_count // 2, track_count)

        decisions = sort_tracks_ai(
            manifest.tracks,
            features,
            dj_profile,
            style_prompt=config.style_prompt or None,
            provider_name=config.ai_provider or None,
            no_ai=config.no_ai,
        )
        dashboard.update_vu("sort", track_count, track_count, "DONE")

        # ── Phase 4: Export ────────────────────────────────
        dashboard.update_vu("export", 0, 3, "LIVE")

        from sptdl.exporters.csv_export import export_csv
        from sptdl.exporters.m3u import export_m3u, export_m3u_by_bucket
        from sptdl.exporters.serato_crate import (
            export_serato_crates_by_bucket,
            serato_available,
        )

        export_csv(
            decisions, manifest.tracks, features, download_results,
            export_dir / "set_plan.csv",
        )
        dashboard.update_vu("export", 1, 3)

        export_m3u(
            decisions, manifest.tracks, download_results,
            export_dir / "set_plan.m3u8",
        )
        export_m3u_by_bucket(
            decisions, manifest.tracks, download_results, export_dir,
        )
        dashboard.update_vu("export", 2, 3)

        if serato_available():
            export_serato_crates_by_bucket(
                decisions, manifest.tracks, download_results, export_dir,
            )
        dashboard.update_vu("export", 3, 3, "DONE")

        # ── Finished ───────────────────────────────────────
        final_ok = sum(1 for r in download_results.values() if r.status == "completed")
        final_fail = sum(1 for r in download_results.values() if r.status == "failed")
        final_skip = sum(1 for r in download_results.values() if r.status == "skipped")
        self.notify(
            f"Set termine! {final_ok} OK, {final_fail} echecs, {final_skip} skip",
            severity="information",
        )
