"""CLI-focused tests for runtime config and download resume behavior."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from sptdl.cli import app
from sptdl.config import SptdlConfig, ensure_config, save_default_config, set_runtime_config_path
from sptdl.models import DownloadResult, Manifest, RunState, TrackRecord
from sptdl.state_store import save_state


def _write_manifest(path: Path, manifest_id: str = "manifest-1") -> Manifest:
    track = TrackRecord(
        track_uri="spotify:track:test",
        title="Test Song",
        artists=["Test Artist"],
    )
    manifest = Manifest(
        id=manifest_id,
        source="csv",
        tracks=[track],
    )
    path.write_text(
        json.dumps(manifest.model_dump(mode="json"), ensure_ascii=False),
        encoding="utf-8",
    )
    return manifest


def test_global_config_option_applies_runtime_path(tmp_path: Path):
    custom_config = tmp_path / "custom.toml"
    cfg = SptdlConfig()
    cfg.ai.default_provider = "openai"
    save_default_config(cfg, custom_config)

    set_runtime_config_path(None)
    runner = CliRunner()
    try:
        result = runner.invoke(app, ["--config", str(custom_config), "profile", "list"])
        assert result.exit_code == 0
        loaded = ensure_config()
        assert loaded.ai.default_provider == "openai"
    finally:
        set_runtime_config_path(None)


def test_download_resume_passes_existing_results(tmp_path: Path, monkeypatch):
    manifest_path = tmp_path / "manifest.json"
    manifest = _write_manifest(manifest_path)

    audio_dir = tmp_path / "audio"
    existing_file = tmp_path / "already.opus"
    existing_file.write_text("x", encoding="utf-8")

    state = RunState(
        manifest_id=manifest.id,
        phase="download",
        downloads={
            manifest.tracks[0].track_uri: DownloadResult(
                track=manifest.tracks[0],
                local_path=existing_file,
                status="completed",
            )
        },
    )
    save_state(state, audio_dir.parent)

    captured: dict[str, object] = {}

    def fake_download_tracks(  # noqa: ANN202
        tracks,  # noqa: ANN001
        audio_dir,  # noqa: ANN001
        concurrency=4,  # noqa: ANN001
        max_retries=3,  # noqa: ANN001
        existing_results=None,  # noqa: ANN001
    ):
        captured["existing_results"] = existing_results
        return existing_results or {}

    monkeypatch.setattr("sptdl.downloader.download_tracks", fake_download_tracks)
    monkeypatch.setattr("sptdl.matcher.match_tracks_to_files", lambda tracks, audio_dir: {})
    monkeypatch.setattr("sptdl.tagger.tag_tracks", lambda tracks, download_results: {})

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "download",
            "--manifest",
            str(manifest_path),
            "--audio-dir",
            str(audio_dir),
            "--resume",
        ],
    )

    assert result.exit_code == 0
    assert captured.get("existing_results") is not None


def test_download_without_resume_uses_fresh_results(tmp_path: Path, monkeypatch):
    manifest_path = tmp_path / "manifest.json"
    _write_manifest(manifest_path)
    audio_dir = tmp_path / "audio"

    captured: dict[str, object] = {}

    def fake_download_tracks(  # noqa: ANN202
        tracks,  # noqa: ANN001
        audio_dir,  # noqa: ANN001
        concurrency=4,  # noqa: ANN001
        max_retries=3,  # noqa: ANN001
        existing_results=None,  # noqa: ANN001
    ):
        captured["existing_results"] = existing_results
        return {}

    monkeypatch.setattr("sptdl.downloader.download_tracks", fake_download_tracks)
    monkeypatch.setattr("sptdl.matcher.match_tracks_to_files", lambda tracks, audio_dir: {})
    monkeypatch.setattr("sptdl.tagger.tag_tracks", lambda tracks, download_results: {})

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "download",
            "--manifest",
            str(manifest_path),
            "--audio-dir",
            str(audio_dir),
        ],
    )

    assert result.exit_code == 0
    assert captured.get("existing_results") is None
