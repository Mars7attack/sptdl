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
    status: reactive[str] = reactive("")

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
        text.append(f"  {self.label:<10}", style="bold #A5B4FC")

        bar_width = 40
        filled = int(self.pct * bar_width)
        empty = bar_width - filled

        bar_style = "#34D399" if self.is_done else "#A78BFA"
        text.append(DJ_SYMBOLS["vu_filled"] * filled, style=bar_style)
        text.append(DJ_SYMBOLS["vu_empty"] * empty, style="#3d3456")

        if self.total > 0:
            if self.is_done:
                text.append(f"  {self.current:>4}", style="#34D399")
            else:
                text.append(f"  {int(self.pct * 100):>3}%", style="#C084FC")
        else:
            text.append("    ·", style="#A5B4FC")

        status = self.status or ("DONE" if self.is_done else "LIVE" if self.current > 0 else DJ_SYMBOLS["waiting"])
        status_style = "#34D399" if status == "DONE" else "#C084FC" if status == "LIVE" else "#A5B4FC"
        text.append(f"  {status}", style=status_style)

        return text
