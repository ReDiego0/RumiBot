from __future__ import annotations

import re

import discord

from rumibot.config import Settings
from rumibot.tickets.forms import CATEGORY_SLUGS
from rumibot.tickets.models import Ticket


def channel_name(ticket: Ticket) -> str:
    return f"{ticket.code.lower()}-{CATEGORY_SLUGS[ticket.category]}"


def channel_overwrites(
    guild: discord.Guild, opener: discord.Member, settings: Settings
) -> dict[discord.abc.Snowflake, discord.PermissionOverwrite]:
    overwrites: dict[discord.abc.Snowflake, discord.PermissionOverwrite] = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        opener: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True, attach_files=True
        ),
    }
    for role_id in settings.roles.staff:
        role = guild.get_role(role_id)
        if role:
            overwrites[role] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                manage_messages=True,
                attach_files=True,
            )
    if guild.me:
        overwrites[guild.me] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            manage_channels=True,
            manage_messages=True,
            attach_files=True,
        )
    return overwrites


def safe_text(value: str, fallback: str = "usuario") -> str:
    result = re.sub(r"[^a-zA-Z0-9-]+", "-", value.lower()).strip("-")
    return result[:24] or fallback
