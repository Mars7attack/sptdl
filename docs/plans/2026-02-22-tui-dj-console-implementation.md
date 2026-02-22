# TUI DJ Console Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build an interactive Textual TUI that launches on `sptdl` (no arguments), guiding the user through a DJ-themed wizard (source, channel, confirm) then a live dashboard during pipeline execution.

**Architecture:** Textual app with two screens: WizardScreen (3 panels: source, channel, confirm) and DashboardScreen (4 VU-metres + now-playing feed). Widgets use ASCII skeuomorphism with DJ visual vocabulary (faders, rotary knobs, VU-metres, LED strips). The TUI calls the same backend functions as the CLI (`ingest_csv`, `ingest_spotify_url`, `run_pipeline`, etc.).

**Tech Stack:** Textual >= 0.50, Rich (already installed), Python 3.11+

**Design doc:** `docs/plans/2026-02-22-tui-dj-console-design.md`

---

### Task 1: Add Textual dependency

**Files:**
- Modify: `pyproject.toml:10-19`

**Step 1: Add textual to dependencies**

In `pyproject.toml`, add `"textual>=0.50"` to the `dependencies` list:

```toml
dependencies = [
    "typer[all]",
    "rich",
    "pydantic >= 2.0",
    "httpx",
    "mutagen",
    "tomli",
    "tomli-w",
    "spotipy",
    "textual>=0.50",
]
```

**Step 2: Install updated dependencies**

Run: `pip install -e ".[dev]"`
Expected: textual installs successfully

**Step 3: Verify import works**

Run: `python3 -c "import textual; print(textual.__version__)"`
Expected: prints version >= 0.50

**Step 4: Commit**

```bash
git add pyproject.toml
git commit -m "deps: add textual>=0.50 for TUI"
```

---

### Task 2: Create TUI package skeleton + theme

**Files:**
- Create: `src/sptdl/tui/__init__.py`
- Create: `src/sptdl/tui/widgets/__init__.py`
- Create: `src/sptdl/tui/screens/__init__.py`
- Create: `src/sptdl/tui/theme.py`
- Test: `tests/test_tui_theme.py`

**Step 1: Create directory structure**

```bash
mkdir -p src/sptdl/tui/widgets src/sptdl/tui/screens
```

**Step 2: Write the failing test for theme**

```python
# tests/test_tui_theme.py
"""Tests for TUI theme constants."""

from sptdl.tui.theme import DJ_COLORS, DJ_SYMBOLS


def test_colors_has_required_keys():
    required = ["border", "title", "selection", "progress", "text", "text_dim", "success", "error"]
    for key in required:
        assert key in DJ_COLORS, f"Missing color: {key}"


def test_colors_are_hex():
    for name, color in DJ_COLORS.items():
        assert color.startswith("#"), f"{name} should be hex: {color}"


def test_symbols_has_visual_vocabulary():
    required = ["led_strip", "fader_track", "fader_knob", "knob_on", "knob_off",
                 "vu_filled", "vu_empty", "play", "check", "downloading", "waiting"]
    for key in required:
        assert key in DJ_SYMBOLS, f"Missing symbol: {key}"
```

**Step 3: Run test to verify it fails**

Run: `python3 -m pytest tests/test_tui_theme.py -v`
Expected: FAIL — ModuleNotFoundError

**Step 4: Create package init files**

```python
# src/sptdl/tui/__init__.py
"""TUI DJ Console — interactive terminal interface."""
```

```python
# src/sptdl/tui/widgets/__init__.py
"""TUI widgets — DJ-themed UI components."""
```

```python
# src/sptdl/tui/screens/__init__.py
"""TUI screens — wizard and dashboard."""
```

**Step 5: Write theme module**

```python
# src/sptdl/tui/theme.py
"""DJ Console color palette and visual symbols."""

from __future__ import annotations

# Soft Gradient palette — bleu → violet → rose
DJ_COLORS: dict[str, str] = {
    "border": "#8B5CF6",       # Violet — cadres/bordures
    "title": "#60A5FA",        # Bleu royal — titres (start of gradient)
    "title_mid": "#8B5CF6",    # Violet — titres milieu
    "title_end": "#F9A8D4",    # Rose — titres fin
    "selection": "#C084FC",    # Violet clair — selection active
    "progress": "#A78BFA",     # Violet moyen — barres progression
    "text": "#FFFFFF",         # Blanc — texte principal
    "text_dim": "#A5B4FC",     # Lavande — texte secondaire
    "success": "#34D399",      # Vert emeraude
    "error": "#FB7185",        # Rose-rouge
}

# ASCII visual vocabulary — DJ skeuomorphism
DJ_SYMBOLS: dict[str, str] = {
    "led_strip": "▐░▓█▓░▌",
    "fader_track": "┊",
    "fader_knob": "●",
    "fader_fill": "█",
    "fader_top": "╽",
    "knob_on": "◉",
    "knob_off": "○",
    "vu_filled": "█",
    "vu_empty": "░",
    "vu_hot": "▓",
    "play": "▶▶",
    "check": "✓",
    "downloading": "●",
    "waiting": "···",
    "track_arrow": "↳",
    "panel_tl": "╔",
    "panel_tr": "╗",
    "panel_bl": "╚",
    "panel_br": "╝",
    "panel_h": "══",
    "panel_v": "║",
    "grad_low": "░▒",
    "grad_mid": "▒▓",
    "grad_high": "▓█",
    "grad_full": "░▒▓█",
}

# Textual CSS theme snippet to be used by the App
APP_CSS = """
Screen {
    background: #1a1025;
}

#logo {
    text-style: bold;
    color: #60A5FA;
    text-align: center;
    padding: 1 0;
}

.panel-title {
    color: #8B5CF6;
    text-style: bold;
}

.dj-border {
    border: solid #8B5CF6;
}

.led-strip {
    color: #A78BFA;
}

.vu-bar {
    color: #A78BFA;
}

.vu-done {
    color: #34D399;
}

.vu-live {
    color: #C084FC;
}

.now-playing {
    color: #A5B4FC;
}

.now-playing-ok {
    color: #34D399;
}

.now-playing-dl {
    color: #C084FC;
}

.now-playing-fail {
    color: #FB7185;
}

.knob-active {
    color: #C084FC;
}

.knob-inactive {
    color: #A5B4FC;
}

Button.play-button {
    background: #8B5CF6;
    color: #FFFFFF;
    text-style: bold;
    border: solid #C084FC;
    min-width: 30;
}

Button.play-button:hover {
    background: #C084FC;
}

Input {
    border: solid #8B5CF6;
    background: #2a1f3d;
    color: #FFFFFF;
}

Input:focus {
    border: solid #C084FC;
}

.error-text {
    color: #FB7185;
}

.success-text {
    color: #34D399;
}

.text-dim {
    color: #A5B4FC;
}
"""
```

**Step 6: Run tests**

Run: `python3 -m pytest tests/test_tui_theme.py -v`
Expected: 3 PASSED

**Step 7: Commit**

```bash
git add src/sptdl/tui/ tests/test_tui_theme.py
git commit -m "feat(tui): add package skeleton and DJ theme constants"
```

---

### Task 3: Logo widget

**Files:**
- Create: `src/sptdl/tui/widgets/logo.py`
- Test: `tests/test_tui_widgets.py`

**Step 1: Write the failing test**

```python
# tests/test_tui_widgets.py
"""Tests for TUI widgets."""

from __future__ import annotations

from sptdl.tui.widgets.logo import LOGO_ART


def test_logo_art_is_multiline():
    assert "\n" in LOGO_ART


def test_logo_art_contains_spt_dl():
    # The ASCII art should spell out SPT-DL somewhere
    flat = LOGO_ART.replace("\n", " ")
    # Check for key fragments in the block letter art
    assert "██" in flat
```

**Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_tui_widgets.py::test_logo_art_is_multiline -v`
Expected: FAIL — ModuleNotFoundError

**Step 3: Write logo widget**

```python
# src/sptdl/tui/widgets/logo.py
"""ASCII art logo header widget."""

from __future__ import annotations

from textual.widget import Widget
from textual.reactive import reactive
from rich.text import Text

LOGO_ART = """\
███████╗██████╗ ████████╗     ██████╗ ██╗
██╔════╝██╔══██╗╚══██╔══╝     ██╔══██╗██║
███████╗██████╔╝   ██║  █████╗██║  ██║██║
╚════██║██╔═══╝    ██║  ╚════╝██║  ██║██║
███████║██║        ██║        ██████╔╝███████╗
╚══════╝╚═╝        ╚═╝        ╚═════╝ ╚══════╝"""

SUBTITLE = "DJ Intelligent"


class LogoWidget(Widget):
    """Displays the SPT-DL ASCII art logo with gradient coloring."""

    DEFAULT_CSS = """
    LogoWidget {
        height: auto;
        padding: 1 2;
        text-align: center;
    }
    """

    def render(self) -> Text:
        text = Text(justify="center")
        for line in LOGO_ART.splitlines():
            text.append(line + "\n", style="bold #60A5FA")
        text.append(SUBTITLE, style="bold #C084FC")
        return text
```

**Step 4: Run tests**

Run: `python3 -m pytest tests/test_tui_widgets.py -v`
Expected: 2 PASSED

**Step 5: Commit**

```bash
git add src/sptdl/tui/widgets/logo.py tests/test_tui_widgets.py
git commit -m "feat(tui): add logo ASCII art widget"
```

---

### Task 4: Source panel widget (rotary knobs + input)

**Files:**
- Create: `src/sptdl/tui/widgets/source_panel.py`
- Modify: `tests/test_tui_widgets.py`

**Step 1: Write the failing test**

Append to `tests/test_tui_widgets.py`:

```python
from sptdl.tui.widgets.source_panel import SourcePanel


def test_source_panel_instantiates():
    panel = SourcePanel()
    assert panel is not None


def test_source_panel_has_source_type():
    panel = SourcePanel()
    assert panel.source_type in ("url", "csv")
```

**Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_tui_widgets.py::test_source_panel_instantiates -v`
Expected: FAIL — ImportError

**Step 3: Write source panel widget**

The source panel has two "rotary knobs" (radio buttons styled as `◉ (( )) URL Spotify` / `○ (( )) Fichier CSV`) and an input field that changes placeholder based on selection.

```python
# src/sptdl/tui/widgets/source_panel.py
"""Source selection panel — rotary knobs for URL/CSV + text input."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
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

    def on_click(self, event: object) -> None:
        """Handle clicks on knob labels to toggle source type."""
        # Handled via key bindings or specific widget clicks below

    def on_static_click(self, event: Static.Click) -> None:
        """Toggle source type when clicking a knob label."""
        widget_id = event.static.id or ""
        if widget_id == "knob-url":
            self.source_type = "url"
        elif widget_id == "knob-csv":
            self.source_type = "csv"

    def watch_source_type(self, value: str) -> None:
        """Update knob visuals and input placeholder."""
        knob_url = self.query_one("#knob-url", Static)
        knob_csv = self.query_one("#knob-csv", Static)
        inp = self.query_one("#source-input", Input)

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
```

**Step 4: Run tests**

Run: `python3 -m pytest tests/test_tui_widgets.py -v`
Expected: 4 PASSED

**Step 5: Commit**

```bash
git add src/sptdl/tui/widgets/source_panel.py tests/test_tui_widgets.py
git commit -m "feat(tui): add source panel with rotary knob selector"
```

---

### Task 5: Channel panel widget (faders + style prompt)

**Files:**
- Create: `src/sptdl/tui/widgets/channel_panel.py`
- Modify: `tests/test_tui_widgets.py`

**Step 1: Write the failing test**

Append to `tests/test_tui_widgets.py`:

```python
from sptdl.tui.widgets.channel_panel import ChannelPanel


def test_channel_panel_instantiates():
    panel = ChannelPanel()
    assert panel is not None


def test_channel_panel_profiles_loaded():
    panel = ChannelPanel()
    assert len(panel.profiles) == 4


def test_channel_panel_default_profile():
    panel = ChannelPanel()
    assert panel.selected_profile in ("warmup", "prime_time", "closing", "open_format")
```

**Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_tui_widgets.py::test_channel_panel_instantiates -v`
Expected: FAIL — ImportError

**Step 3: Write channel panel widget**

The channel panel shows 4 vertical faders (one per DJ profile) with visual energy indicators, plus an optional style prompt input.

```python
# src/sptdl/tui/widgets/channel_panel.py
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
                profile = BUILTIN_PROFILES[name]
                energy = _ENERGY_BARS.get(name, "████")
                label = _SHORT_LABELS.get(name, name[0].upper())
                is_active = name == self.selected_profile
                cls = "fader-col fader-active" if is_active else "fader-col fader-inactive"
                fader_visual = self._render_fader(name, is_active)
                yield Static(
                    f"{fader_visual}\n{label}",
                    id=f"fader-{name}",
                    classes=cls,
                )
            # Description column
            with Vertical(classes="desc-area"):
                for name in _PROFILE_ORDER:
                    profile = BUILTIN_PROFILES[name]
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
        """Select profile when clicking a fader."""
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
                fader.update(f"{self._render_fader(name, is_active)}\n{_SHORT_LABELS.get(name, name[0].upper())}")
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
```

**Step 4: Run tests**

Run: `python3 -m pytest tests/test_tui_widgets.py -v`
Expected: 7 PASSED

**Step 5: Commit**

```bash
git add src/sptdl/tui/widgets/channel_panel.py tests/test_tui_widgets.py
git commit -m "feat(tui): add channel panel with fader profile selector"
```

---

### Task 6: Launch button widget

**Files:**
- Create: `src/sptdl/tui/widgets/launch_button.py`
- Modify: `tests/test_tui_widgets.py`

**Step 1: Write the failing test**

```python
from sptdl.tui.widgets.launch_button import LaunchButton


def test_launch_button_instantiates():
    btn = LaunchButton()
    assert btn is not None


def test_launch_button_label_has_play_symbol():
    btn = LaunchButton()
    assert "▶▶" in btn.label_text
```

**Step 2: Run test, verify fail**

Run: `python3 -m pytest tests/test_tui_widgets.py::test_launch_button_instantiates -v`
Expected: FAIL

**Step 3: Write launch button widget**

```python
# src/sptdl/tui/widgets/launch_button.py
"""PLAY button widget — launches the pipeline."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Center
from textual.widget import Widget
from textual.widgets import Button, Static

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
```

**Step 4: Run tests**

Run: `python3 -m pytest tests/test_tui_widgets.py -v`
Expected: 9 PASSED

**Step 5: Commit**

```bash
git add src/sptdl/tui/widgets/launch_button.py tests/test_tui_widgets.py
git commit -m "feat(tui): add PLAY launch button widget"
```

---

### Task 7: VU-metre widget

**Files:**
- Create: `src/sptdl/tui/widgets/vu_meter.py`
- Modify: `tests/test_tui_widgets.py`

**Step 1: Write the failing test**

```python
from sptdl.tui.widgets.vu_meter import VuMeter


def test_vu_meter_instantiates():
    vu = VuMeter(label="INGEST", total=100)
    assert vu.label == "INGEST"
    assert vu.total == 100


def test_vu_meter_progress_renders():
    vu = VuMeter(label="DOWNLOAD", total=50)
    vu.current = 25
    bar_text = vu.render_bar(width=40)
    assert "█" in bar_text
    assert "░" in bar_text


def test_vu_meter_done_state():
    vu = VuMeter(label="EXPORT", total=10)
    vu.current = 10
    assert vu.is_done
```

**Step 2: Run test, verify fail**

Run: `python3 -m pytest tests/test_tui_widgets.py::test_vu_meter_instantiates -v`
Expected: FAIL

**Step 3: Write VU-metre widget**

```python
# src/sptdl/tui/widgets/vu_meter.py
"""VU-metre progress bar widget — LED-style DJ progress display."""

from __future__ import annotations

from textual.reactive import reactive
from textual.widget import Widget
from rich.text import Text

from sptdl.tui.theme import DJ_SYMBOLS


class VuMeter(Widget):
    """Horizontal VU-metre styled as DJ LED bar."""

    DEFAULT_CSS = """
    VuMeter {
        height: 1;
        padding: 0 1;
    }
    """

    current: reactive[int] = reactive(0)
    total: reactive[int] = reactive(0)
    status: reactive[str] = reactive("")  # "", "LIVE", "DONE", "FAIL"

    def __init__(
        self,
        label: str = "",
        total: int = 0,
        **kwargs: object,
    ) -> None:
        super().__init__(**kwargs)
        self.label = label
        self.total = total
        self.current = 0

    @property
    def pct(self) -> float:
        if self.total <= 0:
            return 0.0
        return min(1.0, self.current / self.total)

    @property
    def is_done(self) -> bool:
        return self.total > 0 and self.current >= self.total

    def render_bar(self, width: int = 40) -> str:
        """Render bar as a string of filled/empty blocks."""
        filled = int(self.pct * width)
        empty = width - filled
        return DJ_SYMBOLS["vu_filled"] * filled + DJ_SYMBOLS["vu_empty"] * empty

    def render(self) -> Text:
        text = Text()
        # Label (padded to 10 chars)
        text.append(f"  {self.label:<10}", style="bold #A5B4FC")

        # Bar
        bar_width = 40
        filled = int(self.pct * bar_width)
        empty = bar_width - filled

        bar_style = "#34D399" if self.is_done else "#A78BFA"
        text.append(DJ_SYMBOLS["vu_filled"] * filled, style=bar_style)
        text.append(DJ_SYMBOLS["vu_empty"] * empty, style="#3d3456")

        # Count / percentage
        if self.total > 0:
            if self.is_done:
                text.append(f"  {self.current:>4}", style="#34D399")
            else:
                text.append(f"  {int(self.pct * 100):>3}%", style="#C084FC")
        else:
            text.append("    ·", style="#A5B4FC")

        # Status tag
        status = self.status or ("DONE" if self.is_done else "LIVE" if self.current > 0 else DJ_SYMBOLS["waiting"])
        status_style = "#34D399" if status == "DONE" else "#C084FC" if status == "LIVE" else "#A5B4FC"
        text.append(f"  {status}", style=status_style)

        return text
```

**Step 4: Run tests**

Run: `python3 -m pytest tests/test_tui_widgets.py -v`
Expected: 12 PASSED

**Step 5: Commit**

```bash
git add src/sptdl/tui/widgets/vu_meter.py tests/test_tui_widgets.py
git commit -m "feat(tui): add VU-metre LED-style progress widget"
```

---

### Task 8: Now-playing feed widget

**Files:**
- Create: `src/sptdl/tui/widgets/now_playing.py`
- Modify: `tests/test_tui_widgets.py`

**Step 1: Write the failing test**

```python
from sptdl.tui.widgets.now_playing import NowPlaying


def test_now_playing_instantiates():
    np = NowPlaying()
    assert np is not None


def test_now_playing_add_track():
    np = NowPlaying()
    np.add_entry("Donna Summer - Hot Stuff", "downloading")
    assert len(np.entries) == 1
    assert np.entries[0][1] == "downloading"


def test_now_playing_max_visible():
    np = NowPlaying(max_visible=3)
    for i in range(10):
        np.add_entry(f"Track {i}", "ok")
    assert len(np.entries) == 3
```

**Step 2: Run test, verify fail**

**Step 3: Write now-playing widget**

```python
# src/sptdl/tui/widgets/now_playing.py
"""Now Playing feed — real-time CDJ-style track status display."""

from __future__ import annotations

from textual.reactive import reactive
from textual.widget import Widget
from rich.text import Text

from sptdl.tui.theme import DJ_SYMBOLS


class NowPlaying(Widget):
    """Scrolling feed of tracks being processed, styled like a CDJ display."""

    DEFAULT_CSS = """
    NowPlaying {
        height: auto;
        min-height: 5;
        padding: 0 1;
    }
    """

    entries: reactive[list] = reactive(list, always_update=True)

    def __init__(self, max_visible: int = 8, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.max_visible = max_visible
        self.entries: list[tuple[str, str]] = []

    def add_entry(self, title: str, status: str) -> None:
        """Add a track entry. status: 'downloading', 'ok', 'failed', 'skipped'."""
        self.entries.append((title, status))
        # Keep only last N
        if len(self.entries) > self.max_visible:
            self.entries = self.entries[-self.max_visible:]
        self.refresh()

    def update_last(self, status: str) -> None:
        """Update the status of the most recent entry."""
        if self.entries:
            title, _ = self.entries[-1]
            self.entries[-1] = (title, status)
            self.refresh()

    def _status_display(self, status: str) -> tuple[str, str]:
        """Return (display text, style) for a status."""
        if status == "ok":
            return f"{DJ_SYMBOLS['check']} OK", "#34D399"
        if status == "downloading":
            return f"{DJ_SYMBOLS['downloading']} downloading", "#C084FC"
        if status == "failed":
            return "✗ FAIL", "#FB7185"
        if status == "skipped":
            return "– skip", "#A5B4FC"
        return status, "#A5B4FC"

    def render(self) -> Text:
        text = Text()
        if not self.entries:
            text.append("  (en attente...)", style="#A5B4FC")
            return text

        for title, status in self.entries:
            arrow = DJ_SYMBOLS["track_arrow"]
            status_text, style = self._status_display(status)

            # Pad title with dots to align status
            max_title = 45
            if len(title) > max_title:
                title = title[:max_title - 2] + ".."
            dots = "." * max(2, max_title - len(title) + 2)

            text.append(f"  {arrow} ", style="#A5B4FC")
            text.append(title, style="#FFFFFF")
            text.append(f" {dots} ", style="#3d3456")
            text.append(status_text, style=style)
            text.append("\n")

        return text
```

**Step 4: Run tests**

Run: `python3 -m pytest tests/test_tui_widgets.py -v`
Expected: 15 PASSED

**Step 5: Commit**

```bash
git add src/sptdl/tui/widgets/now_playing.py tests/test_tui_widgets.py
git commit -m "feat(tui): add now-playing CDJ-style feed widget"
```

---

### Task 9: Wizard screen

**Files:**
- Create: `src/sptdl/tui/screens/wizard.py`
- Test: `tests/test_tui_screens.py`

**Step 1: Write the failing test**

```python
# tests/test_tui_screens.py
"""Tests for TUI screens."""

from sptdl.tui.screens.wizard import WizardScreen


def test_wizard_screen_instantiates():
    screen = WizardScreen()
    assert screen is not None
```

**Step 2: Run test, verify fail**

**Step 3: Write wizard screen**

The wizard screen composes the source panel, channel panel, and launch button vertically. Pressing the PLAY button emits a message with the collected configuration.

```python
# src/sptdl/tui/screens/wizard.py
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
    source_type: str  # "url" or "csv"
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
```

**Step 4: Run tests**

Run: `python3 -m pytest tests/test_tui_screens.py -v`
Expected: 1 PASSED

**Step 5: Commit**

```bash
git add src/sptdl/tui/screens/wizard.py tests/test_tui_screens.py
git commit -m "feat(tui): add wizard screen composing source+channel+launch"
```

---

### Task 10: Dashboard screen

**Files:**
- Create: `src/sptdl/tui/screens/dashboard.py`
- Modify: `tests/test_tui_screens.py`

**Step 1: Write the failing test**

```python
from sptdl.tui.screens.dashboard import DashboardScreen


def test_dashboard_screen_instantiates():
    screen = DashboardScreen()
    assert screen is not None
```

**Step 2: Run test, verify fail**

**Step 3: Write dashboard screen**

The dashboard shows 4 VU-metres (ingest, download, sort, export) plus a graduation scale plus the now-playing feed, all inside a DJ-styled frame.

```python
# src/sptdl/tui/screens/dashboard.py
"""Dashboard screen — live VU-metres + now-playing feed during pipeline execution."""

from __future__ import annotations

from pathlib import Path

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.message import Message
from textual.screen import Screen
from textual.widgets import Footer, Static
from textual.worker import Worker, get_current_worker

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
            yield Static("")  # spacer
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
```

**Step 4: Run tests**

Run: `python3 -m pytest tests/test_tui_screens.py -v`
Expected: 2 PASSED

**Step 5: Commit**

```bash
git add src/sptdl/tui/screens/dashboard.py tests/test_tui_screens.py
git commit -m "feat(tui): add dashboard screen with VU-metres and now-playing"
```

---

### Task 11: Main Textual App

**Files:**
- Create: `src/sptdl/tui/app.py`
- Modify: `tests/test_tui_screens.py`

**Step 1: Write the failing test**

```python
from sptdl.tui.app import SptdlApp


def test_app_instantiates():
    app = SptdlApp()
    assert app is not None
```

**Step 2: Run test, verify fail**

**Step 3: Write main app**

The app starts on the WizardScreen. When the user presses PLAY, it transitions to the DashboardScreen and runs the pipeline in a background worker, updating VU-metres and now-playing feed in real-time.

```python
# src/sptdl/tui/app.py
"""Main Textual application — DJ Console."""

from __future__ import annotations

from pathlib import Path

from textual.app import App

from sptdl.tui.screens.dashboard import DashboardScreen
from sptdl.tui.screens.wizard import PipelineConfig, WizardScreen
from sptdl.tui.theme import APP_CSS


class SptdlApp(App):
    """SPT-DL DJ Console — interactive terminal interface."""

    CSS = APP_CSS
    TITLE = "SPT-DL DJ Console"

    def on_mount(self) -> None:
        self.push_screen(WizardScreen())

    def on_wizard_screen_launch_requested(
        self, message: WizardScreen.LaunchRequested
    ) -> None:
        """Transition from wizard to dashboard and run pipeline."""
        config = message.config
        dashboard = DashboardScreen()
        self.switch_screen(dashboard)
        self.run_worker(
            self._run_pipeline(config, dashboard),
            name="pipeline",
            exclusive=True,
        )

    async def _run_pipeline(
        self, config: PipelineConfig, dashboard: DashboardScreen
    ) -> None:
        """Execute the pipeline with real-time TUI updates."""
        from sptdl.spotify_client import (
            deduplicate_tracks,
            ingest_csv,
            ingest_spotify_url,
            save_manifest,
        )

        out_dir = Path("output")
        audio_dir = out_dir / "audio"
        export_dir = out_dir / "exports"
        manifest_path = out_dir / "manifest.json"

        # ── Phase 1: Ingest ────────────────────────────────
        dashboard.update_vu("ingest", 0, 1, "LIVE")
        try:
            if config.source_type == "csv":
                manifest = ingest_csv(Path(config.source_value))
            else:
                manifest = ingest_spotify_url(config.source_value)
            manifest.tracks = deduplicate_tracks(manifest.tracks)
            save_manifest(manifest, manifest_path)
        except Exception as exc:
            self.notify(f"Erreur ingestion: {exc}", severity="error")
            return

        track_count = len(manifest.tracks)
        dashboard.update_vu("ingest", track_count, track_count, "DONE")

        # ── Phase 2: Download ──────────────────────────────
        dashboard.update_vu("download", 0, track_count, "LIVE")

        from sptdl.downloader import download_tracks
        from sptdl.matcher import match_tracks_to_files
        from sptdl.tagger import tag_tracks

        # Download with progress callbacks
        download_results = download_tracks(
            manifest.tracks,
            audio_dir,
            concurrency=4,
            max_retries=3,
        )

        # Update VU + feed for completed downloads
        ok_count = 0
        fail_count = 0
        for track in manifest.tracks:
            dr = download_results.get(track.track_uri)
            if dr and dr.status == "completed":
                ok_count += 1
                title = f"{', '.join(track.artists)} - {track.title}"
                dashboard.add_track_entry(title, "ok")
            elif dr and dr.status == "failed":
                fail_count += 1
                title = f"{', '.join(track.artists)} - {track.title}"
                dashboard.add_track_entry(title, "failed")
            dashboard.update_vu("download", ok_count + fail_count, track_count)

        # Match unresolved
        unmatched = [
            t for t in manifest.tracks
            if download_results.get(t.track_uri) is None
            or download_results[t.track_uri].status == "failed"
        ]
        if unmatched:
            matched = match_tracks_to_files(unmatched, audio_dir)
            download_results.update(matched)

        tag_tracks(manifest.tracks, download_results)
        dashboard.update_vu("download", track_count, track_count, "DONE")

        # ── Phase 3: Sort ──────────────────────────────────
        dashboard.update_vu("sort", 0, track_count, "LIVE")

        from sptdl.ai_sorter import sort_tracks_ai
        from sptdl.analyzer import analyze_tracks, get_profile

        dj_profile = get_profile(config.profile_name)
        features = analyze_tracks(manifest.tracks, download_results)
        dashboard.update_vu("sort", track_count // 2, track_count)

        decisions = sort_tracks_ai(
            manifest.tracks,
            features,
            dj_profile,
            style_prompt=config.style_prompt or None,
        )
        dashboard.update_vu("sort", track_count, track_count, "DONE")

        # ── Phase 4: Export ────────────────────────────────
        dashboard.update_vu("export", 0, 3, "LIVE")

        from sptdl.exporters.csv_export import export_csv
        from sptdl.exporters.m3u import export_m3u, export_m3u_by_bucket
        from sptdl.exporters.serato_crate import (
            export_serato_crates_by_bucket,
            serato_available,
        )

        export_csv(
            decisions, manifest.tracks, features, download_results,
            export_dir / "set_plan.csv",
        )
        dashboard.update_vu("export", 1, 3)

        export_m3u(
            decisions, manifest.tracks, download_results,
            export_dir / "set_plan.m3u8",
        )
        export_m3u_by_bucket(
            decisions, manifest.tracks, download_results, export_dir,
        )
        dashboard.update_vu("export", 2, 3)

        if serato_available():
            export_serato_crates_by_bucket(
                decisions, manifest.tracks, download_results, export_dir,
            )
        dashboard.update_vu("export", 3, 3, "DONE")

        # ── Finished ───────────────────────────────────────
        final_ok = sum(1 for r in download_results.values() if r.status == "completed")
        final_fail = sum(1 for r in download_results.values() if r.status == "failed")
        final_skip = sum(1 for r in download_results.values() if r.status == "skipped")
        self.notify(
            f"Set termine! {final_ok} OK, {final_fail} echecs, {final_skip} skip",
            severity="information",
        )
```

**Step 4: Run tests**

Run: `python3 -m pytest tests/test_tui_screens.py -v`
Expected: 3 PASSED

**Step 5: Commit**

```bash
git add src/sptdl/tui/app.py tests/test_tui_screens.py
git commit -m "feat(tui): add main SptdlApp with wizard->dashboard flow"
```

---

### Task 12: Wire CLI entry point

**Files:**
- Modify: `src/sptdl/cli.py:31-44`

**Step 1: Write the failing test**

Add to `tests/test_tui_screens.py`:

```python
def test_cli_callback_invoke_flag():
    """The CLI callback should set invoke_without_command=True."""
    from sptdl.cli import app
    # Typer's callback info
    info = app.info
    assert info.invoke_without_command is True
```

**Step 2: Run test, verify fail**

Run: `python3 -m pytest tests/test_tui_screens.py::test_cli_callback_invoke_flag -v`
Expected: FAIL — `invoke_without_command` is not currently set

**Step 3: Modify cli.py callback**

Update the Typer app and callback in `src/sptdl/cli.py` so that calling `sptdl` with no arguments launches the TUI:

1. Add `invoke_without_command=True` to the `@app.callback()`:

```python
@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    config: Annotated[
        Optional[Path],
        typer.Option("--config", help="Chemin vers un fichier config TOML custom"),
    ] = None,
    log_level: Annotated[
        str,
        typer.Option("--log-level", help="Niveau de log: debug, info, warning"),
    ] = "info",
) -> None:
    """CLI DJ intelligent pour telecharger et trier de la musique Spotify."""
    set_runtime_config_path(config)
    _state["log_level"] = log_level

    if ctx.invoked_subcommand is None:
        from sptdl.tui.app import SptdlApp
        SptdlApp().run()
```

This requires adding `ctx: typer.Context` as the first parameter and `invoke_without_command=True` to the decorator.

**Step 4: Run tests**

Run: `python3 -m pytest tests/test_tui_screens.py tests/test_tui_theme.py tests/test_tui_widgets.py -v`
Expected: all PASSED

**Step 5: Manual verification**

Run: `sptdl`
Expected: The Textual TUI launches fullscreen with the wizard (logo + source panel + channel panel + launch button)

**Step 6: Commit**

```bash
git add src/sptdl/cli.py tests/test_tui_screens.py
git commit -m "feat(tui): wire sptdl (no args) to launch TUI DJ Console"
```

---

### Task 13: Add widget `__init__` re-exports

**Files:**
- Modify: `src/sptdl/tui/widgets/__init__.py`
- Modify: `src/sptdl/tui/screens/__init__.py`

**Step 1: Add exports**

```python
# src/sptdl/tui/widgets/__init__.py
"""TUI widgets — DJ-themed UI components."""

from sptdl.tui.widgets.channel_panel import ChannelPanel
from sptdl.tui.widgets.launch_button import LaunchButton
from sptdl.tui.widgets.logo import LogoWidget
from sptdl.tui.widgets.now_playing import NowPlaying
from sptdl.tui.widgets.source_panel import SourcePanel
from sptdl.tui.widgets.vu_meter import VuMeter

__all__ = [
    "ChannelPanel",
    "LaunchButton",
    "LogoWidget",
    "NowPlaying",
    "SourcePanel",
    "VuMeter",
]
```

```python
# src/sptdl/tui/screens/__init__.py
"""TUI screens — wizard and dashboard."""

from sptdl.tui.screens.dashboard import DashboardScreen
from sptdl.tui.screens.wizard import WizardScreen

__all__ = ["DashboardScreen", "WizardScreen"]
```

**Step 2: Verify imports work**

Run: `python3 -c "from sptdl.tui.widgets import ChannelPanel, VuMeter; print('OK')"`
Expected: `OK`

**Step 3: Commit**

```bash
git add src/sptdl/tui/widgets/__init__.py src/sptdl/tui/screens/__init__.py
git commit -m "feat(tui): add widget and screen re-exports"
```

---

### Task 14: Run full test suite + manual QA

**Step 1: Run all tests**

Run: `python3 -m pytest tests/ -v`
Expected: All tests pass (existing + new TUI tests)

**Step 2: Manual TUI test**

Run: `sptdl`
Expected: Full wizard renders with:
- SPT-DL ASCII logo with blue gradient
- Source panel with rotary knobs (URL selected by default)
- Channel panel with 4 faders (open_format selected by default)
- Style prompt input
- PLAY button

Verify:
- Click CSV knob → input placeholder changes
- Click different fader → profile selection updates
- Press PLAY without input → error notification
- Press Escape → exits cleanly

**Step 3: Verify existing CLI still works**

Run: `sptdl doctor`
Run: `sptdl profile list`
Expected: Both work unchanged

**Step 4: Final commit**

```bash
git add -A
git commit -m "feat(tui): TUI DJ Console v1 — wizard + dashboard with DJ visual vocabulary"
```

---

## File Summary

| Action | Path |
|--------|------|
| Modify | `pyproject.toml` |
| Create | `src/sptdl/tui/__init__.py` |
| Create | `src/sptdl/tui/theme.py` |
| Create | `src/sptdl/tui/app.py` |
| Create | `src/sptdl/tui/widgets/__init__.py` |
| Create | `src/sptdl/tui/widgets/logo.py` |
| Create | `src/sptdl/tui/widgets/source_panel.py` |
| Create | `src/sptdl/tui/widgets/channel_panel.py` |
| Create | `src/sptdl/tui/widgets/launch_button.py` |
| Create | `src/sptdl/tui/widgets/vu_meter.py` |
| Create | `src/sptdl/tui/widgets/now_playing.py` |
| Create | `src/sptdl/tui/screens/__init__.py` |
| Create | `src/sptdl/tui/screens/wizard.py` |
| Create | `src/sptdl/tui/screens/dashboard.py` |
| Modify | `src/sptdl/cli.py` |
| Create | `tests/test_tui_theme.py` |
| Create | `tests/test_tui_widgets.py` |
| Create | `tests/test_tui_screens.py` |
