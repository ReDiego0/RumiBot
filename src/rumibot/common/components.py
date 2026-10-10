from __future__ import annotations

import logging

import discord
from discord import ui

from rumibot.common.theme import BRAND, colour

log = logging.getLogger(__name__)


def quote(text: str, *, limit: int | None = None) -> str:
    quoted = "\n".join(f"> {line}" for line in text.splitlines() or [""])
    return clip(quoted, limit) if limit is not None else quoted


def clip(text: str, limit: int) -> str:
    if limit < 2:
        return text[:limit]
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1].rstrip()}…"


def card(content: str, *, accent: int = BRAND) -> ui.Container:
    return ui.Container(ui.TextDisplay(content), accent_colour=colour(accent))


def notice_view(message: str, *, accent: int = BRAND) -> ui.LayoutView:
    body = message.replace("\n", "\n> ")
    view = ui.LayoutView(timeout=None)
    view.add_item(card(f"-# RUMI\n> {body}", accent=accent))
    return view


async def send_notice(
    interaction: discord.Interaction,
    message: str,
    *,
    accent: int = BRAND,
    ephemeral: bool = True,
) -> None:
    view = notice_view(message, accent=accent)
    try:
        if interaction.response.is_done():
            await interaction.followup.send(view=view, ephemeral=ephemeral)
        else:
            await interaction.response.send_message(view=view, ephemeral=ephemeral)
    except discord.HTTPException:
        log.warning("No se pudo enviar un aviso de interacción", exc_info=True)
