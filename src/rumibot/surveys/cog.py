from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import discord
from discord import app_commands
from discord.ext import commands, tasks

from rumibot.common import DANGER, SUCCESS, send_notice, staff_only
from rumibot.config import Settings
from rumibot.database import Database
from rumibot.surveys.chart import render_donut, render_participation
from rumibot.surveys.models import Survey, SurveyField, SurveyMode, SurveyOption, SurveyState
from rumibot.surveys.repository import SurveyRepository
from rumibot.surveys.views import (
    ConfigureSurveyView,
    OpenResponseModal,
    SurveyControlView,
    SurveyCreateModal,
    SurveyFieldsModal,
    SurveyOptionsModal,
    SurveyPublicView,
    response_view,
    result_view,
)

log = logging.getLogger(__name__)


@dataclass(slots=True)
class PendingSurvey:
    author_id: int
    author_name: str
    question: str
    public_name: str
    mode: SurveyMode
    closes_at: str | None


class SurveyCog(commands.GroupCog, group_name="encuesta", group_description="Gestiona encuestas"):
    def __init__(self, settings: Settings, database: Database) -> None:
        self.settings = settings
        self.repository = SurveyRepository(database)
        self.bot: commands.Bot
        self.pending: dict[int, PendingSurvey] = {}

    async def register_views(self, bot: commands.Bot) -> None:
        self.bot = bot
        for survey in await self.repository.active():
            options = await self.repository.options(survey.id)
            fields = await self.repository.fields(survey.id)
            if survey.message_id:
                bot.add_view(
                    SurveyPublicView(self, survey, options, fields), message_id=survey.message_id
                )
            if survey.control_message_id:
                bot.add_view(await self._control_view(survey), message_id=survey.control_message_id)

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if not self.expire_surveys.is_running():
            self.expire_surveys.start()

    def cog_unload(self) -> None:
        self.expire_surveys.cancel()

    @app_commands.command(name="crear", description="Crea una encuesta nueva.")
    @app_commands.guild_only()
    @staff_only()
    async def create(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(SurveyCreateModal(self))

    @app_commands.command(name="cerrar", description="Cierra una encuesta abierta.")
    @app_commands.guild_only()
    @staff_only()
    async def close(self, interaction: discord.Interaction, codigo: str) -> None:
        await self.close_survey(interaction, codigo)

    @app_commands.command(name="cancelar", description="Cancela una encuesta publicada.")
    @app_commands.guild_only()
    @staff_only()
    async def cancel(self, interaction: discord.Interaction, codigo: str) -> None:
        survey = await self.repository.get_by_code(codigo)
        if survey is None or survey.state is not SurveyState.OPEN:
            await send_notice(interaction, "La encuesta no está abierta.", accent=DANGER)
            return
        if not await self.repository.cancel(codigo):
            await send_notice(interaction, "La encuesta ya no está abierta.", accent=DANGER)
            return
        message = await self._fetch_message(survey.message_channel_id, survey.message_id)
        if message is not None:
            try:
                await message.delete()
            except discord.HTTPException:
                log.warning("No se pudo borrar el mensaje de %s", survey.code)
        await send_notice(
            interaction, f"La encuesta **{survey.code}** ha sido cancelada.", accent=SUCCESS
        )

    async def prepare_survey(
        self,
        interaction: discord.Interaction,
        *,
        question: str,
        identity: str,
        mode: SurveyMode,
        duration: str,
    ) -> None:
        if not question:
            await send_notice(interaction, "La pregunta no puede estar vacía.", accent=DANGER)
            return
        duration_map = {
            "1h": timedelta(hours=1),
            "6h": timedelta(hours=6),
            "12h": timedelta(hours=12),
            "24h": timedelta(days=1),
            "3d": timedelta(days=3),
            "1w": timedelta(weeks=1),
        }
        closes_at = None
        if duration != "none":
            closes_at = (datetime.now(UTC).replace(tzinfo=None) + duration_map[duration]).isoformat(
                sep=" "
            )
        self.pending[interaction.user.id] = PendingSurvey(
            interaction.user.id,
            interaction.user.display_name,
            question,
            "Equipo de RUMI" if identity == "team" else interaction.user.display_name,
            mode,
            closes_at,
        )
        await interaction.response.send_message(
            view=ConfigureSurveyView(self, interaction.user.id), ephemeral=True
        )

    async def open_configuration(self, interaction: discord.Interaction) -> None:
        pending = self.pending.get(interaction.user.id)
        if pending is None:
            await send_notice(interaction, "La configuración ya no está disponible.", accent=DANGER)
            return
        modal = (
            SurveyOptionsModal(self)
            if pending.mode is SurveyMode.CHOICES
            else SurveyFieldsModal(self)
        )
        await interaction.response.send_modal(modal)

    async def finish_survey(
        self, interaction: discord.Interaction, options: tuple[str, ...], fields: tuple[str, ...]
    ) -> None:
        pending = self.pending.pop(interaction.user.id, None)
        if pending is None:
            await send_notice(
                interaction, "Esta encuesta ya fue publicada o expiró.", accent=DANGER
            )
            return
        if pending.mode is SurveyMode.CHOICES and not 2 <= len(options) <= 5:
            await send_notice(interaction, "Debes indicar entre 2 y 5 alternativas.", accent=DANGER)
            return
        if pending.mode is SurveyMode.OPEN and not 1 <= len(fields) <= 5:
            await send_notice(interaction, "Debes indicar entre 1 y 5 campos.", accent=DANGER)
            return
        public_channel = await self._configured_channel(self.settings.channels.survey_public)
        control_channel = await self._configured_channel(self.settings.channels.survey_control)
        if public_channel is None or control_channel is None or interaction.guild is None:
            await send_notice(
                interaction, "Los canales de encuestas no están configurados.", accent=DANGER
            )
            return
        audience_size = sum(
            1 for member in getattr(public_channel, "members", ()) if not member.bot
        )
        survey = await self.repository.create(
            author_id=pending.author_id,
            author_name=pending.author_name,
            public_name=pending.public_name,
            question=pending.question,
            mode=pending.mode,
            closes_at=pending.closes_at,
            audience_size=audience_size,
            options=options,
            fields=fields,
        )
        option_models = await self.repository.options(survey.id)
        field_models = await self.repository.fields(survey.id)
        public_message = await public_channel.send(
            view=SurveyPublicView(self, survey, option_models, field_models)
        )
        control_message = await control_channel.send(
            view=await self._control_view(survey, option_models, field_models)
        )
        thread_id = None
        thread_error = False
        if pending.mode is SurveyMode.OPEN:
            try:
                thread = await control_message.create_thread(
                    name=f"Respuestas {survey.code}", auto_archive_duration=4320
                )
                thread_id = thread.id
            except discord.HTTPException:
                thread_error = True
                log.exception("No se pudo crear el hilo de respuestas de %s", survey.code)
        await self.repository.set_messages(
            survey.code,
            message_channel_id=public_channel.id,
            message_id=public_message.id,
            control_channel_id=control_channel.id,
            control_message_id=control_message.id,
            response_thread_id=thread_id,
        )
        if thread_id:
            survey = await self._required(survey.code)
            await control_message.edit(view=await self._control_view(survey))
        await send_notice(
            interaction,
            (
                f"La encuesta **{survey.code}** ha sido publicada. "
                "No se pudo crear el hilo de respuestas."
                if thread_error
                else f"La encuesta **{survey.code}** ha sido publicada."
            ),
            accent=DANGER if thread_error else SUCCESS,
        )

    async def vote(self, interaction: discord.Interaction, code: str, option_id: int) -> None:
        survey = await self.repository.get_by_code(code)
        if (
            survey is None
            or survey.state is not SurveyState.OPEN
            or survey.mode is not SurveyMode.CHOICES
        ):
            await send_notice(interaction, "Esta encuesta ya no admite votos.", accent=DANGER)
            return
        if not self.settings.surveys.allow_vote_change and await self.repository.has_vote(
            survey.id, interaction.user.id
        ):
            await send_notice(interaction, "Ya has respondido esta encuesta.", accent=DANGER)
            return
        if not await self.repository.vote(code, interaction.user.id, option_id):
            await send_notice(interaction, "No se pudo registrar el voto.", accent=DANGER)
            return
        await self._refresh_control(await self._required(code))
        await send_notice(interaction, "Tu voto se ha registrado o actualizado.", accent=SUCCESS)

    async def open_response(self, interaction: discord.Interaction, code: str) -> None:
        survey = await self._required(code)
        if survey.state is not SurveyState.OPEN:
            await send_notice(interaction, "Esta encuesta ya está cerrada.", accent=DANGER)
            return
        fields = await self.repository.fields(survey.id)
        previous = await self.repository.response(survey.id, interaction.user.id)
        values = ["" for _ in fields]
        if previous:
            for index, value in previous.answers:
                if index < len(values):
                    values[index] = value
        await interaction.response.send_modal(
            OpenResponseModal(self, survey.code, fields, tuple(values))
        )

    async def submit_open_response(
        self, interaction: discord.Interaction, code: str, answers: tuple[str, ...]
    ) -> None:
        survey = await self._required(code)
        if survey.state is not SurveyState.OPEN:
            await send_notice(interaction, "Esta encuesta ya está cerrada.", accent=DANGER)
            return
        if not answers or any(not answer for answer in answers):
            await send_notice(interaction, "Debes completar todos los campos.", accent=DANGER)
            return
        previous = await self.repository.response(survey.id, interaction.user.id)
        if previous and not self.settings.surveys.allow_vote_change:
            await send_notice(interaction, "Ya has respondido esta encuesta.", accent=DANGER)
            return
        response = await self.repository.save_answers(
            survey.code, interaction.user.id, interaction.user.display_name, answers
        )
        if response is None:
            await send_notice(interaction, "Esta encuesta ya está cerrada.", accent=DANGER)
            return
        fields = await self.repository.fields(survey.id)
        thread = await self._configured_channel(survey.response_thread_id)
        if thread is None:
            log.error("La encuesta %s no tiene un hilo de respuestas disponible", survey.code)
            await send_notice(
                interaction,
                "La respuesta se guardó, pero no se pudo publicar en el hilo de staff.",
                accent=DANGER,
            )
            return
        view = response_view(interaction.user.id, fields, answers)
        try:
            if previous and previous.thread_message_id:
                message = await thread.fetch_message(previous.thread_message_id)
                await message.edit(view=view)
                await self.repository.set_thread_message(
                    survey.id, interaction.user.id, previous.thread_message_id
                )
            else:
                message = await thread.send(view=view)
                await self.repository.set_thread_message(survey.id, interaction.user.id, message.id)
        except discord.HTTPException:
            log.exception("No se pudo publicar la respuesta abierta de %s", survey.code)
            await send_notice(
                interaction,
                "La respuesta se guardó, pero no se pudo publicar en el hilo de staff.",
                accent=DANGER,
            )
            return
        await self._refresh_control(survey)
        await send_notice(
            interaction, "Tu respuesta se ha registrado o actualizado.", accent=SUCCESS
        )

    async def close_survey(self, interaction: discord.Interaction, code: str) -> None:
        survey = await self.repository.get_by_code(code)
        if survey is None or not await self.repository.close(
            code, closed_by_id=interaction.user.id, closed_by_name=interaction.user.display_name
        ):
            await send_notice(interaction, "La encuesta ya no está abierta.", accent=DANGER)
            return
        await self._publish_result(await self._required(code))
        await send_notice(
            interaction, f"La encuesta **{code.upper()}** se ha cerrado.", accent=SUCCESS
        )

    @tasks.loop(seconds=30)
    async def expire_surveys(self) -> None:
        now = datetime.now(UTC).replace(tzinfo=None).isoformat(sep=" ")
        for survey in await self.repository.expired(now):
            if await self.repository.close(
                survey.code, closed_by_id=None, closed_by_name="Temporizador"
            ):
                await self._publish_result(await self._required(survey.code))

    @expire_surveys.before_loop
    async def before_expire_surveys(self) -> None:
        await self.bot.wait_until_ready()

    async def _publish_result(self, survey: Survey) -> None:
        if survey.mode is SurveyMode.OPEN and survey.message_channel_id:
            public_channel = await self._configured_channel(survey.message_channel_id)
            if public_channel is not None:
                audience_size = sum(
                    1 for member in getattr(public_channel, "members", ()) if not member.bot
                )
                await self.repository.set_audience_size(survey.id, audience_size)
                survey = await self._required(survey.code)
        options = await self.repository.options(survey.id)
        fields = await self.repository.fields(survey.id)
        if survey.mode is SurveyMode.CHOICES:
            count_map = dict(await self.repository.vote_counts(survey.id))
            counts = tuple(count_map.get(option.option_id, 0) for option in options)
            chart = await asyncio.to_thread(render_donut, counts)
            participation = sum(counts)
        else:
            participation = await self.repository.participation(survey.id)
            counts = ()
            chart = await asyncio.to_thread(
                render_participation, participation, survey.audience_size or 0
            )
        message = await self._fetch_message(survey.message_channel_id, survey.message_id)
        if message is not None:
            view, file = result_view(survey, options, counts, fields, participation, chart)
            await message.edit(view=view, attachments=[file])
        await self._refresh_control(survey, closed=True)

    async def _control_view(
        self,
        survey: Survey,
        options: tuple[SurveyOption, ...] | None = None,
        fields: tuple[SurveyField, ...] | None = None,
        *,
        closed: bool = False,
    ) -> SurveyControlView:
        options = options or await self.repository.options(survey.id)
        fields = fields or await self.repository.fields(survey.id)
        counts_by_id = dict(await self.repository.vote_counts(survey.id))
        counts = tuple(counts_by_id.get(option.option_id, 0) for option in options)
        return SurveyControlView(
            self,
            survey,
            options,
            fields,
            counts,
            await self.repository.participation(survey.id),
            closed=closed or survey.state is not SurveyState.OPEN,
        )

    async def _refresh_control(self, survey: Survey, *, closed: bool = False) -> None:
        if not survey.control_channel_id or not survey.control_message_id:
            return
        message = await self._fetch_message(survey.control_channel_id, survey.control_message_id)
        if message is not None:
            await message.edit(view=await self._control_view(survey, closed=closed))

    async def _fetch_message(self, channel_id: int | None, message_id: int | None):
        if not channel_id or not message_id:
            return None
        channel = await self._configured_channel(channel_id)
        if channel is None or not hasattr(channel, "fetch_message"):
            return None
        try:
            return await channel.fetch_message(message_id)
        except discord.HTTPException:
            return None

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

    async def _required(self, code: str) -> Survey:
        survey = await self.repository.get_by_code(code)
        if survey is None:
            raise RuntimeError(f"No existe la encuesta {code}")
        return survey
