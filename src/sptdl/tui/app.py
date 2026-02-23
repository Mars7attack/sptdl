"""Main Textual application — DJ Console."""

from __future__ import annotations

from pathlib import Path

from textual.app import App

from sptdl.tui.screens.dashboard import DashboardScreen
from sptdl.tui.screens.wizard import PipelineConfig, WizardScreen
from sptdl.tui.theme import APP_CSS

import logging

log = logging.getLogger(__name__)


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

    def _ui_update_vu(
        self,
        dashboard: DashboardScreen,
        phase: str,
        current: int,
        total: int,
        status: str = "",
    ) -> None:
        """Schedule a dashboard VU update on the Textual main thread."""
        self.call_from_thread(dashboard.update_vu, phase, current, total, status)

    def _ui_add_track_entry(
        self,
        dashboard: DashboardScreen,
        title: str,
        status: str,
    ) -> None:
        """Schedule a now-playing entry update on the Textual main thread."""
        self.call_from_thread(dashboard.add_track_entry, title, status)

    def _ui_notify(self, message: str, severity: str = "information") -> None:
        """Schedule a toast notification on the Textual main thread."""
        self.call_from_thread(self.notify, message, severity=severity)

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

        from sptdl.paths import next_output_dir

        out_dir = next_output_dir(Path("output"))
        if out_dir != Path("output"):
            self._ui_notify(
                f"Dossier de sortie existant: utilisation de {out_dir}",
                severity="warning",
            )
        from sptdl.log import setup_logging
        setup_logging(out_dir)
        audio_dir = out_dir / "audio"
        export_dir = out_dir / "exports"
        manifest_path = out_dir / "manifest.json"

        # ── Phase 1: Ingest ────────────────────────────────
        self._ui_update_vu(dashboard, "ingest", 0, 1, "LIVE")
        try:
            if config.source_type == "csv":
                manifest = ingest_csv(Path(config.source_value))
            else:
                manifest = ingest_spotify_url(config.source_value)
            manifest.tracks = deduplicate_tracks(manifest.tracks)
            save_manifest(manifest, manifest_path)
        except Exception as exc:
            log.exception("TUI ingest phase failed")
            self._ui_notify(f"Erreur ingestion: {exc}", severity="error")
            return

        track_count = len(manifest.tracks)
        self._ui_update_vu(dashboard, "ingest", track_count, track_count, "DONE")

        # ── Phase 2: Download ──────────────────────────────
        self._ui_update_vu(dashboard, "download", 0, track_count, "LIVE")
        try:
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
                    self._ui_add_track_entry(dashboard, title, "ok")
                elif dr and dr.status == "failed":
                    fail_count += 1
                    title = f"{', '.join(track.artists)} - {track.title}"
                    self._ui_add_track_entry(dashboard, title, "failed")
                self._ui_update_vu(dashboard, "download", ok_count + fail_count, track_count)

            unmatched = [
                t for t in manifest.tracks
                if download_results.get(t.track_uri) is None
                or download_results[t.track_uri].status == "failed"
            ]
            if unmatched:
                matched = match_tracks_to_files(unmatched, audio_dir)
                download_results.update(matched)

            tag_tracks(manifest.tracks, download_results)
        except Exception as exc:
            log.exception("TUI download phase failed")
            self._ui_notify(f"Erreur telechargement: {exc}", severity="error")
            return
        self._ui_update_vu(dashboard, "download", track_count, track_count, "DONE")

        # ── Phase 3: Sort ──────────────────────────────────
        self._ui_update_vu(dashboard, "sort", 0, track_count, "LIVE")
        try:
            from sptdl.ai_sorter import sort_tracks_ai
            from sptdl.analyzer import analyze_tracks, get_profile

            dj_profile = get_profile(config.profile_name)
            features = analyze_tracks(manifest.tracks, download_results)
            self._ui_update_vu(dashboard, "sort", track_count // 2, track_count)

            decisions = sort_tracks_ai(
                manifest.tracks,
                features,
                dj_profile,
                style_prompt=config.style_prompt or None,
                provider_name=config.ai_provider or None,
                no_ai=config.no_ai,
            )
        except Exception as exc:
            log.exception("TUI sort phase failed")
            self._ui_notify(f"Erreur tri: {exc}", severity="error")
            return
        self._ui_update_vu(dashboard, "sort", track_count, track_count, "DONE")

        # ── Phase 4: Export ────────────────────────────────
        self._ui_update_vu(dashboard, "export", 0, 3, "LIVE")
        try:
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
            self._ui_update_vu(dashboard, "export", 1, 3)

            export_m3u(
                decisions, manifest.tracks, download_results,
                export_dir / "set_plan.m3u8",
            )
            export_m3u_by_bucket(
                decisions, manifest.tracks, download_results, export_dir,
            )
            self._ui_update_vu(dashboard, "export", 2, 3)

            if serato_available():
                export_serato_crates_by_bucket(
                    decisions, manifest.tracks, download_results, export_dir,
                )
        except Exception as exc:
            log.exception("TUI export phase failed")
            self._ui_notify(f"Erreur export: {exc}", severity="error")
            return
        self._ui_update_vu(dashboard, "export", 3, 3, "DONE")

        # ── Finished ───────────────────────────────────────
        final_ok = sum(1 for r in download_results.values() if r.status == "completed")
        final_fail = sum(1 for r in download_results.values() if r.status == "failed")
        final_skip = sum(1 for r in download_results.values() if r.status == "skipped")
        self._ui_notify(
            "Set termine! "
            f"{final_ok} OK, {final_fail} echecs, {final_skip} skip. "
            f"Sortie: {out_dir.resolve()}",
            severity="information",
        )
