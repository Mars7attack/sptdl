"""Channel select panel — fader-style profile selector + style prompt."""

from __future__ import annotations

from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.reactive import reactive
from textual.widget import Widget
from textual.widgets import Input, RadioButton, RadioSet, Static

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

    ChannelPanel RadioSet {
        width: 1fr;
        padding: 0 1;
    }

    ChannelPanel RadioButton {
        padding: 0 1;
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
            with RadioSet(id="profile-select"):
                for name in _PROFILE_ORDER:
                    is_active = name == self.selected_profile
                    label = _SHORT_LABELS.get(name, name[0].upper())
                    fader_visual = self._render_fader(name, is_active)
                    yield RadioButton(
                        f"{fader_visual}  {label}",
                        id=f"fader-{name}",
                        value=is_active,
                        classes="fader-active" if is_active else "fader-inactive",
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

    def on_radio_set_changed(self, event: RadioSet.Changed) -> None:
        """Sync selected profile from keyboard/mouse radio navigation."""
        if event.radio_set.id != "profile-select":
            return
        widget_id = event.pressed.id or ""
        if widget_id.startswith("fader-"):
            name = widget_id.removeprefix("fader-")
            if name in BUILTIN_PROFILES:
                self.selected_profile = name

    def watch_selected_profile(self, value: str) -> None:
        """Update fader visuals on profile change."""
        for name in _PROFILE_ORDER:
            is_active = name == value
            try:
                fader = self.query_one(f"#fader-{name}", RadioButton)
                label = _SHORT_LABELS.get(name, name[0].upper())
                if is_active:
                    fader.value = True
                fader.label = f"{self._render_fader(name, is_active)}  {label}"
                fader.set_classes("fader-active" if is_active else "fader-inactive")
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

    def cycle_profile(self, step: int) -> None:
        """Move profile selection forward/backward in the fixed profile order."""
        try:
            current = _PROFILE_ORDER.index(self.selected_profile)
        except ValueError:
            current = 0
        self.selected_profile = _PROFILE_ORDER[(current + step) % len(_PROFILE_ORDER)]

    def on_key(self, event: events.Key) -> None:
        """Arrow-key profile cycling when the profile selector is focused."""
        focused = self.app.focused
        if focused is None or focused.id != "profile-select":
            return

        if event.key in ("right", "down"):
            self.cycle_profile(1)
            event.stop()
            event.prevent_default()
        elif event.key in ("left", "up"):
            self.cycle_profile(-1)
            event.stop()
            event.prevent_default()

    @property
    def style_prompt(self) -> str:
        """Current style prompt value."""
        try:
            return self.query_one("#style-prompt", Input).value
        except Exception:
            return ""
