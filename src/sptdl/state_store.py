"""Persistent state store for resume functionality."""

from __future__ import annotations

import json
from pathlib import Path

from rich.console import Console

from sptdl.models import RunState

console = Console()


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
    return p


def load_state(out_dir: Path) -> RunState | None:
    """Load run state from disk. Returns None if not found."""
    p = state_path(out_dir)
    if not p.is_file():
        return None
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        return RunState.model_validate(data)
    except Exception as e:
        console.print(f"[yellow]Warning: etat corrompu, redemarrage propre: {e}[/yellow]")
        return None


def clear_state(out_dir: Path) -> None:
    """Remove state file."""
    p = state_path(out_dir)
    if p.exists():
        p.unlink()
