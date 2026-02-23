"""Source selection panel — rotary knobs for URL/CSV + text input."""

from __future__ import annotations

from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.message import Message
from textual.reactive import reactive
from textual.widget import Widget
from textual.widgets import Input, RadioButton, RadioSet, Static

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
        height: auto;
        padding: 0 1;
    }

    SourcePanel RadioSet {
        width: 1fr;
    }

    SourcePanel RadioButton {
        padding: 0 1;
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
            with RadioSet(id="source-mode"):
                yield RadioButton(
                    "URL Spotify",
                    id="knob-url",
                    value=True,
                    classes="knob-active",
                )
                yield RadioButton(
                    "Fichier CSV",
                    id="knob-csv",
                    classes="knob-inactive",
                )
        yield Input(
            placeholder="https://open.spotify.com/playlist/...",
            id="source-input",
            classes="source-input",
        )

    def on_radio_set_changed(self, event: RadioSet.Changed) -> None:
        """Sync source type when the radio selection changes."""
        if event.radio_set.id != "source-mode":
            return
        if event.pressed.id == "knob-csv":
            self.source_type = "csv"
        else:
            self.source_type = "url"
        self.post_message(self.SourceChanged(self.source_type, self.value))

    def watch_source_type(self, value: str) -> None:
        """Update knob visuals and input placeholder."""
        try:
            knob_url = self.query_one("#knob-url", RadioButton)
            knob_csv = self.query_one("#knob-csv", RadioButton)
            inp = self.query_one("#source-input", Input)
        except Exception:
            return

        if value == "url":
            knob_url.value = True
            knob_url.set_classes("knob-active")
            knob_csv.set_classes("knob-inactive")
            inp.placeholder = "https://open.spotify.com/playlist/..."
        else:
            knob_csv.value = True
            knob_url.set_classes("knob-inactive")
            knob_csv.set_classes("knob-active")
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

    def on_key(self, event: events.Key) -> None:
        """Arrow-key toggle when source radio set is focused."""
        focused = self.app.focused
        if focused is None or focused.id != "source-mode":
            return

        if event.key in ("right", "down"):
            self.source_type = "csv"
            event.stop()
            event.prevent_default()
        elif event.key in ("left", "up"):
            self.source_type = "url"
            event.stop()
            event.prevent_default()
