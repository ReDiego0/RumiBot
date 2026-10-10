from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from rumibot.common import BRAND, card, staff_only
from rumibot.config import Settings, configuration_issues
from rumibot.database import Database


class ConfigCog(
    commands.GroupCog, group_name="config", group_description="Consulta la configuracion"
):
    def __init__(self, settings: Settings, database: Database) -> None:
        self.settings = settings
        self.database = database

    @app_commands.command(name="estado", description="Muestra el estado de la configuracion.")
    @app_commands.guild_only()
    @staff_only()
    async def status(self, interaction: discord.Interaction) -> None:
        issues = configuration_issues(self.settings)
        lines = [
            "-# Configuración del bot",
            "> ## Estado de Rumi Bot",
            f"> Base de datos: `{self.database.path}`",
            f"> Conexión SQLite: {'activa' if self.database.connected else 'inactiva'}",
        ]

        if issues:
            lines.append("> Configuración pendiente:")
            lines.extend(f"> - {issue}" for issue in issues)
        else:
            lines.append("> Configuración completa para los módulos activados")

        view = discord.ui.LayoutView(timeout=None)
        view.add_item(card("\n".join(lines), accent=BRAND))
        await interaction.response.send_message(view=view, ephemeral=True)
