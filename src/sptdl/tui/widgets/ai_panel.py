"""AI configuration panel — toggle IA on/off, provider selection, API key input."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.reactive import reactive
from textual.widget import Widget
from textual.widgets import Checkbox, Input, RadioButton, RadioSet, Static

from sptdl.config import get_api_key_for_provider, load_config
from sptdl.tui.theme import DJ_SYMBOLS

_PROVIDERS = [
    ("claude", "Claude (Anthropic)"),
    ("openai", "OpenAI (GPT-4o)"),
    ("gemini", "Gemini (Google)"),
]


class AiPanel(Widget):
    """AI sorting configuration — toggle, provider selection, API key."""

    DEFAULT_CSS = """
    AiPanel {
        height: auto;
        padding: 1 2;
        border: solid #8B5CF6;
    }

    AiPanel .panel-header {
        text-style: bold;
        color: #8B5CF6;
        padding-bottom: 1;
    }

    AiPanel .toggle-row {
        height: auto;
        padding: 0 1;
    }

    AiPanel .provider-row {
        height: auto;
        padding: 1 1 0 1;
    }

    AiPanel .radio-row {
        height: auto;
        padding: 0 1;
    }

    AiPanel RadioSet {
        width: 1fr;
    }

    AiPanel RadioButton {
        padding: 0 1;
    }

    AiPanel .key-section {
        height: auto;
        padding: 1 1 0 1;
    }

    AiPanel .key-status {
        height: 1;
        padding: 0 1;
    }

    AiPanel .hidden {
        display: none;
    }
    """

    ai_enabled: reactive[bool] = reactive(False)
    selected_provider: reactive[str] = reactive("gemini")

    class AiConfigChanged(Message):
        """Emitted when AI config changes."""
        def __init__(self, enabled: bool, provider: str, api_key: str, save_key: bool) -> None:
            super().__init__()
            self.enabled = enabled
            self.provider = provider
            self.api_key = api_key
            self.save_key = save_key

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._existing_key = ""

    def compose(self) -> ComposeResult:
        yield Static(
            f"─ AI SORTING {DJ_SYMBOLS['led_strip']} ─",
            classes="panel-header",
        )
        with Horizontal(classes="radio-row"):
            with RadioSet(id="ai-mode"):
                yield RadioButton(
                    "Tri heuristique (sans IA)",
                    id="mode-no-ai",
                    value=True,
                    classes="knob-active",
                )
                yield RadioButton(
                    "Tri IA",
                    id="mode-ai",
                    classes="knob-inactive",
                )

        with Vertical(id="ai-details", classes="hidden"):
            yield Static("PROVIDER", classes="panel-header provider-row")
            with Horizontal(classes="radio-row"):
                with RadioSet(id="provider-set"):
                    for prov_id, prov_label in _PROVIDERS:
                        is_active = prov_id == self.selected_provider
                        cls = "knob-active" if is_active else "knob-inactive"
                        yield RadioButton(
                            prov_label,
                            id=f"prov-{prov_id}",
                            value=is_active,
                            classes=cls,
                        )

            with Vertical(classes="key-section"):
                yield Static("", id="key-status", classes="key-status")
                yield Input(
                    placeholder="Entrez votre cle API...",
                    id="api-key-input",
                    password=True,
                )
                yield Checkbox(
                    "Sauvegarder la cle dans ~/.config/sptdl/.env",
                    id="save-key-checkbox",
                    value=True,
                )

    def on_mount(self) -> None:
        """Check for existing keys on mount."""
        self._set_ai_details_enabled(False)
        self._check_existing_key()

    def on_radio_set_changed(self, event: RadioSet.Changed) -> None:
        """Handle keyboard/mouse selection changes."""
        if event.radio_set.id == "ai-mode":
            self.ai_enabled = event.pressed.id == "mode-ai"
            return

        if event.radio_set.id == "provider-set":
            widget_id = event.pressed.id or ""
            if widget_id.startswith("prov-"):
                prov = widget_id.removeprefix("prov-")
                for pid, _ in _PROVIDERS:
                    if pid == prov:
                        self.selected_provider = prov
                        break

    def watch_ai_enabled(self, value: bool) -> None:
        """Show/hide AI details section."""
        try:
            mode_ai = self.query_one("#mode-ai", RadioButton)
            mode_no_ai = self.query_one("#mode-no-ai", RadioButton)
            details = self.query_one("#ai-details")
        except Exception:
            return

        if value:
            mode_ai.value = True
            mode_ai.set_classes("knob-active")
            mode_no_ai.set_classes("knob-inactive")
            details.remove_class("hidden")
            self._set_ai_details_enabled(True)
            self._check_existing_key()
        else:
            mode_no_ai.value = True
            mode_ai.set_classes("knob-inactive")
            mode_no_ai.set_classes("knob-active")
            details.add_class("hidden")
            self._set_ai_details_enabled(False)

    def watch_selected_provider(self, value: str) -> None:
        """Update provider knob visuals."""
        for prov_id, prov_label in _PROVIDERS:
            try:
                widget = self.query_one(f"#prov-{prov_id}", RadioButton)
                is_active = prov_id == value
                if is_active:
                    widget.value = True
                widget.set_classes("knob-active" if is_active else "knob-inactive")
            except Exception:
                pass
        self._check_existing_key()

    def _set_ai_details_enabled(self, enabled: bool) -> None:
        """Disable hidden controls so they are removed from keyboard tab order."""
        for prov_id, _ in _PROVIDERS:
            try:
                self.query_one(f"#prov-{prov_id}", RadioButton).disabled = not enabled
            except Exception:
                pass
        try:
            self.query_one("#provider-set", RadioSet).disabled = not enabled
        except Exception:
            pass
        try:
            self.query_one("#api-key-input", Input).disabled = not enabled
        except Exception:
            pass
        try:
            self.query_one("#save-key-checkbox", Checkbox).disabled = not enabled
        except Exception:
            pass

    def _check_existing_key(self) -> None:
        """Check if API key already exists for selected provider."""
        try:
            config = load_config()
            key = get_api_key_for_provider(self.selected_provider, config)
            status = self.query_one("#key-status", Static)
            key_input = self.query_one("#api-key-input", Input)
            checkbox = self.query_one("#save-key-checkbox", Checkbox)

            if key:
                self._existing_key = key
                masked = key[:4] + "..." + key[-4:] if len(key) > 8 else "****"
                status.update(f"  {DJ_SYMBOLS['check']} Cle trouvee: {masked}")
                status.set_classes("key-status success-text")
                key_input.placeholder = "Laisser vide pour utiliser la cle existante"
                checkbox.add_class("hidden")
            else:
                self._existing_key = ""
                status.update("  Aucune cle trouvee")
                status.set_classes("key-status error-text")
                key_input.placeholder = "Entrez votre cle API..."
                checkbox.remove_class("hidden")
        except Exception:
            pass

    @property
    def api_key(self) -> str:
        """Return the API key — user input or existing."""
        try:
            user_input = self.query_one("#api-key-input", Input).value.strip()
            if user_input:
                return user_input
        except Exception:
            pass
        return self._existing_key

    @property
    def save_key(self) -> bool:
        """Whether user wants to save the key."""
        try:
            return self.query_one("#save-key-checkbox", Checkbox).value
        except Exception:
            return False
