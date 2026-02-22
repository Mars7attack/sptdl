"""Wizard screen — source + channel + confirm, then launch pipeline."""

from __future__ import annotations

from dataclasses import dataclass

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.message import Message
from textual.screen import Screen
from textual.widgets import Button, Footer

from sptdl.tui.widgets.channel_panel import ChannelPanel
from sptdl.tui.widgets.launch_button import LaunchButton
from sptdl.tui.widgets.logo import LogoWidget
from sptdl.tui.widgets.source_panel import SourcePanel


@dataclass
class PipelineConfig:
    """Configuration collected from wizard."""
    source_type: str   # "url" or "csv"
    source_value: str  # URL or file path
    profile_name: str
    style_prompt: str


class WizardScreen(Screen):
    """Interactive wizard for configuring the DJ pipeline."""

    BINDINGS = [
        ("escape", "quit", "Quitter"),
        ("tab", "focus_next", "Suivant"),
        ("shift+tab", "focus_previous", "Precedent"),
    ]

    class LaunchRequested(Message):
        """Emitted when user clicks PLAY with valid config."""
        def __init__(self, config: PipelineConfig) -> None:
            super().__init__()
            self.config = config

    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield LogoWidget()
            yield SourcePanel(id="source-panel")
            yield ChannelPanel(id="channel-panel")
            yield LaunchButton(id="launch-btn")
        yield Footer()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle PLAY button press."""
        if event.button.id != "play-btn":
            return

        source_panel = self.query_one("#source-panel", SourcePanel)
        channel_panel = self.query_one("#channel-panel", ChannelPanel)

        source_value = source_panel.value.strip()
        if not source_value:
            self.notify("Entrez une URL ou un chemin CSV", severity="error")
            return

        config = PipelineConfig(
            source_type=source_panel.source_type,
            source_value=source_value,
            profile_name=channel_panel.selected_profile,
            style_prompt=channel_panel.style_prompt,
        )
        self.post_message(self.LaunchRequested(config))

    def action_quit(self) -> None:
        self.app.exit()
