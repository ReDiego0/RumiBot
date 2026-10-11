from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from rumibot.cogs.config import ConfigCog
from rumibot.cogs.ping import PingCog
from rumibot.common import DANGER, send_notice
from rumibot.config import Settings
from rumibot.database import Database, resolve_database_path
from rumibot.suggestions.cog import SuggestionCog
from rumibot.surveys.cog import SurveyCog
from rumibot.tickets.cog import TicketCog
from rumibot.welcome.cog import WelcomeCog

log = logging.getLogger(__name__)


class RumiBot(commands.Bot):
    def __init__(self, settings: Settings) -> None:
        intents = discord.Intents.default()
        intents.members = True
        super().__init__(
            command_prefix=[],
            intents=intents,
            help_command=None,
        )
        self.settings = settings
        self.database = Database(resolve_database_path(settings.bot.database_path))

    async def on_message(self, message: discord.Message) -> None:
        return

    async def setup_hook(self) -> None:
        await self.database.connect()
        await self.add_cog(PingCog(self))
        await self.add_cog(ConfigCog(self.settings, self.database))
        await self.add_cog(WelcomeCog(self.settings, self.database))
        if self.settings.suggestions.enabled:
            suggestions = SuggestionCog(self.settings, self.database)
            await self.add_cog(suggestions)
            await suggestions.register_views(self)
        if self.settings.surveys.enabled:
            surveys = SurveyCog(self.settings, self.database)
            await self.add_cog(surveys)
            await surveys.register_views(self)
        if self.settings.tickets.enabled:
            tickets = TicketCog(self.settings, self.database)
            await self.add_cog(tickets)
            await tickets.register_views(self)
        if self.settings.discord.sync_commands:
            await self.sync_commands()

    async def close(self) -> None:
        await self.database.close()
        await super().close()

    async def sync_commands(self) -> None:
        guild_id = self.settings.bot.guild_id

        if not guild_id:
            await self.tree.sync()
            log.warning(
                "bot.guild_id sigue en 0: los comandos se sincronizan de forma global "
                "y pueden tardar hasta una hora en aparecer"
            )
            return

        guild = self.get_guild(guild_id) or await self.fetch_guild(guild_id)
        self.tree.copy_global_to(guild=guild)
        self.tree.clear_commands(guild=None)
        await self.tree.sync()
        synced = await self.tree.sync(guild=guild)
        log.info("%s comandos sincronizados en el guild %s", len(synced), guild_id)

    async def on_ready(self) -> None:
        log.info("Conectado como %s (%s)", self.user, self.user.id)

    async def on_app_command_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        log.error("Fallo en %s: %s", interaction.command.qualified_name, error, exc_info=error)
        if isinstance(error, app_commands.CheckFailure):
            message = "No tienes permisos para ejecutar este comando."
        else:
            message = "Ocurrió un error al ejecutar el comando."
        await send_notice(interaction, message, accent=DANGER)


def create_bot(settings: Settings) -> RumiBot:
    return RumiBot(settings)
