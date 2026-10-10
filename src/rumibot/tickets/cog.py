from __future__ import annotations

import logging
from dataclasses import replace
from datetime import UTC, datetime
from io import BytesIO

import discord
from discord import app_commands
from discord.ext import commands

from rumibot.assets import ticket_panel_image
from rumibot.common import DANGER, SUCCESS, clip, notice_view, send_notice, staff_only
from rumibot.config import Settings, TicketCategorySettings
from rumibot.database import Database
from rumibot.tickets.channel import channel_name, channel_overwrites
from rumibot.tickets.forms import fields_for
from rumibot.tickets.models import Ticket, TicketAnswer, TicketCategory, TicketState
from rumibot.tickets.repository import TicketRepository
from rumibot.tickets.transcript import render_transcript
from rumibot.tickets.views import (
    TicketActionModal,
    TicketFormModal,
    TicketPanelView,
    control_view,
    log_view,
)

log = logging.getLogger(__name__)


class TicketCog(commands.GroupCog, group_name="ticket", group_description="Gestiona tickets"):
    def __init__(self, settings: Settings, database: Database) -> None:
        self.settings = settings
        self.repository = TicketRepository(database)
        self.bot: commands.Bot

    def category_settings(self) -> tuple[tuple[TicketCategory, TicketCategorySettings], ...]:
        return (
            (TicketCategory.SUPPORT, self.settings.tickets.support),
            (TicketCategory.PLAYER_REPORT, self.settings.tickets.player_report),
            (TicketCategory.BUG_REPORT, self.settings.tickets.bug_report),
            (TicketCategory.STAFF_APPLICATION, self.settings.tickets.staff_application),
            (TicketCategory.PURCHASES, self.settings.tickets.purchases),
        )

    async def register_views(self, bot: commands.Bot) -> None:
        self.bot = bot
        bot.add_view(TicketPanelView(self, include_image=ticket_panel_image() is not None))
        for ticket in await self.repository.active():
            if ticket.control_message_id:
                bot.add_view(
                    control_view(self, ticket, await self.repository.answers(ticket.id)),
                    message_id=ticket.control_message_id,
                )

    @app_commands.command(name="panel", description="Publica o repone el panel de tickets.")
    @app_commands.guild_only()
    @staff_only()
    async def panel(self, interaction: discord.Interaction) -> None:
        channel = await self._configured_channel(self.settings.channels.ticket_panel)
        if channel is None:
            await send_notice(
                interaction, "El canal del panel de tickets no está configurado.", accent=DANGER
            )
            return
        previous = await self.repository.get_panel()
        if previous and previous[0] == channel.id:
            try:
                previous_message = await channel.fetch_message(previous[1])
                await previous_message.delete()
            except discord.HTTPException:
                log.warning("No se pudo retirar el panel anterior de tickets")
        image = ticket_panel_image()
        message = await channel.send(
            view=TicketPanelView(self, include_image=image is not None),
            **({"file": image} if image else {}),
        )
        await self.repository.set_panel(channel.id, message.id)
        await send_notice(
            interaction, f"Panel de tickets publicado en {channel.mention}.", accent=SUCCESS
        )
        log.info("Panel de tickets publicado: %s", message.id)

    async def open_ticket_modal(
        self, interaction: discord.Interaction, category: TicketCategory
    ) -> None:
        await interaction.response.send_modal(TicketFormModal(self, category))

    async def create_ticket(
        self, interaction: discord.Interaction, category: TicketCategory, values: tuple[str, ...]
    ) -> None:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await send_notice(
                interaction, "Los tickets solo pueden abrirse dentro del servidor.", accent=DANGER
            )
            return
        existing = await self.repository.open_for_user(interaction.user.id)
        if existing:
            channel_text = f"<#{existing.channel_id}>" if existing.channel_id else existing.code
            await send_notice(
                interaction,
                f"Ya tienes abierto el ticket **{existing.code}**: {channel_text}.",
                accent=DANGER,
            )
            return
        category_settings = dict(self.category_settings())[category]
        if not category_settings.enabled or (
            category is TicketCategory.STAFF_APPLICATION
            and not self.settings.tickets.staff_application_enabled
        ):
            await send_notice(
                interaction, "Esta categoría de tickets no está disponible.", accent=DANGER
            )
            return
        fields = fields_for(category)
        if len(values) != len(fields) or any(
            field.required and not value for field, value in zip(fields, values, strict=True)
        ):
            await send_notice(
                interaction, "Debes completar todos los campos obligatorios.", accent=DANGER
            )
            return
        answers = tuple(
            TicketAnswer(index, field.prompt, value)
            for index, (field, value) in enumerate(zip(fields, values, strict=True))
        )
        ticket = await self.repository.create(
            category=category,
            opener_id=interaction.user.id,
            opener_name=interaction.user.display_name,
            answers=answers,
        )
        parent = await self._configured_channel(self.settings.categories.tickets)
        if not isinstance(parent, discord.CategoryChannel):
            await send_notice(
                interaction, "La categoría de tickets no está configurada.", accent=DANGER
            )
            return
        try:
            channel = await interaction.guild.create_text_channel(
                channel_name(ticket),
                category=parent,
                overwrites=channel_overwrites(interaction.guild, interaction.user, self.settings),
                reason=f"Ticket {ticket.code}",
            )
            await self.repository.set_channel(ticket.code, channel.id, 0)
            ticket = await self._required(ticket.code)
            message = await channel.send(view=control_view(self, ticket, answers))
            await self.repository.set_channel(ticket.code, channel.id, message.id)
        except discord.HTTPException:
            log.exception("No se pudo crear el canal del ticket %s", ticket.code)
            await send_notice(interaction, "No se pudo crear el canal del ticket.", accent=DANGER)
            return
        await send_notice(
            interaction,
            f"Tu ticket **{ticket.code}** ha sido creado: {channel.mention}.",
            accent=SUCCESS,
        )

    async def claim_ticket(self, interaction: discord.Interaction, code: str) -> None:
        if not await self._staff(interaction):
            return
        ticket = await self.repository.get_by_code(code)
        if ticket is None or ticket.state is not TicketState.OPEN:
            await send_notice(interaction, "Este ticket ya está cerrado.", accent=DANGER)
            return
        if not await self.repository.claim(
            code, interaction.user.id, interaction.user.display_name
        ):
            await send_notice(interaction, "Este ticket ya ha sido reclamado.", accent=DANGER)
            return
        await self.refresh_control(await self._required(code), interaction)

    async def open_action_modal(
        self, interaction: discord.Interaction, code: str, action: str
    ) -> None:
        if await self._staff(interaction):
            await interaction.response.send_modal(TicketActionModal(self, code, action))

    async def perform_action(
        self, interaction: discord.Interaction, code: str, action: str, detail: str
    ) -> None:
        if not await self._staff(interaction):
            return
        if action == "close":
            await self.close_ticket(interaction, code, detail)
            return
        ticket = await self.repository.get_by_code(code)
        if ticket is None or ticket.state is not TicketState.OPEN:
            await send_notice(interaction, "Este ticket ya está cerrado.", accent=DANGER)
            return
        kwargs = {
            "sanction_detail": detail if action == "sanction" else None,
            "decision": {"approve": "approved", "reject": "rejected"}.get(action),
            "decision_reason": detail if action in {"approve", "reject"} else None,
            "purchase_note": detail if action == "purchase" else None,
        }
        if not await self.repository.set_action(code, **kwargs):
            await send_notice(interaction, "No se pudo registrar la acción.", accent=DANGER)
            return
        await self.refresh_control(await self._required(code), interaction)

    async def close_ticket(self, interaction: discord.Interaction, code: str, reason: str) -> None:
        if not await self._staff(interaction):
            return
        ticket = await self.repository.get_by_code(code)
        if ticket is None or ticket.state is not TicketState.OPEN:
            await send_notice(interaction, "Este ticket ya está cerrado.", accent=DANGER)
            return
        closed = replace(
            ticket,
            state=TicketState.CLOSED,
            close_reason=reason,
            closed_by_name=interaction.user.display_name,
            closed_at=datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
        )
        answers = await self.repository.answers(ticket.id)
        channel = await self._configured_channel(ticket.channel_id)
        document, transcript_error = await self._transcript(closed, answers, channel)
        log_message = await self._publish_log(
            closed, answers, document, interaction, transcript_error
        )
        if (
            document is None or log_message is None
        ) and self.settings.transcripts.delete_ticket_only_after_log_success:
            return
        if log_message is not None:
            await self.repository.set_log_message(code, log_message.id)
        await self._finalise(closed, channel, document is not None, transcript_error, interaction)

    async def _transcript(
        self,
        ticket: Ticket,
        answers: tuple[TicketAnswer, ...],
        channel: discord.TextChannel | None,
    ) -> tuple[str | None, str | None]:
        try:
            if not isinstance(channel, discord.TextChannel):
                raise TypeError("el canal del ticket no está disponible como TextChannel")
            messages = [message async for message in channel.history(limit=None, oldest_first=True)]
            return await render_transcript(
                ticket,
                answers,
                channel,
                messages,
                bot=self.bot,
                timezone=self.settings.bot.timezone,
                embed_attachments=self.settings.transcripts.embed_attachments,
                max_bytes=self.settings.transcripts.max_size_bytes,
            ), None
        except Exception as error:
            reason = f"{type(error).__name__}: {error}".strip()
            log.exception("No se pudo generar el transcript de %s", ticket.code)
            return None, reason

    async def _publish_log(
        self,
        ticket: Ticket,
        answers: tuple[TicketAnswer, ...],
        document: str | None,
        interaction: discord.Interaction,
        transcript_error: str | None,
    ) -> discord.Message | None:
        log_channel = await self._configured_channel(self.settings.channels.ticket_logs)
        if log_channel is None:
            reason = "el canal de logs no está configurado"
            log.error("No se pudo guardar el transcript de %s: %s", ticket.code, reason)
            await self._warn_no_transcript(interaction, reason)
            return None
        if document is None:
            await self._warn_no_transcript(interaction, transcript_error)
            return None
        filename = f"{ticket.code}.html"
        file = discord.File(BytesIO(document.encode("utf-8")), filename=filename)
        log.info(
            "Preparando transcript de %s: %d bytes para el canal %s como %s",
            ticket.code,
            len(document.encode("utf-8")),
            log_channel.id,
            filename,
        )
        try:
            message = await log_channel.send(
                view=log_view(self, ticket, answers, file),
                file=file,
            )
        except discord.HTTPException as error:
            reason = f"{type(error).__name__}: {error}".strip()
            log.exception("No se pudo guardar el transcript de %s", ticket.code)
            await self._warn_no_transcript(interaction, reason)
            return None
        attachment_names = [attachment.filename for attachment in message.attachments]
        file_components = [
            component
            for component in message.components
            if component.type == discord.ComponentType.file
        ]
        file_component_names = [component.name for component in file_components]
        log.info(
            "Transcript de %s publicado como mensaje %s; adjuntos: %s; componentes File: %s",
            ticket.code,
            message.id,
            attachment_names,
            file_component_names,
        )
        if filename not in attachment_names and filename not in file_component_names:
            reason = f"Discord no devolvió el componente File {filename}"
            log.warning("%s para el transcript de %s", reason, ticket.code)
            try:
                await message.delete()
            except discord.HTTPException:
                log.warning("No se pudo borrar el log incompleto de %s", ticket.code)
            await self._warn_no_transcript(interaction, reason)
            return None
        return message

    async def _warn_no_transcript(
        self, interaction: discord.Interaction, reason: str | None
    ) -> None:
        if self.settings.transcripts.delete_ticket_only_after_log_success:
            detail = f"\nMotivo: {clip(reason.replace(chr(10), ' '), 240)}" if reason else ""
            await send_notice(
                interaction,
                "No se pudo guardar el transcript; el ticket sigue abierto para reintentarlo."
                + detail,
                accent=DANGER,
            )

    async def _finalise(
        self,
        closed: Ticket,
        channel: discord.TextChannel | None,
        saved: bool,
        transcript_error: str | None,
        interaction: discord.Interaction,
    ) -> None:
        if not await self.repository.close(
            closed.code,
            staff_id=interaction.user.id,
            staff_name=interaction.user.display_name,
            reason=closed.close_reason or "",
        ):
            await send_notice(interaction, "Este ticket ya está cerrado.", accent=DANGER)
            return
        if channel is not None and closed.control_message_id:
            try:
                await self.refresh_control(closed, None)
            except discord.HTTPException:
                log.warning("No se pudo actualizar el control de %s", closed.code)
        summary = f"El ticket **{closed.code.upper()}** se ha cerrado."
        if not saved:
            summary += "\nNo se ha guardado transcript."
            if transcript_error:
                summary += f"\nMotivo: {clip(transcript_error.replace(chr(10), ' '), 240)}"
        await send_notice(interaction, summary, accent=SUCCESS)
        await self._notify_closed(closed)
        if self.settings.tickets.delete_channel_after_transcript and channel is not None:
            try:
                await channel.delete(reason=f"Transcript guardado de {closed.code}")
            except discord.HTTPException:
                log.warning("No se pudo borrar el canal de %s", closed.code)

    async def _notify_closed(self, ticket: Ticket) -> None:
        try:
            user = self.bot.get_user(ticket.opener_id) or await self.bot.fetch_user(
                ticket.opener_id
            )
            await user.send(
                view=notice_view(
                    f"Tu ticket **{ticket.code}** se ha cerrado.\n"
                    f"Motivo: {ticket.close_reason or 'Sin motivo'}",
                    accent=SUCCESS,
                )
            )
        except discord.HTTPException:
            log.warning("No se pudo enviar el DM de cierre de %s", ticket.code)

    async def closed_notice(self, interaction: discord.Interaction) -> None:
        await send_notice(interaction, "Este ticket está cerrado.", accent=DANGER)

    async def refresh_control(
        self, ticket: Ticket, interaction: discord.Interaction | None
    ) -> None:
        answers = await self.repository.answers(ticket.id)
        view = control_view(self, ticket, answers)
        if interaction is not None and not interaction.response.is_done():
            await interaction.response.edit_message(view=view)
            return
        channel = await self._configured_channel(ticket.channel_id)
        if channel is not None and ticket.control_message_id:
            message = await channel.fetch_message(ticket.control_message_id)
            await message.edit(view=view)

    async def _staff(self, interaction: discord.Interaction) -> bool:
        if isinstance(interaction.user, discord.Member) and any(
            role.id in self.settings.roles.staff for role in interaction.user.roles
        ):
            return True
        await send_notice(interaction, "Solo el staff puede gestionar tickets.", accent=DANGER)
        return False

    async def _configured_channel(self, channel_id: int | None):
        if not channel_id:
            return None
        channel = self.bot.get_channel(channel_id)
        if channel is not None:
            return channel
        try:
            return await self.bot.fetch_channel(channel_id)
        except discord.HTTPException:
            return None

    async def _required(self, code: str) -> Ticket:
        ticket = await self.repository.get_by_code(code)
        if ticket is None:
            raise RuntimeError(f"No existe el ticket {code}")
        return ticket
