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


def test_pipeline_config_ai_defaults():
    config = PipelineConfig(
        source_type="url",
        source_value="https://open.spotify.com/playlist/test",
        profile_name="warmup",
        style_prompt="",
    )
    assert config.no_ai is True
    assert config.ai_provider == ""
    assert config.ai_api_key == ""
    assert config.save_api_key is False


def test_dashboard_screen_instantiates():
    screen = DashboardScreen()
    assert screen is not None


from sptdl.tui.app import SptdlApp


def test_app_instantiates():
    app = SptdlApp()
    assert app is not None


def test_app_has_css():
    app = SptdlApp()
    assert app.CSS is not None
    assert "background" in app.CSS


def test_cli_callback_invoke_flag():
    """The CLI callback should set invoke_without_command=True."""
    from sptdl.cli import app as cli_app
    assert cli_app.registered_callback is not None
    assert cli_app.registered_callback.invoke_without_command is True
