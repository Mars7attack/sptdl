"""Tests for TUI widgets."""

from __future__ import annotations

from sptdl.tui.widgets.logo import LOGO_ART
from sptdl.tui.widgets.source_panel import SourcePanel
from sptdl.tui.widgets.channel_panel import ChannelPanel
from sptdl.tui.widgets.launch_button import LaunchButton


# ── Logo ──────────────────────────────────────────────────

def test_logo_art_is_multiline():
    assert "\n" in LOGO_ART


def test_logo_art_contains_block_chars():
    flat = LOGO_ART.replace("\n", " ")
    assert "██" in flat


# ── SourcePanel ───────────────────────────────────────────

def test_source_panel_instantiates():
    panel = SourcePanel()
    assert panel is not None


def test_source_panel_has_source_type():
    panel = SourcePanel()
    assert panel.source_type in ("url", "csv")


# ── ChannelPanel ──────────────────────────────────────────

def test_channel_panel_instantiates():
    panel = ChannelPanel()
    assert panel is not None


def test_channel_panel_profiles_loaded():
    panel = ChannelPanel()
    assert len(panel.profiles) == 4


def test_channel_panel_default_profile():
    panel = ChannelPanel()
    assert panel.selected_profile in ("warmup", "prime_time", "closing", "open_format")


# ── LaunchButton ──────────────────────────────────────────

def test_launch_button_instantiates():
    btn = LaunchButton()
    assert btn is not None


def test_launch_button_label_has_play_symbol():
    btn = LaunchButton()
    assert "▶▶" in btn.label_text


# ── VU-metre ──────────────────────────────────────────────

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


# ── NowPlaying ────────────────────────────────────────────

from sptdl.tui.widgets.now_playing import NowPlaying


def test_now_playing_instantiates():
    np = NowPlaying()
    assert np is not None


def test_now_playing_add_entry():
    np = NowPlaying()
    np.add_entry("Donna Summer - Hot Stuff", "downloading")
    assert len(np.entries) == 1
    assert np.entries[0][1] == "downloading"


def test_now_playing_max_visible():
    np = NowPlaying(max_visible=3)
    for i in range(10):
        np.add_entry(f"Track {i}", "ok")
    assert len(np.entries) == 3


# ── AiPanel ──────────────────────────────────────────────

from sptdl.tui.widgets.ai_panel import AiPanel


def test_ai_panel_instantiates():
    panel = AiPanel()
    assert panel is not None


def test_ai_panel_defaults_disabled():
    panel = AiPanel()
    assert panel.ai_enabled is False


def test_ai_panel_default_provider():
    panel = AiPanel()
    assert panel.selected_provider == "gemini"


def test_ai_panel_toggle_enabled():
    panel = AiPanel()
    panel.ai_enabled = True
    assert panel.ai_enabled is True


def test_ai_panel_provider_selection():
    panel = AiPanel()
    panel.selected_provider = "claude"
    assert panel.selected_provider == "claude"
