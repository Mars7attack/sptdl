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
