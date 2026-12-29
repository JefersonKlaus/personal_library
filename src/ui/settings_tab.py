"""Configurações tab: the library, the Groq AI key and the library tool.

The first time the app opens (no library yet) this is the only screen: a welcome note on
top and the "Começar" button at the bottom, enabled once a library is chosen. After that it
is the last tab, and the app always opens in the Galeria.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

import flet as ft

from .. import APP_NAME
from ..core.settings import Settings
from ..importing.groq_client import API_KEY_ENV, DEFAULT_MODEL, resolve_api_key
from ..library.manager import PRODUCT
from .theme import GOOD, WARNING, tone
from .widgets import section

if TYPE_CHECKING:  # for the editor only; avoids a circular import
    from .app import PersonalLibraryApp

GROQ_KEYS_URL = "https://console.groq.com/keys"


def ai_key_configured(settings: Settings) -> bool:
    """Is there a Groq key (typed in Configurações or in the environment variable)?"""
    return bool(resolve_api_key(settings.groq_api_key))


class SettingsTab:
    """Controls and actions of the Configurações tab (and of the first-run screen)."""

    def __init__(self, app: "PersonalLibraryApp") -> None:
        self.app = app
        settings = app.settings
        # First run only
        self.welcome = ft.Container(
            visible=False, padding=16, border_radius=8, bgcolor=ft.Colors.PRIMARY_CONTAINER,
            content=ft.Column(spacing=6, controls=[
                ft.Row(controls=[
                    ft.Icon(ft.Icons.WAVING_HAND_OUTLINED, color=ft.Colors.ON_PRIMARY_CONTAINER),
                    ft.Text(f"Bem-vindo ao {APP_NAME}!", size=18, weight=ft.FontWeight.BOLD,
                            color=ft.Colors.ON_PRIMARY_CONTAINER),
                ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Text("Antes de começar, configure o app: escolha a biblioteca onde ficam os "
                        "seus livros (ou crie uma nova). A chave da Groq é opcional e pode ser "
                        "informada depois, aqui mesmo, na aba Configurações.",
                        color=ft.Colors.ON_PRIMARY_CONTAINER),
            ]))
        self.btn_start = ft.FilledButton("Começar", icon=ft.Icons.ARROW_FORWARD,
                                         on_click=self.on_start, visible=False)
        self.start_hint = ft.Text("Escolha uma biblioteca para continuar.", size=12,
                                  visible=False)
        # Groq AI
        self.ai_key_field = ft.TextField(
            label="Chave da API da Groq", value=settings.groq_api_key, password=True,
            can_reveal_password=True, dense=True, expand=True,
            hint_text="gsk_… (crie em console.groq.com)", on_change=self.on_ai_change)
        self.ai_model_field = ft.TextField(
            label="Modelo", value=settings.groq_model, dense=True, width=260,
            hint_text=DEFAULT_MODEL, on_change=self.on_ai_change)
        self.ai_status = ft.Text(size=12)
        # The library tool
        self.cli_field = ft.TextField(
            label=f"Caminho do {PRODUCT} (pasta de instalação ou a ferramenta de linha de "
                  "comando): só se ele não for encontrado sozinho",
            value=settings.cli_path, dense=True, on_change=self.on_cli_change)
        self.cli_status = ft.Text(size=12, selectable=True)

    # ================================================================== building

    def build(self) -> ft.Control:
        ai_help = ft.Text(
            "Com uma chave da Groq, a aba Importar mostra a opção Usar Groq AI: a IA completa "
            "título, autores, série, volume, ano, editora e idioma de PDFs com nomes sem "
            f"padrão. Crie uma chave gratuita em {GROQ_KEYS_URL}. A chave fica salva nas "
            "preferências deste computador (em texto simples); se preferir não salvar, deixe "
            f"o campo vazio e defina a variável de ambiente {API_KEY_ENV}.", size=12)
        sections = ft.Column(scroll=ft.ScrollMode.AUTO, spacing=10, expand=True, controls=[
            self.welcome,
            section("Biblioteca", *self.app.library_picker.controls()),
            section("Groq AI (opcional)", ai_help,
                    ft.Row(controls=[self.ai_key_field, self.ai_model_field],
                           vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    self.ai_status),
            section(PRODUCT, self.cli_field, self.cli_status),
        ])
        # Outside the scroll area: always visible, even in short windows.
        start_row = ft.Row(controls=[self.btn_start, self.start_hint],
                           vertical_alignment=ft.CrossAxisAlignment.CENTER)
        return ft.Container(padding=12, expand=True, content=ft.Column(
            controls=[sections, start_row], spacing=10, expand=True))

    def store(self, settings: Settings) -> None:
        settings.groq_api_key = (self.ai_key_field.value or "").strip()
        settings.groq_model = (self.ai_model_field.value or "").strip() or DEFAULT_MODEL
        settings.cli_path = (self.cli_field.value or "").strip()

    # ================================================================== state

    def refresh(self) -> None:
        """Status lines (key, library tool) and the first-run button."""
        page = self.app.page
        settings = self.app.settings
        if settings.groq_api_key:
            self.ai_status.value = ("Chave configurada: a opção Usar Groq AI aparece na aba "
                                    "Importar.")
            self.ai_status.color = tone(GOOD, page)
        elif ai_key_configured(settings):
            self.ai_status.value = (f"Usando a chave da variável de ambiente {API_KEY_ENV}: a "
                                    "opção Usar Groq AI aparece na aba Importar.")
            self.ai_status.color = tone(GOOD, page)
        else:
            self.ai_status.value = "Sem chave: a aba Importar não mostra a opção de IA."
            self.ai_status.color = ft.Colors.ON_SURFACE_VARIANT
        cli = self.app.cli()
        if cli is not None:
            where = getattr(cli, "executable", None)
            self.cli_status.value = f"{PRODUCT} encontrado" + (f": {where}" if where else ".")
            self.cli_status.color = tone(GOOD, page)
        else:
            self.cli_status.value = (f"{PRODUCT} não encontrado: instale-o ou informe o caminho "
                                     "acima. Sem ele não dá para importar nem criar bibliotecas.")
            self.cli_status.color = tone(WARNING, page)
        self._refresh_start()

    def _refresh_start(self) -> None:
        setup = self.app.setup_mode
        self.welcome.visible = self.btn_start.visible = setup
        self.btn_start.disabled = self.app.library is None
        self.start_hint.visible = setup and self.app.library is None

    # ================================================================== events

    def on_ai_change(self, _event: Any) -> None:
        """Saved as it is typed: the Importar tab shows "Usar Groq AI" as soon as there is
        a key (and hides it when the key is erased)."""
        self.app.save()
        self.refresh()
        self.app.import_tab.refresh_ai()
        self.app.page.update()

    def on_cli_change(self, _event: Any) -> None:
        self.app.save()
        self.refresh()
        self.app.import_tab.refresh_library()
        self.app.page.update()

    async def on_start(self, _event: Any) -> None:
        """First run: the library is chosen, off to the app (Galeria)."""
        if self.app.library is not None:
            await self.app.finish_setup()
