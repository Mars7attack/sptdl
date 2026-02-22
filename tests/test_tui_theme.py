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
