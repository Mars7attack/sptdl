"""Source selection panel — rotary knobs for URL/CSV + text input."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.message import Message
from textual.reactive import reactive
from textual.widget import Widget
from textual.widgets import Input, Static

from sptdl.tui.theme import DJ_SYMBOLS


class SourcePanel(Widget):
    """DJ-style source selector with rotary knob metaphor."""

    DEFAULT_CSS = """
    SourcePanel {
        height: auto;
        padding: 1 2;
        border: solid #8B5CF6;
    }

    SourcePanel .panel-header {
        text-style: bold;
        color: #8B5CF6;
        padding-bottom: 1;
    }

    SourcePanel .knob-row {
        height: 3;
        padding: 0 1;
    }

    SourcePanel .knob-option {
        min-width: 30;
        height: 1;
        padding: 0 2;
    }

    SourcePanel .knob-active {
        color: #C084FC;
        text-style: bold;
    }

    SourcePanel .knob-inactive {
        color: #A5B4FC;
    }

    SourcePanel .source-input {
        margin-top: 1;
    }
    """

    source_type: reactive[str] = reactive("url")

    class SourceChanged(Message):
        """Emitted when source type or value changes."""
        def __init__(self, source_type: str, value: str) -> None:
            super().__init__()
            self.source_type = source_type
            self.value = value

    def compose(self) -> ComposeResult:
        yield Static(f"─ INPUT {DJ_SYMBOLS['led_strip']} ─", classes="panel-header")
        with Horizontal(classes="knob-row"):
            yield Static(
                f"{DJ_SYMBOLS['knob_on']} (( )) URL Spotify",
                id="knob-url",
                classes="knob-option knob-active",
            )
            yield Static(
                f"{DJ_SYMBOLS['knob_off']} (( )) Fichier CSV",
                id="knob-csv",
                classes="knob-option knob-inactive",
            )
        yield Input(
            placeholder="https://open.spotify.com/playlist/...",
            id="source-input",
            classes="source-input",
        )

    def on_static_click(self, event: Static.Click) -> None:
        """Toggle source type when clicking a knob label."""
        widget_id = event.static.id or ""
        if widget_id == "knob-url":
            self.source_type = "url"
        elif widget_id == "knob-csv":
            self.source_type = "csv"

    def watch_source_type(self, value: str) -> None:
        """Update knob visuals and input placeholder."""
        try:
            knob_url = self.query_one("#knob-url", Static)
            knob_csv = self.query_one("#knob-csv", Static)
            inp = self.query_one("#source-input", Input)
        except Exception:
            return

        if value == "url":
            knob_url.update(f"{DJ_SYMBOLS['knob_on']} (( )) URL Spotify")
            knob_url.set_classes("knob-option knob-active")
            knob_csv.update(f"{DJ_SYMBOLS['knob_off']} (( )) Fichier CSV")
            knob_csv.set_classes("knob-option knob-inactive")
            inp.placeholder = "https://open.spotify.com/playlist/..."
        else:
            knob_url.update(f"{DJ_SYMBOLS['knob_off']} (( )) URL Spotify")
            knob_url.set_classes("knob-option knob-inactive")
            knob_csv.update(f"{DJ_SYMBOLS['knob_on']} (( )) Fichier CSV")
            knob_csv.set_classes("knob-option knob-active")
            inp.placeholder = "/chemin/vers/fichier.csv"

    def on_input_changed(self, event: Input.Changed) -> None:
        """Forward input changes as SourceChanged messages."""
        self.post_message(self.SourceChanged(self.source_type, event.value))

    @property
    def value(self) -> str:
        """Current input value."""
        return self.query_one("#source-input", Input).value

    def action_toggle_source(self) -> None:
        """Toggle between URL and CSV."""
        self.source_type = "csv" if self.source_type == "url" else "url"
