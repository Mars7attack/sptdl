"""Tests for the config module."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from sptdl.config import (
    SptdlConfig,
    _apply_env_overrides,
    _load_dotenv,
    ensure_config,
    get_api_key_for_provider,
    load_config,
    save_api_key_to_dotenv,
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


def test_env_override_invalid_int_keeps_default(monkeypatch):
    config = SptdlConfig()
    monkeypatch.setenv("SPTDL_DOWNLOAD_CONCURRENCY", "not-an-int")
    _apply_env_overrides(config)
    assert config.download.concurrency == 4


def test_env_override_invalid_int_range_keeps_default(monkeypatch):
    config = SptdlConfig()
    monkeypatch.setenv("SPTDL_DOWNLOAD_CONCURRENCY", "0")
    monkeypatch.setenv("SPTDL_DOWNLOAD_MAX_RETRIES", "-1")
    _apply_env_overrides(config)
    assert config.download.concurrency == 4
    assert config.download.max_retries == 3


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


# ── .env functions ───────────────────────────────────────


def test_save_api_key_to_dotenv(tmp_path, monkeypatch):
    monkeypatch.setattr("sptdl.config.Path.home", staticmethod(lambda: tmp_path))
    config_dir = tmp_path / ".config" / "sptdl"
    config_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.delenv("SPTDL_GEMINI_API_KEY", raising=False)
    result = save_api_key_to_dotenv("gemini", "test-key-123")
    assert os.environ.get("SPTDL_GEMINI_API_KEY") == "test-key-123"
    assert result == config_dir / ".env"
    assert "SPTDL_GEMINI_API_KEY=test-key-123" in result.read_text()


def test_save_api_key_unknown_provider():
    with pytest.raises(ValueError, match="Provider inconnu"):
        save_api_key_to_dotenv("unknown_provider", "key123")


def test_get_api_key_for_provider_from_config():
    config = SptdlConfig()
    config.ai.anthropic_api_key = "anthropic-test-key"
    key = get_api_key_for_provider("claude", config)
    assert key == "anthropic-test-key"


def test_get_api_key_for_provider_empty():
    config = SptdlConfig()
    key = get_api_key_for_provider("claude", config)
    assert key == ""


def test_get_api_key_for_unknown_provider():
    config = SptdlConfig()
    key = get_api_key_for_provider("unknown", config)
    assert key == ""


def test_load_dotenv_reads_file(tmp_path, monkeypatch):
    """_load_dotenv should parse KEY=value lines from .env."""
    config_dir = tmp_path / ".config" / "sptdl"
    config_dir.mkdir(parents=True)
    env_file = config_dir / ".env"
    env_file.write_text('SPTDL_TEST_VAR=hello_world\n# comment\n\nBAD LINE\nOTHER="quoted"\n')

    monkeypatch.setattr("sptdl.config.Path.home", staticmethod(lambda: tmp_path))
    monkeypatch.delenv("SPTDL_TEST_VAR", raising=False)
    monkeypatch.delenv("OTHER", raising=False)

    _load_dotenv()
    assert os.environ.get("SPTDL_TEST_VAR") == "hello_world"
    assert os.environ.get("OTHER") == "quoted"


def test_load_dotenv_does_not_overwrite(tmp_path, monkeypatch):
    """_load_dotenv should not overwrite existing env vars."""
    config_dir = tmp_path / ".config" / "sptdl"
    config_dir.mkdir(parents=True)
    env_file = config_dir / ".env"
    env_file.write_text("SPTDL_EXISTING=from_file\n")

    monkeypatch.setattr("sptdl.config.Path.home", staticmethod(lambda: tmp_path))
    monkeypatch.setenv("SPTDL_EXISTING", "from_env")

    _load_dotenv()
    assert os.environ["SPTDL_EXISTING"] == "from_env"
