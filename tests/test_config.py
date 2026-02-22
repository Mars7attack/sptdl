"""Tests for the config module."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from sptdl.config import (
    SptdlConfig,
    _apply_env_overrides,
    ensure_config,
    load_config,
    save_default_config,
    set_runtime_config_path,
)


def test_default_config_values():
    config = SptdlConfig()
    assert config.spotify.client_id == ""
    assert config.ai.default_provider == "gemini"
    assert config.download.concurrency == 4
    assert config.download.max_retries == 3


def test_env_override_string(monkeypatch):
    config = SptdlConfig()
    monkeypatch.setenv("SPTDL_SPOTIFY_CLIENT_ID", "test_client_id")
    _apply_env_overrides(config)
    assert config.spotify.client_id == "test_client_id"


def test_env_override_int(monkeypatch):
    config = SptdlConfig()
    monkeypatch.setenv("SPTDL_DOWNLOAD_CONCURRENCY", "8")
    _apply_env_overrides(config)
    assert config.download.concurrency == 8


def test_env_override_ai_provider(monkeypatch):
    config = SptdlConfig()
    monkeypatch.setenv("SPTDL_AI_PROVIDER", "claude")
    _apply_env_overrides(config)
    assert config.ai.default_provider == "claude"


def test_load_config_nonexistent_file():
    config = load_config(Path("/tmp/nonexistent_sptdl_config.toml"))
    assert isinstance(config, SptdlConfig)
    # Should return defaults
    assert config.spotify.redirect_uri == "http://localhost:8888/callback"


def test_runtime_config_path_is_used(tmp_path):
    custom_path = tmp_path / "custom-config.toml"
    config = SptdlConfig()
    config.ai.default_provider = "openai"
    save_default_config(config, custom_path)

    set_runtime_config_path(custom_path)
    try:
        loaded = ensure_config()
    finally:
        set_runtime_config_path(None)

    assert loaded.ai.default_provider == "openai"
