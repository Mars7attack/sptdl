"""PLAY button widget — launches the pipeline."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Center
from textual.widget import Widget
from textual.widgets import Button

from sptdl.tui.theme import DJ_SYMBOLS


class LaunchButton(Widget):
    """DJ PLAY button with double-arrow icon."""

    DEFAULT_CSS = """
    LaunchButton {
        height: auto;
        padding: 1 0;
        align: center middle;
    }
    """

    label_text: str = f"{DJ_SYMBOLS['play']}  LANCER LE SET  {DJ_SYMBOLS['play']}"

    def compose(self) -> ComposeResult:
        with Center():
            yield Button(self.label_text, id="play-btn", classes="play-button")
