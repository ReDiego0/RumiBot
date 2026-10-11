from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import discord
from discord import app_commands


def is_staff(member: discord.abc.User, staff_role_ids: tuple[int, ...]) -> bool:
    if not isinstance(member, discord.Member):
        return False
    return any(role.id in staff_role_ids for role in member.roles)


def is_admin(member: discord.abc.User) -> bool:
    return isinstance(member, discord.Member) and member.guild_permissions.administrator


def staff_only() -> Callable[[Callable[..., Awaitable[Any]]], Callable[..., Awaitable[Any]]]:
    async def predicate(interaction: discord.Interaction) -> bool:
        settings = getattr(interaction.client, "settings", None)
        return settings is not None and is_staff(interaction.user, settings.roles.staff)

    return app_commands.check(predicate)


def admin_only() -> Callable[[Callable[..., Awaitable[Any]]], Callable[..., Awaitable[Any]]]:
    async def predicate(interaction: discord.Interaction) -> bool:
        return is_admin(interaction.user)

    return app_commands.check(predicate)
