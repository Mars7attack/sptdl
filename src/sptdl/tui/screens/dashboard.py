"""Dashboard screen — live VU-metres + now-playing feed during pipeline execution."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.message import Message
from textual.screen import Screen
from textual.widgets import Footer, Static

from sptdl.tui.theme import DJ_SYMBOLS
from sptdl.tui.widgets.logo import LogoWidget
from sptdl.tui.widgets.now_playing import NowPlaying
from sptdl.tui.widgets.vu_meter import VuMeter


class DashboardScreen(Screen):
    """Live pipeline monitoring dashboard."""

    BINDINGS = [
        ("escape", "quit", "Quitter"),
    ]

    class PipelineFinished(Message):
        """Emitted when the pipeline completes."""
        def __init__(self, ok: int = 0, fail: int = 0, skip: int = 0) -> None:
            super().__init__()
            self.ok = ok
            self.fail = fail
            self.skip = skip

    def compose(self) -> ComposeResult:
        yield LogoWidget()
        yield Static(
            f"─ VU-METRE {DJ_SYMBOLS['led_strip']} ─",
            classes="panel-header",
        )
        with Vertical(classes="dj-border"):
            yield VuMeter(label="INGEST", id="vu-ingest")
            yield VuMeter(label="DOWNLOAD", id="vu-download")
            yield VuMeter(label="SORT", id="vu-sort")
            yield VuMeter(label="EXPORT", id="vu-export")
            yield Static(
                "  ├──────┼──────┼──────┼──────┼──────┤\n"
                "  0     25     50     75    100    %",
                classes="text-dim",
            )
            yield Static("")
            yield Static("  NOW", classes="panel-header")
            yield NowPlaying(id="now-playing")
        yield Footer()

    def update_vu(self, phase: str, current: int, total: int, status: str = "") -> None:
        """Update a VU-metre by phase name."""
        vu_id = f"vu-{phase}"
        try:
            vu = self.query_one(f"#{vu_id}", VuMeter)
            vu.total = total
            vu.current = current
            if status:
                vu.status = status
        except Exception:
            pass

    def add_track_entry(self, title: str, status: str) -> None:
        """Add an entry to the now-playing feed."""
        try:
            np = self.query_one("#now-playing", NowPlaying)
            np.add_entry(title, status)
        except Exception:
            pass

    def update_track_status(self, status: str) -> None:
        """Update the last track entry status."""
        try:
            np = self.query_one("#now-playing", NowPlaying)
            np.update_last(status)
        except Exception:
            pass

    def action_quit(self) -> None:
        self.app.exit()
