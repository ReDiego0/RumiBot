from __future__ import annotations

import time

import discord
from discord import app_commands
from discord.ext import commands

from rumibot.common import BRAND, card


def build_ping_view(gateway_ms: float, rest_ms: float) -> discord.ui.LayoutView:
    view = discord.ui.LayoutView(timeout=None)
    view.add_item(
        card(
            "-# Estado del bot\n"
            "> ## Latencia\n"
            f"> Gateway: `{gateway_ms:.0f} ms`\n"
            f"> REST: `{rest_ms:.0f} ms`",
            accent=BRAND,
        )
    )
    return view


class PingCog(commands.Cog):
    @app_commands.command(name="ping", description="Muestra la latencia actual del bot.")
    async def ping(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)

        start = time.perf_counter()
        await interaction.client.http.get_bot_gateway()
        rest_ms = (time.perf_counter() - start) * 1000
        gateway_ms = interaction.client.latency * 1000

        await interaction.edit_original_response(view=build_ping_view(gateway_ms, rest_ms))
