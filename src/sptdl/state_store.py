"""Persistent state store for resume functionality."""

from __future__ import annotations

import json
from pathlib import Path

from rich.console import Console

from sptdl.models import RunState

console = Console()

import logging

log = logging.getLogger(__name__)


def state_path(out_dir: Path) -> Path:
    """Return the path to the state file for a given output directory."""
    return out_dir / ".sptdl_state.json"


def save_state(state: RunState, out_dir: Path) -> Path:
    """Save run state to disk. Returns the path written."""
    from datetime import datetime, timezone

    state.updated_at = datetime.now(timezone.utc).isoformat()
    p = state_path(out_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(state.model_dump(mode="json"), f, ensure_ascii=False, indent=2)
    log.debug("State saved: phase=%s, manifest=%s", state.phase, state.manifest_id)
    return p


def load_state(out_dir: Path) -> RunState | None:
    """Load run state from disk. Returns None if not found."""
    p = state_path(out_dir)
    if not p.is_file():
        return None
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        result = RunState.model_validate(data)
        log.debug("State loaded: phase=%s", result.phase)
        return result
    except Exception as e:
        log.warning("Corrupt state file, starting fresh: %s", e)
        console.print(f"[yellow]Warning: etat corrompu, redemarrage propre: {e}[/yellow]")
        return None


def clear_state(out_dir: Path) -> None:
    """Remove state file."""
    p = state_path(out_dir)
    if p.exists():
        p.unlink()
