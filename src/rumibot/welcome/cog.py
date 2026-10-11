from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from rumibot.assets import welcome_image
from rumibot.common import DANGER, SUCCESS, admin_only, send_notice
from rumibot.config import Settings
from rumibot.database import Database
from rumibot.welcome.repository import WelcomeRepository
from rumibot.welcome.views import join_notice, welcome_view

log = logging.getLogger(__name__)


class WelcomeCog(commands.Cog):
    def __init__(self, settings: Settings, database: Database) -> None:
        self.settings = settings
        self.repository = WelcomeRepository(database)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot or not self.settings.welcome.announce_joins:
            return

        channel_id = self.settings.channels.general
        if not channel_id:
            return

        channel = member.guild.get_channel(channel_id)
        if channel is None:
            try:
                channel = await member.guild.fetch_channel(channel_id)
            except discord.HTTPException:
                log.warning("No se pudo recuperar el canal general para anunciar la entrada")
                return
        if not isinstance(channel, discord.abc.Messageable):
            return

        try:
            await channel.send(
                view=join_notice(member, welcome_channel_id=self.settings.channels.welcome)
            )
        except discord.HTTPException:
            log.warning("No se pudo anunciar la entrada de %s", member.id, exc_info=True)

    @app_commands.command(
        name="bienvenida",
        description="Publica el mensaje de bienvenida en el canal actual.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @admin_only()
    async def welcome(self, interaction: discord.Interaction) -> None:
        channel = interaction.channel
        if interaction.guild is None or not isinstance(channel, discord.abc.Messageable):
            await send_notice(
                interaction,
                "Este comando solo funciona en canales de texto del servidor.",
                accent=DANGER,
            )
            return
        image = welcome_image()
        if image is None:
            log.warning(
                "No se encontró assets/bienvenida.png; se publica el mensaje de bienvenida sin imagen"
            )
        await self._remove_previous(interaction.client)
        message = await channel.send(
            view=welcome_view(interaction.guild.id, image),
            **({"file": image} if image is not None else {}),
        )
        await self.repository.set_panel(channel.id, message.id)
        log.info("Mensaje de bienvenida publicado: %s", message.id)
        target = getattr(channel, "mention", str(channel.id))
        await send_notice(
            interaction,
            f"Mensaje de bienvenida publicado en {target}.",
            accent=SUCCESS,
        )

    async def _remove_previous(self, bot: commands.Bot) -> None:
        previous = await self.repository.get_panel()
        if previous is None:
            return
        channel_id, message_id = previous
        channel = bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await bot.fetch_channel(channel_id)
            except discord.HTTPException:
                log.warning("No se pudo recuperar el canal del panel de bienvenida anterior")
                return
        if not isinstance(channel, discord.abc.Messageable) or not hasattr(
            channel, "fetch_message"
        ):
            return
        try:
            message = await channel.fetch_message(message_id)
            await message.delete()
        except discord.HTTPException:
            log.warning("No se pudo borrar el panel de bienvenida anterior")
