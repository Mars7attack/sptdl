"""Configuration management for spt-dl."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import tomli_w

import logging

log = logging.getLogger(__name__)

_RUNTIME_CONFIG_PATH: Path | None = None


def get_default_config_path() -> Path:
    """Return the default config file path."""
    return Path.home() / ".config" / "sptdl" / "config.toml"


def set_runtime_config_path(path: Path | None) -> None:
    """Set a runtime config path used when no explicit path is passed."""
    global _RUNTIME_CONFIG_PATH
    _RUNTIME_CONFIG_PATH = path


def get_effective_config_path(path: Path | None = None) -> Path:
    """Resolve the config path for this process."""
    if path is not None:
        return path
    if _RUNTIME_CONFIG_PATH is not None:
        return _RUNTIME_CONFIG_PATH
    return get_default_config_path()


@dataclass
class SpotifyConfig:
    client_id: str = ""
    client_secret: str = ""
    redirect_uri: str = "http://localhost:8888/callback"


@dataclass
class AIConfig:
    default_provider: str = "gemini"
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""


@dataclass
class DownloadConfig:
    audio_dir: str = "downloads"
    concurrency: int = 4
    max_retries: int = 3


@dataclass
class ExportConfig:
    export_dir: str = "exports"


@dataclass
class SptdlConfig:
    spotify: SpotifyConfig = field(default_factory=SpotifyConfig)
    ai: AIConfig = field(default_factory=AIConfig)
    download: DownloadConfig = field(default_factory=DownloadConfig)
    export: ExportConfig = field(default_factory=ExportConfig)


# Mapping: env var name -> (section, key)
_ENV_OVERRIDES = {
    "SPTDL_SPOTIFY_CLIENT_ID": ("spotify", "client_id"),
    "SPTDL_SPOTIFY_CLIENT_SECRET": ("spotify", "client_secret"),
    "SPTDL_SPOTIFY_REDIRECT_URI": ("spotify", "redirect_uri"),
    "SPTDL_AI_PROVIDER": ("ai", "default_provider"),
    "SPTDL_ANTHROPIC_API_KEY": ("ai", "anthropic_api_key"),
    "SPTDL_OPENAI_API_KEY": ("ai", "openai_api_key"),
    "SPTDL_GEMINI_API_KEY": ("ai", "gemini_api_key"),
    "SPTDL_DOWNLOAD_CONCURRENCY": ("download", "concurrency"),
    "SPTDL_DOWNLOAD_MAX_RETRIES": ("download", "max_retries"),
    "SPTDL_DOWNLOAD_AUDIO_DIR": ("download", "audio_dir"),
    "SPTDL_EXPORT_DIR": ("export", "export_dir"),
}


def _config_to_dict(config: SptdlConfig) -> dict:
    """Serialize config to a nested dict for TOML writing."""
    return {
        "spotify": {
            "client_id": config.spotify.client_id,
            "client_secret": config.spotify.client_secret,
            "redirect_uri": config.spotify.redirect_uri,
        },
        "ai": {
            "default_provider": config.ai.default_provider,
            "anthropic_api_key": config.ai.anthropic_api_key,
            "openai_api_key": config.ai.openai_api_key,
            "gemini_api_key": config.ai.gemini_api_key,
        },
        "download": {
            "audio_dir": config.download.audio_dir,
            "concurrency": config.download.concurrency,
            "max_retries": config.download.max_retries,
        },
        "export": {
            "export_dir": config.export.export_dir,
        },
    }


def _load_dotenv() -> None:
    """Load .env file from ~/.config/sptdl/.env if it exists."""
    dotenv_path = Path.home() / ".config" / "sptdl" / ".env"
    if not dotenv_path.is_file():
        return
    with open(dotenv_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip("\"'")
            if key and key not in os.environ:
                os.environ[key] = value


def save_api_key_to_dotenv(provider: str, api_key: str) -> Path:
    """Save an API key to ~/.config/sptdl/.env for persistence."""
    env_var_map = {
        "claude": "SPTDL_ANTHROPIC_API_KEY",
        "openai": "SPTDL_OPENAI_API_KEY",
        "gemini": "SPTDL_GEMINI_API_KEY",
    }
    env_var = env_var_map.get(provider)
    if not env_var:
        raise ValueError(f"Provider inconnu: {provider}")

    dotenv_path = Path.home() / ".config" / "sptdl" / ".env"
    dotenv_path.parent.mkdir(parents=True, exist_ok=True)

    # Read existing lines, update if key exists
    lines: list[str] = []
    found = False
    if dotenv_path.is_file():
        with open(dotenv_path, encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith(env_var + "="):
                    lines.append(f"{env_var}={api_key}\n")
                    found = True
                else:
                    lines.append(line)
    if not found:
        lines.append(f"{env_var}={api_key}\n")

    with open(dotenv_path, "w", encoding="utf-8") as f:
        f.writelines(lines)

    # Also set in current process
    os.environ[env_var] = api_key
    return dotenv_path


def get_api_key_for_provider(provider: str, config: SptdlConfig | None = None) -> str:
    """Return the API key for a provider, checking config + env."""
    if config is None:
        config = load_config()
    key_map = {
        "claude": config.ai.anthropic_api_key,
        "openai": config.ai.openai_api_key,
        "gemini": config.ai.gemini_api_key,
    }
    return key_map.get(provider, "")


def _apply_env_overrides(config: SptdlConfig) -> None:
    """Apply environment variable overrides to config in-place."""
    for env_var, (section, key) in _ENV_OVERRIDES.items():
        value = os.environ.get(env_var)
        if value is None:
            continue
        section_obj = getattr(config, section)
        current = getattr(section_obj, key)
        # Convert to the correct type
        if isinstance(current, int):
            try:
                parsed = int(value)
            except ValueError:
                log.warning(
                    "Invalid integer for %s=%r; keeping default %r",
                    env_var,
                    value,
                    current,
                )
                continue
            if key == "concurrency" and parsed < 1:
                log.warning(
                    "Invalid non-positive concurrency for %s=%r; keeping default %r",
                    env_var,
                    value,
                    current,
                )
                continue
            if key == "max_retries" and parsed < 0:
                log.warning(
                    "Invalid negative retry count for %s=%r; keeping default %r",
                    env_var,
                    value,
                    current,
                )
                continue
            value = parsed
        setattr(section_obj, key, value)


def load_config(path: Path | None = None) -> SptdlConfig:
    """Load config from TOML file, applying .env and env var overrides."""
    _load_dotenv()
    config_path = get_effective_config_path(path)
    config = SptdlConfig()

    if config_path.is_file():
        with open(config_path, "rb") as f:
            data = tomllib.load(f)

        for section_name in ("spotify", "ai", "download", "export"):
            if section_name in data:
                section_obj = getattr(config, section_name)
                for key, value in data[section_name].items():
                    if hasattr(section_obj, key):
                        setattr(section_obj, key, value)

    _apply_env_overrides(config)
    return config


def save_default_config(config: SptdlConfig, path: Path | None = None) -> Path:
    """Write config to disk. Defaults to the effective config path."""
    config_path = get_effective_config_path(path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    with open(config_path, "wb") as f:
        tomli_w.dump(_config_to_dict(config), f)
    return config_path


def ensure_config(path: Path | None = None) -> SptdlConfig:
    """Load config, creating a default file if it doesn't exist."""
    config_path = get_effective_config_path(path)
    if not config_path.is_file():
        config = SptdlConfig()
        save_default_config(config, config_path)
    return load_config(config_path)
