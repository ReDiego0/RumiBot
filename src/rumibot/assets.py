from __future__ import annotations

from pathlib import Path

import discord

PANEL_IMAGE_FILENAME = "sugerencias.png"
TICKET_PANEL_IMAGE_FILENAME = "tickets.png"
WELCOME_IMAGE_FILENAME = "bienvenida.png"
_ASSETS_DIR = Path(__file__).with_name("assets")


def panel_image() -> discord.File:
    return discord.File(
        _ASSETS_DIR / PANEL_IMAGE_FILENAME,
        filename=PANEL_IMAGE_FILENAME,
    )


def ticket_panel_image() -> discord.File | None:
    path = _ASSETS_DIR / TICKET_PANEL_IMAGE_FILENAME
    return discord.File(path, filename=TICKET_PANEL_IMAGE_FILENAME) if path.exists() else None


def welcome_image() -> discord.File | None:
    path = _ASSETS_DIR / WELCOME_IMAGE_FILENAME
    return discord.File(path, filename=WELCOME_IMAGE_FILENAME) if path.exists() else None
