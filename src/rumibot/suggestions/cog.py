from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

import discord
from discord import app_commands
from discord.ext import commands

from rumibot.assets import panel_image
from rumibot.common import BRAND, DANGER, SUCCESS, send_notice, staff_only
from rumibot.config import Settings
from rumibot.database import Database
from rumibot.suggestions.chart import render_vote_chart
from rumibot.suggestions.dm import send_validation_dm
from rumibot.suggestions.models import Suggestion, SuggestionState, VoteChoice
from rumibot.suggestions.repository import SuggestionRepository
from rumibot.suggestions.views import (
    SuggestionAdminView,
    SuggestionPanelView,
    SuggestionPublicView,
    SuggestionSubmitModal,
    final_public_view,
)

log = logging.getLogger(__name__)


class SuggestionCog(
    commands.GroupCog,
    group_name="sugerir",
    group_description="Gestiona las sugerencias de la comunidad",
):
    def __init__(self, settings: Settings, database: Database) -> None:
        self.settings = settings
        self.repository = SuggestionRepository(database)
        self.bot: commands.Bot

    async def register_views(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.bot.add_view(SuggestionPanelView(self))
        for suggestion in await self.repository.active_suggestions():
            if suggestion.log_message_id:
                self.bot.add_view(
                    await self._admin_view(suggestion), message_id=suggestion.log_message_id
                )
            if suggestion.public_message_id:
                self.bot.add_view(
                    SuggestionPublicView(self, suggestion), message_id=suggestion.public_message_id
                )

    @app_commands.command(name="panel", description="Publica o repone el panel de sugerencias.")
    @app_commands.guild_only()
    @staff_only()
    async def panel(self, interaction: discord.Interaction) -> None:
        channel = await self._configured_channel(self.settings.channels.suggestion_panel)
        if channel is None:
            await send_notice(
                interaction,
                "El canal del panel de sugerencias no está configurado.",
                accent=DANGER,
            )
            return
        message = await channel.send(view=SuggestionPanelView(self), file=panel_image())
        await self.repository.set_panel("suggestions", channel.id, message.id)
        await send_notice(
            interaction,
            f"Panel de sugerencias publicado en {channel.mention}.",
            accent=SUCCESS,
        )

    async def open_suggestion_modal(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(SuggestionSubmitModal(self))

    async def submit_suggestion(
        self,
        interaction: discord.Interaction,
        *,
        anonymous: bool,
        notify_validation: bool,
        title: str,
        description: str,
    ) -> None:
        channel = await self._configured_channel(self.settings.channels.suggestion_review)
        if channel is None:
            await send_notice(
                interaction,
                "El canal privado de revisión no está configurado.",
                accent=DANGER,
            )
            return

        suggestion = await self.repository.create(
            author_id=interaction.user.id,
            author_name=interaction.user.display_name,
            anonymous=anonymous,
            notify_validation=notify_validation,
            title=title,
            description=description,
        )
        message = await channel.send(view=await self._admin_view(suggestion))
        await self.repository.set_messages(
            code=suggestion.code,
            log_channel_id=channel.id,
            log_message_id=message.id,
        )
        await send_notice(
            interaction,
            f"Tu sugerencia **{suggestion.code}** ha sido enviada para revisión.",
            accent=SUCCESS,
        )

    async def validate_suggestion(self, interaction: discord.Interaction, code: str) -> None:
        changed = await self.repository.transition(
            code=code,
            expected=SuggestionState.PENDING,
            state=SuggestionState.VALID,
            staff_id=interaction.user.id,
            staff_display_name=interaction.user.display_name,
        )
        if not changed:
            await send_notice(
                interaction,
                "La sugerencia ya no está pendiente de validación.",
                accent=DANGER,
            )
            return

        suggestion = await self._required_suggestion(code)
        public_channel = await self._configured_channel(self.settings.channels.suggestion_public)
        if public_channel is None:
            await send_notice(
                interaction,
                "La sugerencia se validó, pero el canal público no está configurado.",
                accent=DANGER,
            )
            return

        public_message = await public_channel.send(view=SuggestionPublicView(self, suggestion))
        await self.repository.set_messages(
            code=code,
            public_channel_id=public_channel.id,
            public_message_id=public_message.id,
        )
        await self._notify_validation(suggestion)
        updated = await self._required_suggestion(code)
        await interaction.response.edit_message(view=await self._admin_view(updated))

    async def invalidate_suggestion(
        self, interaction: discord.Interaction, code: str, reason: str
    ) -> None:
        await self._finish_validation(interaction, code, SuggestionState.INVALID, reason=reason)

    async def duplicate_suggestion(
        self, interaction: discord.Interaction, code: str, reference: str, reason: str
    ) -> None:
        if reference == code or await self.repository.get_by_code(reference) is None:
            await send_notice(
                interaction,
                "El código original no existe o coincide con la sugerencia actual.",
                accent=DANGER,
            )
            return
        await self._finish_validation(
            interaction,
            code,
            SuggestionState.DUPLICATE,
            reason=reason,
            duplicate_code=reference,
        )

    async def _finish_validation(
        self,
        interaction: discord.Interaction,
        code: str,
        state: SuggestionState,
        *,
        reason: str,
        duplicate_code: str | None = None,
    ) -> None:
        changed = await self.repository.transition(
            code=code,
            expected=SuggestionState.PENDING,
            state=state,
            staff_id=interaction.user.id,
            staff_display_name=interaction.user.display_name,
            reason=reason,
            duplicate_code=duplicate_code,
        )
        if not changed:
            await send_notice(
                interaction,
                "La sugerencia ya no está pendiente de validación.",
                accent=DANGER,
            )
            return
        suggestion = await self._required_suggestion(code)
        await self._notify_validation(suggestion)
        await interaction.response.edit_message(view=await self._admin_view(suggestion))

    async def decide_suggestion(
        self,
        interaction: discord.Interaction,
        code: str,
        state: SuggestionState,
        response: str,
        display_name: str,
    ) -> None:
        expected = (SuggestionState.VALID, SuggestionState.UNDECIDED)
        changed = await self.repository.transition(
            code=code,
            expected=expected,
            state=state,
            staff_id=interaction.user.id,
            staff_display_name=display_name,
            reason=response,
            staff_response=response,
        )
        if not changed:
            await send_notice(
                interaction,
                "La sugerencia ya no está disponible para esta decisión.",
                accent=DANGER,
            )
            return

        suggestion = await self._required_suggestion(code)
        if state is SuggestionState.UNDECIDED:
            await interaction.response.edit_message(view=await self._admin_view(suggestion))
            return

        await self._publish_final_result(suggestion)
        await interaction.response.edit_message(view=await self._admin_view(suggestion))

    async def vote(self, interaction: discord.Interaction, code: str, choice: VoteChoice) -> None:
        suggestion = await self.repository.get_by_code(code)
        if suggestion is None or suggestion.state not in {
            SuggestionState.VALID,
            SuggestionState.UNDECIDED,
        }:
            await send_notice(interaction, "Esta sugerencia ya no admite votos.", accent=DANGER)
            return
        added = await self.repository.add_vote(code, interaction.user.id, choice)
        if not added:
            await send_notice(interaction, "Ya has votado en esta sugerencia.", accent=DANGER)
            return
        await self._refresh_admin_message(await self._required_suggestion(code))
        await send_notice(interaction, "Tu voto se ha registrado.", accent=SUCCESS)

    def timestamp(self, suggestion: Suggestion) -> int:
        try:
            created_at = datetime.strptime(suggestion.created_at, "%Y-%m-%d %H:%M:%S").replace(
                tzinfo=UTC
            )
        except ValueError:
            created_at = datetime.now(UTC)
        return int(created_at.timestamp())

    async def _admin_view(self, suggestion: Suggestion) -> SuggestionAdminView:
        yes_votes, no_votes = await self.repository.vote_counts(suggestion.code)
        reports = await self.repository.report_count(suggestion.code)
        return SuggestionAdminView(
            self,
            suggestion,
            yes_votes=yes_votes,
            no_votes=no_votes,
            reports=reports,
        )

    async def report_suggestion(self, interaction: discord.Interaction, code: str) -> None:
        suggestion = await self.repository.get_by_code(code)
        if suggestion is None or suggestion.state not in {
            SuggestionState.VALID,
            SuggestionState.UNDECIDED,
        }:
            await send_notice(interaction, "Esta sugerencia ya no admite reportes.", accent=DANGER)
            return
        added = await self.repository.add_report(code, interaction.user.id)
        if not added:
            await send_notice(interaction, "Ya has reportado esta sugerencia.", accent=BRAND)
            return
        await self._refresh_admin_message(await self._required_suggestion(code))
        await send_notice(interaction, "Gracias por reportar esta sugerencia.", accent=SUCCESS)

    async def _refresh_admin_message(self, suggestion: Suggestion) -> None:
        if not suggestion.log_channel_id or not suggestion.log_message_id:
            return
        message = await self._fetch_message(suggestion.log_channel_id, suggestion.log_message_id)
        if message is None:
            return
        try:
            await message.edit(view=await self._admin_view(suggestion))
        except discord.HTTPException:
            log.warning("No se pudo actualizar la revisión de %s", suggestion.code)

    async def _notify_validation(self, suggestion: Suggestion) -> None:
        if not suggestion.notify_validation:
            return
        try:
            user = self.bot.get_user(suggestion.author_id) or await self.bot.fetch_user(
                suggestion.author_id
            )
            await send_validation_dm(user, suggestion, self.settings.suggestions.dm)
        except discord.HTTPException:
            log.warning("No se pudo obtener el usuario para el DM de %s", suggestion.code)

    async def _publish_final_result(self, suggestion: Suggestion) -> None:
        if not suggestion.public_channel_id or not suggestion.public_message_id:
            log.warning("La sugerencia %s no tiene mensaje publico", suggestion.code)
            return
        message = await self._fetch_message(
            suggestion.public_channel_id, suggestion.public_message_id
        )
        if message is None:
            return
        yes_votes, no_votes = await self.repository.vote_counts(suggestion.code)
        chart = await asyncio.to_thread(render_vote_chart, yes_votes, no_votes)
        view, file = final_public_view(self, suggestion, chart, yes_votes, no_votes)
        await message.edit(view=view, attachments=[file])

    async def _fetch_message(self, channel_id: int, message_id: int) -> discord.Message | None:
        channel = await self._configured_channel(channel_id)
        if channel is None or not hasattr(channel, "fetch_message"):
            return None
        return await channel.fetch_message(message_id)

    async def _configured_channel(self, channel_id: int) -> discord.abc.Messageable | None:
        if not channel_id:
            return None
        channel = self.bot.get_channel(channel_id)
        if channel is not None:
            return channel
        try:
            return await self.bot.fetch_channel(channel_id)
        except discord.HTTPException:
            return None

    async def _required_suggestion(self, code: str) -> Suggestion:
        suggestion = await self.repository.get_by_code(code)
        if suggestion is None:
            raise RuntimeError(f"No existe la sugerencia {code}")
        return suggestion
