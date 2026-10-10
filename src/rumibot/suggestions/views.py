from __future__ import annotations

from collections.abc import Awaitable, Callable
from io import BytesIO
from typing import TYPE_CHECKING

import discord
from discord import ui

from rumibot.assets import PANEL_IMAGE_FILENAME
from rumibot.common import BRAND, DANGER, SUCCESS, clip, quote
from rumibot.suggestions.chart import vote_shares
from rumibot.suggestions.models import Suggestion, SuggestionState, VoteChoice

if TYPE_CHECKING:
    from rumibot.suggestions.cog import SuggestionCog


ButtonHandler = Callable[[discord.Interaction], Awaitable[None]]


class CallbackButton(ui.Button):
    def __init__(self, *, handler: ButtonHandler, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._handler = handler

    async def callback(self, interaction: discord.Interaction) -> None:
        await self._handler(interaction)


def _button(
    *,
    label: str,
    custom_id: str,
    handler: ButtonHandler,
    style: discord.ButtonStyle = discord.ButtonStyle.secondary,
) -> CallbackButton:
    return CallbackButton(
        label=label,
        custom_id=custom_id,
        style=style,
        handler=handler,
    )


def _state_accent(state: SuggestionState) -> int:
    if state is SuggestionState.ACCEPTED:
        return SUCCESS
    if state in {SuggestionState.INVALID, SuggestionState.DUPLICATE, SuggestionState.REJECTED}:
        return DANGER
    return BRAND


def _state_label(state: SuggestionState) -> str:
    return {
        SuggestionState.PENDING: "Pendiente",
        SuggestionState.VALID: "Válida",
        SuggestionState.INVALID: "Inválida",
        SuggestionState.DUPLICATE: "Duplicada",
        SuggestionState.ACCEPTED: "Aceptada",
        SuggestionState.REJECTED: "Rechazada",
        SuggestionState.UNDECIDED: "Sin decisión final",
    }[state]


def _header_items(
    cog: SuggestionCog, suggestion: Suggestion
) -> tuple[ui.TextDisplay, ui.TextDisplay]:
    return (
        ui.TextDisplay(f"-# {suggestion.code}"),
        ui.TextDisplay(
            f"**Creada por:** {suggestion.public_name} "
            f"**Fecha Creación:** <t:{cog.timestamp(suggestion)}:F>\n\n"
            f"> ## {suggestion.title}\n"
        ),
    )


class SuggestionPanelView(ui.LayoutView):
    def __init__(self, cog: SuggestionCog) -> None:
        super().__init__(timeout=None)
        button = _button(
            label="Crear sugerencia",
            custom_id="rumi:suggestions:new",
            handler=cog.open_suggestion_modal,
            style=discord.ButtonStyle.secondary,
        )
        gallery = ui.MediaGallery()
        gallery.add_item(
            media=f"attachment://{PANEL_IMAGE_FILENAME}",
            description="Sugerencias RUMI",
        )
        self.add_item(gallery)
        self.add_item(
            ui.Container(
                ui.TextDisplay("-# Panel de creación de sugerencias"),
                ui.Separator(),
                ui.TextDisplay(
                    "> Este es el lugar dónde puedes publicar sugerencias sobre cualquier cosa del servidor!"
                ),
                ui.Separator(),
                ui.TextDisplay(
                    "> ## ¿Cómo creo una sugerencia?\n"
                    "> Para crear una sugerencia, simplemente haz clic en el botón **Crear sugerencia**. "
                    "Se abrirá un formulario donde podrás ingresar el título y la descripción de tu idea.\n\n"
                    "> *Las sugerencias pasan por un proceso de validación manual. Además, aunque se puedan "
                    "publicar de forma anónima, el staff seguirá teniendo acceso a la identidad de quien las crea.*"
                ),
                accent_colour=discord.Colour(BRAND),
            )
        )
        self.add_item(ui.ActionRow(button))


class SuggestionSubmitModal(ui.Modal, title="Nueva sugerencia"):
    def __init__(self, cog: SuggestionCog) -> None:
        super().__init__(timeout=300)
        self.cog = cog
        self.identity_select = ui.Select(
            custom_id="rumi:suggestions:identity",
            placeholder="Elige cómo aparecerá tu nombre",
            options=[
                discord.SelectOption(label="Usar mi nombre", value="name"),
                discord.SelectOption(label="Anónimo", value="anonymous"),
            ],
        )
        self.title_input = ui.TextInput(
            custom_id="rumi:suggestions:title",
            placeholder="Título breve de la sugerencia",
            max_length=100,
        )
        self.description_input = ui.TextInput(
            custom_id="rumi:suggestions:description",
            placeholder="Explica tu propuesta",
            style=discord.TextStyle.paragraph,
            max_length=2000,
        )
        self.notify_select = ui.Select(
            custom_id="rumi:suggestions:notify",
            placeholder="¿Quieres recibir un aviso por DM?",
            options=[
                discord.SelectOption(label="Sí, avísame", value="yes"),
                discord.SelectOption(label="No recibir avisos", value="no"),
            ],
        )
        self.add_item(
            ui.Label(
                text="Identidad pública",
                description="Elige si tu nombre aparecerá en el canal público.",
                component=self.identity_select,
            )
        )
        self.add_item(ui.Label(text="Título", component=self.title_input))
        self.add_item(ui.Label(text="Descripción", component=self.description_input))
        self.add_item(
            ui.Label(
                text="Aviso por DM",
                description="Solo se usa para comunicar el resultado de la validación.",
                component=self.notify_select,
            )
        )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.submit_suggestion(
            interaction,
            anonymous=self.identity_select.values[0] == "anonymous",
            notify_validation=self.notify_select.values[0] == "yes",
            title=self.title_input.value.strip(),
            description=self.description_input.value.strip(),
        )


class InvalidSuggestionModal(ui.Modal, title="Invalidar sugerencia"):
    reason_input = ui.TextInput(
        label="Motivo",
        style=discord.TextStyle.paragraph,
        max_length=1000,
    )

    def __init__(self, cog: SuggestionCog, code: str) -> None:
        super().__init__(timeout=300)
        self.cog = cog
        self.code = code

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.invalidate_suggestion(
            interaction, self.code, self.reason_input.value.strip()
        )


class DuplicateSuggestionModal(ui.Modal, title="Marcar como duplicada"):
    reference_input = ui.TextInput(label="Código original", placeholder="S-0001", max_length=20)
    reason_input = ui.TextInput(
        label="Motivo",
        style=discord.TextStyle.paragraph,
        max_length=1000,
    )

    def __init__(self, cog: SuggestionCog, code: str) -> None:
        super().__init__(timeout=300)
        self.cog = cog
        self.code = code

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.duplicate_suggestion(
            interaction,
            self.code,
            self.reference_input.value.strip().upper(),
            self.reason_input.value.strip(),
        )


class DecisionModal(ui.Modal, title="Respuesta del staff"):
    def __init__(self, cog: SuggestionCog, code: str, state: SuggestionState) -> None:
        super().__init__(timeout=300)
        self.cog = cog
        self.code = code
        self.state = state
        self.response_input = ui.TextInput(
            custom_id="rumi:suggestions:staff-response",
            style=discord.TextStyle.paragraph,
            max_length=1500,
        )
        self.display_name_select = ui.Select(
            custom_id="rumi:suggestions:staff-signature",
            placeholder="Elige cómo firmar la respuesta",
            options=[
                discord.SelectOption(label="Mi nombre", value="name"),
                discord.SelectOption(label="Equipo de RUMI", value="team"),
            ],
        )
        self.add_item(ui.Label(text="Respuesta o motivo", component=self.response_input))
        self.add_item(
            ui.Label(
                text="Firma",
                description="Elige si se muestra tu nombre o el equipo de RUMI.",
                component=self.display_name_select,
            )
        )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        display_name = (
            "Equipo de RUMI"
            if self.display_name_select.values[0] == "team"
            else interaction.user.display_name
        )
        await self.cog.decide_suggestion(
            interaction,
            self.code,
            self.state,
            self.response_input.value.strip(),
            display_name,
        )


class SuggestionAdminView(ui.LayoutView):
    def __init__(
        self,
        cog: SuggestionCog,
        suggestion: Suggestion,
        *,
        yes_votes: int = 0,
        no_votes: int = 0,
        reports: int = 0,
    ) -> None:
        super().__init__(timeout=None)
        self.cog = cog
        self.code = suggestion.code
        control = (
            "> ## Control\n"
            f"> **Autor real:** <@{suggestion.author_id}>\n"
            f"> **Nombre público:** {suggestion.public_name}\n"
            f"> **Estado:** {_state_label(suggestion.state)}\n"
            f"> **Votos:** Sí `{yes_votes}` · No `{no_votes}`\n"
            f"> **Reportes:** `{reports}`"
        )
        if suggestion.reason:
            control += f"\n> **Respuesta/motivo:** {clip(quote(suggestion.reason), 900)}"
        if suggestion.duplicate_code:
            control += f"\n> **Original:** `{suggestion.duplicate_code}`"
        header_code, header = _header_items(cog, suggestion)
        self.add_item(
            ui.Container(
                header_code,
                header,
                ui.Separator(spacing=discord.SeparatorSpacing.large),
                ui.TextDisplay(quote(suggestion.description, limit=1800)),
                ui.Separator(spacing=discord.SeparatorSpacing.large),
                ui.TextDisplay(control),
                accent_colour=discord.Colour(_state_accent(suggestion.state)),
            )
        )

        if suggestion.state is SuggestionState.PENDING:
            row = ui.ActionRow(
                _button(
                    label="Valida",
                    custom_id=f"rumi:suggestions:{self.code}:valid",
                    handler=self._valid,
                    style=discord.ButtonStyle.success,
                ),
                _button(
                    label="Invalida",
                    custom_id=f"rumi:suggestions:{self.code}:invalid",
                    handler=self._invalid,
                    style=discord.ButtonStyle.danger,
                ),
                _button(
                    label="Duplicada",
                    custom_id=f"rumi:suggestions:{self.code}:duplicate",
                    handler=self._duplicate,
                ),
            )
        elif suggestion.state is SuggestionState.VALID:
            row = self._decision_row(include_undecided=True)
        elif suggestion.state is SuggestionState.UNDECIDED:
            row = self._decision_row(include_undecided=False)
        else:
            return
        self.add_item(row)

    def _decision_row(self, *, include_undecided: bool) -> ui.ActionRow:
        buttons = [
            _button(
                label="Aceptar",
                custom_id=f"rumi:suggestions:{self.code}:accept",
                handler=self._accept,
                style=discord.ButtonStyle.success,
            ),
            _button(
                label="Rechazar",
                custom_id=f"rumi:suggestions:{self.code}:reject",
                handler=self._reject,
                style=discord.ButtonStyle.danger,
            ),
        ]
        if include_undecided:
            buttons.append(
                _button(
                    label="Sin decisión final",
                    custom_id=f"rumi:suggestions:{self.code}:undecided",
                    handler=self._undecided,
                )
            )
        return ui.ActionRow(*buttons)

    async def _valid(self, interaction: discord.Interaction) -> None:
        await self.cog.validate_suggestion(interaction, self.code)

    async def _invalid(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(InvalidSuggestionModal(self.cog, self.code))

    async def _duplicate(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(DuplicateSuggestionModal(self.cog, self.code))

    async def _accept(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(
            DecisionModal(self.cog, self.code, SuggestionState.ACCEPTED)
        )

    async def _reject(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(
            DecisionModal(self.cog, self.code, SuggestionState.REJECTED)
        )

    async def _undecided(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(
            DecisionModal(self.cog, self.code, SuggestionState.UNDECIDED)
        )


class SuggestionPublicView(ui.LayoutView):
    def __init__(self, cog: SuggestionCog, suggestion: Suggestion) -> None:
        super().__init__(timeout=None)
        self.cog = cog
        self.code = suggestion.code
        report_button = _button(
            label="Reportar sugerencia",
            custom_id=f"rumi:suggestions:{self.code}:report",
            handler=self._report,
            style=discord.ButtonStyle.danger,
        )
        header_code, header = _header_items(cog, suggestion)
        self.add_item(
            ui.Container(
                header_code,
                header,
                ui.Separator(spacing=discord.SeparatorSpacing.large),
                ui.TextDisplay(quote(suggestion.description, limit=2200)),
                ui.Separator(spacing=discord.SeparatorSpacing.large),
                ui.Section(
                    ui.TextDisplay(
                        "-# Los resultados se harán públicos cuando la sugerencia sea marcada "
                        "como aceptada o rechazada. Si consideras que esta sugerencia viola "
                        "nuestras reglas puedes usar el botón de reportar."
                    ),
                    accessory=report_button,
                ),
                accent_colour=discord.Colour(BRAND),
            )
        )
        self.add_item(
            ui.ActionRow(
                _button(
                    label="Sí",
                    custom_id=f"rumi:suggestions:{self.code}:vote:yes",
                    handler=self._yes,
                    style=discord.ButtonStyle.secondary,
                ),
                _button(
                    label="No",
                    custom_id=f"rumi:suggestions:{self.code}:vote:no",
                    handler=self._no,
                    style=discord.ButtonStyle.secondary,
                ),
            )
        )

    async def _report(self, interaction: discord.Interaction) -> None:
        await self.cog.report_suggestion(interaction, self.code)

    async def _yes(self, interaction: discord.Interaction) -> None:
        await self.cog.vote(interaction, self.code, VoteChoice.YES)

    async def _no(self, interaction: discord.Interaction) -> None:
        await self.cog.vote(interaction, self.code, VoteChoice.NO)


def final_public_view(
    cog: SuggestionCog,
    suggestion: Suggestion,
    chart: bytes,
    yes_votes: int,
    no_votes: int,
) -> tuple[ui.LayoutView, discord.File]:
    file = discord.File(BytesIO(chart), filename=f"votos-{suggestion.code}.png")
    view = ui.LayoutView(timeout=None)
    response = suggestion.staff_response or "Sin respuesta registrada"
    staff = suggestion.staff_display_name or "Equipo de RUMI"
    header_code, header = _header_items(cog, suggestion)
    gallery = ui.MediaGallery()
    gallery.add_item(
        media=file,
        description=f"Votación de {suggestion.code}: Sí {yes_votes} · No {no_votes}",
    )
    yes_share, no_share = vote_shares(yes_votes, no_votes)
    result = (
        f"**Estado:** {_state_label(suggestion.state)}\n"
        f"**Respuesta del staff:**\n{quote(response, limit=1200)}\n"
        f"**Respondida por:** {staff}\n"
        f"**Votos:** Sí: `{yes_votes}` ({yes_share}%) | No: `{no_votes}` ({no_share}%)"
    )
    view.add_item(
        ui.Container(
            header_code,
            header,
            ui.Separator(spacing=discord.SeparatorSpacing.large),
            ui.TextDisplay(quote(suggestion.description, limit=1200)),
            ui.Separator(spacing=discord.SeparatorSpacing.large),
            ui.TextDisplay(result),
            gallery,
            accent_colour=discord.Colour(_state_accent(suggestion.state)),
        )
    )
    return view, file
