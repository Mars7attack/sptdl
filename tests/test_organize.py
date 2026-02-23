"""Tests for path safety in organize.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_organize_module():
    script_path = Path(__file__).resolve().parents[1] / "organize.py"
    spec = importlib.util.spec_from_file_location("organize_script", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_resolve_playlist_dir_rejects_absolute_path(tmp_path: Path, monkeypatch):
    organize = _load_organize_module()
    playlists_root = tmp_path / "playlists"
    monkeypatch.setattr(organize, "PLAYLISTS_DIR", playlists_root)
    assert organize.resolve_playlist_dir("/tmp/escape") is None


def test_resolve_playlist_dir_rejects_traversal(tmp_path: Path, monkeypatch):
    organize = _load_organize_module()
    playlists_root = tmp_path / "playlists"
    monkeypatch.setattr(organize, "PLAYLISTS_DIR", playlists_root)
    assert organize.resolve_playlist_dir("../../outside") is None


def test_resolve_playlist_dir_accepts_normal_subpath(tmp_path: Path, monkeypatch):
    organize = _load_organize_module()
    playlists_root = tmp_path / "playlists"
    monkeypatch.setattr(organize, "PLAYLISTS_DIR", playlists_root)
    expected = (playlists_root / "Party/Night").resolve()
    assert organize.resolve_playlist_dir("Party/Night") == expected
