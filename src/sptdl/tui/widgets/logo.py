"""ASCII art logo header widget."""

from __future__ import annotations

from textual.widget import Widget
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
