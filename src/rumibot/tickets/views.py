from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, ClassVar

import discord
from discord import ui

from rumibot.common import BRAND, clip, quote
from rumibot.tickets.forms import fields_for
from rumibot.tickets.models import Ticket, TicketAnswer, TicketCategory, TicketState

if TYPE_CHECKING:
    from rumibot.tickets.cog import TicketCog

ButtonHandler = Callable[[discord.Interaction], Awaitable[None]]


class CallbackButton(ui.Button):
    def __init__(self, *, handler: ButtonHandler, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._handler = handler

    async def callback(self, interaction: discord.Interaction) -> None:
        await self._handler(interaction)


def _button(
    label: str,
    custom_id: str,
    handler: ButtonHandler,
    *,
    style: discord.ButtonStyle = discord.ButtonStyle.secondary,
    disabled: bool = False,
) -> CallbackButton:
    return CallbackButton(
        label=label, custom_id=custom_id, style=style, disabled=disabled, handler=handler
    )


class TicketPanelView(ui.LayoutView):
    def __init__(self, cog: TicketCog, *, include_image: bool = False) -> None:
        super().__init__(timeout=None)
        if include_image:
            gallery = ui.MediaGallery()
            gallery.add_item(media="attachment://tickets.png", description="Tickets RUMI")
            self.add_item(gallery)
        configured = dict(cog.category_settings())

        def category_button(category: TicketCategory, *, disabled: bool = False) -> CallbackButton:
            return _button(
                configured[category].label,
                f"rumi:tickets:new:{category.value}",
                lambda interaction, category=category: cog.open_ticket_modal(interaction, category),
                disabled=disabled,
            )

        sections: list[ui.Item] = [
            ui.TextDisplay("Panel de tickets RUMI Network"),
            ui.Separator(),
            ui.TextDisplay(
                "Aquí puedes crear canales privados donde podrás conversar con los miembros "
                "del staff y recibir asistencia personalizada.\n\n"
                "> Para crear un ticket, simplemente haz clic en el botón del tipo de ayuda "
                "que necesites.\n### Soporte General\n"
                "¿Tienes dudas o tu problema no encaja en el resto de categorías? "
                "¡Este es tu lugar!"
            ),
        ]
        if configured[TicketCategory.SUPPORT].enabled:
            sections.append(ui.ActionRow(category_button(TicketCategory.SUPPORT)))
        report_buttons = [
            category_button(category)
            for category in (TicketCategory.PLAYER_REPORT, TicketCategory.BUG_REPORT)
            if configured[category].enabled
        ]
        if report_buttons:
            sections.extend(
                (
                    ui.TextDisplay(
                        "### Reportes\nUtiliza esta opción si deseas reportar a usuarios "
                        "que infrinjan las reglas, o para informar sobre errores y bugs "
                        "presentes en nuestros sistemas."
                    ),
                    ui.ActionRow(*report_buttons),
                )
            )
        if configured[TicketCategory.PURCHASES].enabled:
            sections.extend(
                (
                    ui.TextDisplay(
                        "### Compras\nAbre este ticket para resolver cualquier duda o "
                        "problema relacionado con tus compras en la network."
                    ),
                    ui.ActionRow(category_button(TicketCategory.PURCHASES)),
                )
            )
        staff_enabled = (
            configured[TicketCategory.STAFF_APPLICATION].enabled
            and cog.settings.tickets.staff_application_enabled
        )
        sections.extend(
            (
                ui.TextDisplay(
                    "### Postulación a Staff\nOcasionalmente, RUMI Network abrirá sus "
                    "postulaciones. Este es el lugar donde podrás enviar tu solicitud "
                    "si deseas unirte a nuestro equipo."
                ),
                ui.ActionRow(
                    category_button(TicketCategory.STAFF_APPLICATION, disabled=not staff_enabled)
                ),
            )
        )
        self.add_item(ui.Container(*sections, accent_colour=discord.Colour(BRAND)))


class TicketFormModal(ui.Modal, title="Nuevo ticket"):
    def __init__(self, cog: TicketCog, category: TicketCategory) -> None:
        super().__init__(timeout=300)
        self.cog = cog
        self.category = category
        self.inputs: list[ui.TextInput] = []
        for index, field in enumerate(fields_for(category)):
            text_input = ui.TextInput(
                label=field.prompt,
                custom_id=f"rumi:tickets:field:{index}",
                style=discord.TextStyle.short if field.short else discord.TextStyle.paragraph,
                required=field.required,
                max_length=1000,
            )
            self.inputs.append(text_input)
            self.add_item(text_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        await self.cog.create_ticket(
            interaction,
            self.category,
            tuple(input_.value.strip() for input_ in self.inputs),
        )


class TicketActionModal(ui.Modal):
    TITLES: ClassVar[dict[str, str]] = {
        "close": "Cerrar ticket",
        "sanction": "Registrar sanción",
        "approve": "Aprobar ticket",
        "reject": "Rechazar ticket",
        "purchase": "Anotar compra",
    }

    def __init__(self, cog: TicketCog, code: str, action: str) -> None:
        super().__init__(title=self.TITLES[action], timeout=300)
        self.cog = cog
        self.code = code
        self.action = action
        self.detail = ui.TextInput(
            label={
                "close": "Motivo de cierre (opcional)",
                "sanction": "Detalle de la sanción",
                "approve": "Motivo de aprobación",
                "reject": "Motivo del rechazo",
                "purchase": "Nota de asistencia (opcional)",
            }[action],
            custom_id=f"rumi:tickets:action:{action}",
            style=discord.TextStyle.paragraph,
            required=action not in {"close", "purchase"},
            max_length=1500,
        )
        self.add_item(self.detail)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        await self.cog.perform_action(
            interaction, self.code, self.action, self.detail.value.strip()
        )


def control_view(
    cog: TicketCog, ticket: Ticket, answers: tuple[TicketAnswer, ...]
) -> ui.LayoutView:
    view = ui.LayoutView(timeout=None)
    label = dict(cog.category_settings())[ticket.category].label
    created_at = _timestamp(ticket.created_at)
    opened = f"<t:{created_at}:F>" if created_at else ticket.created_at
    answer_lines = "\n".join(f"**{answer.prompt}:** {clip(answer.body, 500)}" for answer in answers)
    state_lines = [
        f"**Estado:** {'Abierto' if ticket.state is TicketState.OPEN else 'Cerrado'}",
        f"**Reclamado por:** {ticket.claimed_by_name or 'Sin reclamar'}",
    ]
    if ticket.decision:
        state_lines.append(
            f"**Decisión:** {ticket.decision} · {ticket.decision_reason or 'Sin motivo'}"
        )
    if ticket.sanction_detail:
        state_lines.append(f"**Sanción:** {ticket.sanction_detail}")
    if ticket.purchase_note:
        state_lines.append(f"**Compra atendida:** {ticket.purchase_note or 'Sí'}")
    lines = [
        f"-# {ticket.code} · {label}",
        (
            f"**Solicitante:** <@{ticket.opener_id}> ({ticket.opener_name})\n"
            f"**Abierto:** {opened}\n\n> ## {label}"
        ),
    ]
    body = ui.Container(
        ui.TextDisplay(lines[0]),
        ui.TextDisplay(lines[1]),
        ui.Separator(spacing=discord.SeparatorSpacing.large),
        ui.TextDisplay(quote(answer_lines, limit=2200)),
        ui.Separator(spacing=discord.SeparatorSpacing.large),
        ui.TextDisplay("\n".join(state_lines)),
        accent_colour=discord.Colour(BRAND),
    )
    view.add_item(body)
    if ticket.state is TicketState.OPEN:
        buttons = [
            _button(
                "Reclamar",
                f"rumi:tickets:claim:{ticket.code}",
                lambda interaction: cog.claim_ticket(interaction, ticket.code),
                style=discord.ButtonStyle.primary,
                disabled=ticket.claimed_by_id is not None,
            )
        ]
        if ticket.category is TicketCategory.PLAYER_REPORT:
            buttons.append(
                _button(
                    "Registrar sanción",
                    f"rumi:tickets:sanction:{ticket.code}",
                    lambda interaction: cog.open_action_modal(interaction, ticket.code, "sanction"),
                )
            )
        elif ticket.category is TicketCategory.STAFF_APPLICATION:
            buttons.extend(
                (
                    _button(
                        "Aprobar",
                        f"rumi:tickets:approve:{ticket.code}",
                        lambda interaction: cog.open_action_modal(
                            interaction, ticket.code, "approve"
                        ),
                        style=discord.ButtonStyle.success,
                    ),
                    _button(
                        "Rechazar",
                        f"rumi:tickets:reject:{ticket.code}",
                        lambda interaction: cog.open_action_modal(
                            interaction, ticket.code, "reject"
                        ),
                        style=discord.ButtonStyle.danger,
                    ),
                )
            )
        elif ticket.category is TicketCategory.PURCHASES:
            buttons.append(
                _button(
                    "Asistencia verificada",
                    f"rumi:tickets:purchase:{ticket.code}",
                    lambda interaction: cog.open_action_modal(interaction, ticket.code, "purchase"),
                    style=discord.ButtonStyle.success,
                )
            )
        buttons.append(
            _button(
                "Cerrar con transcript",
                f"rumi:tickets:close:{ticket.code}",
                lambda interaction: cog.open_action_modal(interaction, ticket.code, "close"),
                style=discord.ButtonStyle.danger,
            )
        )
        for start in range(0, len(buttons), 5):
            view.add_item(ui.ActionRow(*buttons[start : start + 5]))
    else:
        view.add_item(
            ui.ActionRow(
                _button(
                    "Ticket cerrado",
                    f"rumi:tickets:closed:{ticket.code}",
                    lambda interaction: cog.closed_notice(interaction),
                    disabled=True,
                )
            )
        )
    return view


def log_view(
    cog: TicketCog,
    ticket: Ticket,
    answers: tuple[TicketAnswer, ...],
    file: discord.File,
) -> ui.LayoutView:
    label = dict(cog.category_settings())[ticket.category].label
    closed_at = _timestamp(ticket.closed_at)
    closed = f"<t:{closed_at}:F>" if closed_at else ticket.closed_at or "Ahora"
    answer_lines = "\n".join(f"**{answer.prompt}:** {clip(answer.body, 500)}" for answer in answers)
    view = ui.LayoutView(timeout=None)
    view.add_item(
        ui.Container(
            ui.TextDisplay(f"-# {ticket.code} · Transcript"),
            ui.TextDisplay(
                f"**Categoría:** {label}\n"
                f"**Solicitante:** <@{ticket.opener_id}> ({ticket.opener_name})\n"
                f"**Reclamado por:** {ticket.claimed_by_name or 'Sin reclamar'}\n"
                f"**Cerrado por:** {ticket.closed_by_name or 'Equipo de RUMI'} · {closed}\n"
                f"**Motivo:** {ticket.close_reason or 'Sin motivo'}"
            ),
            ui.Separator(spacing=discord.SeparatorSpacing.large),
            ui.TextDisplay(quote(answer_lines, limit=2200)),
            ui.Separator(spacing=discord.SeparatorSpacing.large),
            ui.TextDisplay("-# El historial completo está en el archivo adjunto."),
            accent_colour=discord.Colour(BRAND),
        )
    )
    view.add_item(ui.File(file))
    return view


def _timestamp(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(discord.utils.parse_time(value).timestamp())
    except AttributeError, TypeError, ValueError:
        return None
