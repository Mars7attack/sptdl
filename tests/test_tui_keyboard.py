"""Keyboard navigation tests for the wizard screen."""

from __future__ import annotations

import pytest

from sptdl.tui.app import SptdlApp
from sptdl.tui.widgets.ai_panel import AiPanel
from sptdl.tui.widgets.channel_panel import ChannelPanel
from sptdl.tui.widgets.source_panel import SourcePanel


@pytest.mark.asyncio
async def test_tab_navigation_moves_focus_between_controls():
    app = SptdlApp()
    async with app.run_test() as pilot:
        await pilot.pause()

        assert app.focused is not None
        assert app.focused.id == "source-mode"

        await pilot.press("tab")
        await pilot.pause()
        assert app.focused is not None
        assert app.focused.id == "source-input"

        await pilot.press("tab")
        await pilot.pause()
        assert app.focused is not None
        assert app.focused.id == "profile-select"

        await pilot.press("tab")
        await pilot.pause()
        assert app.focused is not None
        assert app.focused.id == "style-prompt"

        await pilot.press("tab")
        await pilot.pause()
        assert app.focused is not None
        assert app.focused.id == "ai-mode"

        await pilot.press("tab")
        await pilot.pause()
        assert app.focused is not None
        assert app.focused.id == "play-btn"

        await pilot.press("shift+tab")
        await pilot.pause()
        assert app.focused is not None
        assert app.focused.id == "ai-mode"


@pytest.mark.asyncio
async def test_source_mode_is_keyboard_changeable():
    app = SptdlApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        screen = app.screen
        source_panel = screen.query_one("#source-panel", SourcePanel)
        assert source_panel.source_type == "url"

        await pilot.press("down")
        await pilot.pause()
        assert source_panel.source_type == "csv"

        await pilot.press("up")
        await pilot.pause()
        assert source_panel.source_type == "url"


@pytest.mark.asyncio
async def test_profile_select_is_keyboard_changeable():
    app = SptdlApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        screen = app.screen
        channel_panel = screen.query_one("#channel-panel", ChannelPanel)
        app.action_focus_next()  # source-input
        app.action_focus_next()  # profile-select
        await pilot.pause()
        assert channel_panel.selected_profile == "open_format"

        await pilot.press("up")
        await pilot.pause()
        assert channel_panel.selected_profile == "closing"

        await pilot.press("down")
        await pilot.pause()
        assert channel_panel.selected_profile == "open_format"


@pytest.mark.asyncio
async def test_ai_hidden_controls_are_not_in_tab_order_by_default():
    app = SptdlApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        screen = app.screen
        ai_panel = screen.query_one("#ai-panel", AiPanel)
        assert ai_panel.ai_enabled is False

        focus_chain = []
        for _ in range(8):
            focus_chain.append(getattr(app.focused, "id", None))
            await pilot.press("tab")
            await pilot.pause()

        assert "api-key-input" not in focus_chain
        assert "save-key-checkbox" not in focus_chain
