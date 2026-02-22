"""Tests for TUI screens."""

from sptdl.tui.screens.wizard import WizardScreen, PipelineConfig
from sptdl.tui.screens.dashboard import DashboardScreen


def test_wizard_screen_instantiates():
    screen = WizardScreen()
    assert screen is not None


def test_pipeline_config_dataclass():
    config = PipelineConfig(
        source_type="url",
        source_value="https://open.spotify.com/playlist/test",
        profile_name="warmup",
        style_prompt="disco vibes",
    )
    assert config.source_type == "url"
    assert config.profile_name == "warmup"


def test_dashboard_screen_instantiates():
    screen = DashboardScreen()
    assert screen is not None
