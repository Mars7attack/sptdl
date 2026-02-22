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
