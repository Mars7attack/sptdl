"""Wizard screen — source + channel + AI config + confirm, then launch pipeline."""

from __future__ import annotations

from dataclasses import dataclass

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.message import Message
from textual.screen import Screen
from textual.widgets import Button, Footer, RadioSet

from sptdl.tui.widgets.ai_panel import AiPanel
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
    no_ai: bool = True
    ai_provider: str = ""
    ai_api_key: str = ""
    save_api_key: bool = False


class WizardScreen(Screen):
    """Interactive wizard for configuring the DJ pipeline."""

    BINDINGS = [
        ("escape", "quit", "Quitter"),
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
            yield AiPanel(id="ai-panel")
            yield LaunchButton(id="launch-btn")
        yield Footer()

    def on_mount(self) -> None:
        """Place initial focus on source selector for keyboard-first navigation."""
        scroll = self.query_one(VerticalScroll)
        scroll.can_focus = False
        source_panel = self.query_one("#source-panel", SourcePanel)
        source_mode = source_panel.query_one("#source-mode", RadioSet)
        source_mode.focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle PLAY button press."""
        if event.button.id != "play-btn":
            return

        source_panel = self.query_one("#source-panel", SourcePanel)
        channel_panel = self.query_one("#channel-panel", ChannelPanel)
        ai_panel = self.query_one("#ai-panel", AiPanel)

        source_value = source_panel.value.strip()
        if not source_value:
            self.notify("Entrez une URL ou un chemin CSV", severity="error")
            return

        # Validate AI key if AI is enabled
        if ai_panel.ai_enabled and not ai_panel.api_key:
            self.notify(
                "Entrez une cle API ou desactivez le tri IA",
                severity="error",
            )
            return

        config = PipelineConfig(
            source_type=source_panel.source_type,
            source_value=source_value,
            profile_name=channel_panel.selected_profile,
            style_prompt=channel_panel.style_prompt,
            no_ai=not ai_panel.ai_enabled,
            ai_provider=ai_panel.selected_provider if ai_panel.ai_enabled else "",
            ai_api_key=ai_panel.api_key if ai_panel.ai_enabled else "",
            save_api_key=ai_panel.save_key if ai_panel.ai_enabled else False,
        )
        self.post_message(self.LaunchRequested(config))

    def action_quit(self) -> None:
        self.app.exit()
