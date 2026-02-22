"""Channel select panel — fader-style profile selector + style prompt."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.reactive import reactive
from textual.widget import Widget
from textual.widgets import Input, Static

from sptdl.analyzer import BUILTIN_PROFILES
from sptdl.tui.theme import DJ_SYMBOLS


_PROFILE_ORDER = ["warmup", "prime_time", "closing", "open_format"]

_ENERGY_BARS: dict[str, str] = {
    "warmup":      "░▒▓█",
    "prime_time":  "████",
    "closing":     "█▓▒░",
    "open_format": "█▒█▒",
}

_SHORT_LABELS: dict[str, str] = {
    "warmup": "W",
    "prime_time": "P",
    "closing": "C",
    "open_format": "O",
}


class ChannelPanel(Widget):
    """DJ mixer channel selector — profiles as vertical faders."""

    DEFAULT_CSS = """
    ChannelPanel {
        height: auto;
        padding: 1 2;
        border: solid #8B5CF6;
    }

    ChannelPanel .panel-header {
        text-style: bold;
        color: #8B5CF6;
        padding-bottom: 1;
    }

    ChannelPanel .faders-row {
        height: auto;
        padding: 0 1;
    }

    ChannelPanel .fader-col {
        width: 1fr;
        height: auto;
        padding: 0 1;
        content-align: center middle;
    }

    ChannelPanel .fader-active {
        color: #C084FC;
        text-style: bold;
    }

    ChannelPanel .fader-inactive {
        color: #A5B4FC;
    }

    ChannelPanel .desc-area {
        height: auto;
        padding: 1 1 0 1;
    }

    ChannelPanel .style-row {
        height: auto;
        padding: 1 1 0 1;
    }
    """

    selected_profile: reactive[str] = reactive("open_format")

    class ProfileChanged(Message):
        """Emitted when profile selection changes."""
        def __init__(self, profile_name: str) -> None:
            super().__init__()
            self.profile_name = profile_name

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.profiles = {k: v for k, v in BUILTIN_PROFILES.items() if k in _PROFILE_ORDER}

    def compose(self) -> ComposeResult:
        yield Static(
            f"─ CHANNEL SELECT {DJ_SYMBOLS['led_strip']} ─",
            classes="panel-header",
        )
        with Horizontal(classes="faders-row"):
            for name in _PROFILE_ORDER:
                is_active = name == self.selected_profile
                label = _SHORT_LABELS.get(name, name[0].upper())
                cls = "fader-col fader-active" if is_active else "fader-col fader-inactive"
                fader_visual = self._render_fader(name, is_active)
                yield Static(
                    f"{fader_visual}\n{label}",
                    id=f"fader-{name}",
                    classes=cls,
                )
            with Vertical(classes="desc-area"):
                for name in _PROFILE_ORDER:
                    energy = _ENERGY_BARS.get(name, "████")
                    marker = " ◀" if name == self.selected_profile else "  "
                    yield Static(
                        f"{energy}  {name}{marker}",
                        id=f"desc-{name}",
                        classes="fader-active" if name == self.selected_profile else "fader-inactive",
                    )

        yield Static("STYLE", classes="panel-header style-row")
        yield Input(
            placeholder="optionnel: que du disco, transitions douces...",
            id="style-prompt",
        )

    def _render_fader(self, name: str, active: bool) -> str:
        """Render a single vertical fader as text."""
        sym = DJ_SYMBOLS
        if active:
            return f"{sym['fader_track']}\n{sym['fader_fill']}\n{sym['fader_fill']}\n{sym['fader_knob']}"
        return f"{sym['fader_track']}\n{sym['fader_track']}\n{sym['fader_track']}\n{sym['fader_track']}"

    def on_static_click(self, event: Static.Click) -> None:
        """Select profile when clicking a fader or description."""
        widget_id = event.static.id or ""
        if widget_id.startswith("fader-"):
            name = widget_id.removeprefix("fader-")
            if name in BUILTIN_PROFILES:
                self.selected_profile = name
        elif widget_id.startswith("desc-"):
            name = widget_id.removeprefix("desc-")
            if name in BUILTIN_PROFILES:
                self.selected_profile = name

    def watch_selected_profile(self, value: str) -> None:
        """Update fader visuals on profile change."""
        for name in _PROFILE_ORDER:
            is_active = name == value
            try:
                fader = self.query_one(f"#fader-{name}", Static)
                label = _SHORT_LABELS.get(name, name[0].upper())
                fader.update(f"{self._render_fader(name, is_active)}\n{label}")
                fader.set_classes(
                    "fader-col fader-active" if is_active else "fader-col fader-inactive"
                )
            except Exception:
                pass
            try:
                desc = self.query_one(f"#desc-{name}", Static)
                energy = _ENERGY_BARS.get(name, "████")
                marker = " ◀" if is_active else "  "
                desc.update(f"{energy}  {name}{marker}")
                desc.set_classes("fader-active" if is_active else "fader-inactive")
            except Exception:
                pass

        self.post_message(self.ProfileChanged(value))

    @property
    def style_prompt(self) -> str:
        """Current style prompt value."""
        try:
            return self.query_one("#style-prompt", Input).value
        except Exception:
            return ""
