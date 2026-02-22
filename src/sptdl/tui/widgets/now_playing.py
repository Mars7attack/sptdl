"""Now Playing feed — real-time CDJ-style track status display."""

from __future__ import annotations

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

    def __init__(self, max_visible: int = 8, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.max_visible = max_visible
        self.entries: list[tuple[str, str]] = []

    def add_entry(self, title: str, status: str) -> None:
        """Add a track entry. status: 'downloading', 'ok', 'failed', 'skipped'."""
        self.entries.append((title, status))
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
            return "\u2717 FAIL", "#FB7185"
        if status == "skipped":
            return "\u2013 skip", "#A5B4FC"
        return status, "#A5B4FC"

    def render(self) -> Text:
        text = Text()
        if not self.entries:
            text.append("  (en attente...)", style="#A5B4FC")
            return text

        for title, status in self.entries:
            arrow = DJ_SYMBOLS["track_arrow"]
            status_text, style = self._status_display(status)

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
