from __future__ import annotations

import io
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord
from discord import ui

from rumibot.common import SUCCESS, is_admin
from rumibot.config import load_settings
from rumibot.database import Database
from rumibot.welcome.cog import WelcomeCog
from rumibot.welcome.repository import WelcomeRepository
from rumibot.welcome.views import (
    SUGGESTION_PANEL_CHANNEL,
    WELCOME_ACCENT,
    WELCOME_CHANNELS,
    join_notice,
    welcome_view,
)

GUILD_ID = 999
WELCOME_CHANNEL_ID = 1548900729471893614


def _container(view: ui.LayoutView) -> ui.Container:
    return next(item for item in view.children if isinstance(item, ui.Container))


def _member(bot: bool = False) -> SimpleNamespace:
    return SimpleNamespace(
        mention="<@123>",
        display_name="Neo",
        display_avatar=SimpleNamespace(url="https://cdn.discordapp.com/avatars/123/a.png"),
        guild=SimpleNamespace(id=GUILD_ID),
        bot=bot,
    )


def test_welcome_view_has_gallery_outside_and_above_container() -> None:
    image = discord.File(io.BytesIO(b"png"), filename="bienvenida.png")
    view = welcome_view(GUILD_ID, image)

    assert isinstance(view.children[0], ui.MediaGallery)
    assert isinstance(view.children[1], ui.Container)
    gallery = view.children[0]
    assert gallery.items[0].media.url == "attachment://bienvenida.png"


def test_welcome_view_without_image_starts_with_container() -> None:
    view = welcome_view(GUILD_ID)

    assert isinstance(view.children[0], ui.Container)


def test_welcome_view_has_one_link_per_channel_in_order() -> None:
    view = welcome_view(GUILD_ID)
    sections = [item for item in _container(view).children if isinstance(item, ui.Section)]

    assert len(sections) == len(WELCOME_CHANNELS)
    for section, (_, channel_id, _) in zip(sections, WELCOME_CHANNELS, strict=True):
        button = section.accessory
        assert isinstance(button, ui.Button)
        assert button.style is discord.ButtonStyle.link
        assert button.label == "Ir al canal"
        assert button.url == f"https://discord.com/channels/{GUILD_ID}/{channel_id}"


def test_welcome_view_quotes_channel_blocks_with_capitalized_names() -> None:
    view = welcome_view(GUILD_ID)
    sections = [item for item in _container(view).children if isinstance(item, ui.Section)]

    for section, (label, _, _) in zip(sections, WELCOME_CHANNELS, strict=True):
        text = "\n".join(child.content for child in section.children)
        assert label[0].isupper()
        assert text.splitlines()[0] == f"> **{label}**"


def test_welcome_view_uses_custom_accent() -> None:
    view = welcome_view(GUILD_ID)

    assert _container(view).accent_colour.value == WELCOME_ACCENT


def test_welcome_view_links_suggestion_panel_inside_description() -> None:
    view = welcome_view(GUILD_ID)
    sections = [item for item in _container(view).children if isinstance(item, ui.Section)]
    expected = (
        f"[crear sugerencia](https://discord.com/channels/{GUILD_ID}/{SUGGESTION_PANEL_CHANNEL})"
    )
    matching = [
        section
        for section in sections
        if expected in "\n".join(child.content for child in section.children)
    ]

    assert len(matching) == 1


def test_welcome_view_stays_within_component_limit() -> None:
    view = welcome_view(GUILD_ID)

    assert view.total_children_count <= 40
    assert view.content_length() <= 4000


def test_is_admin_rejects_non_members() -> None:
    assert is_admin(object()) is False  # type: ignore[arg-type]


async def test_welcome_panel_is_replaced(tmp_path: Path) -> None:
    database = Database(tmp_path / "rumibot.sqlite3")
    await database.connect()
    try:
        repository = WelcomeRepository(database)
        assert await repository.get_panel() is None

        await repository.set_panel(111, 222)
        assert await repository.get_panel() == (111, 222)

        await repository.set_panel(333, 444)
        assert await repository.get_panel() == (333, 444)

        cursor = await database.connection.execute(
            "SELECT COUNT(*) FROM panels WHERE key = 'welcome'"
        )
        count = (await cursor.fetchone())[0]
        await cursor.close()
        assert count == 1
    finally:
        await database.close()


def test_join_notice_has_avatar_thumbnail_and_link_button() -> None:
    member = _member()
    view = join_notice(member, welcome_channel_id=WELCOME_CHANNEL_ID)
    container = _container(view)

    section = next(item for item in container.children if isinstance(item, ui.Section))
    thumbnail = section.accessory
    assert isinstance(thumbnail, ui.Thumbnail)
    assert thumbnail.media.url == member.display_avatar.url

    action_row = next(item for item in container.children if isinstance(item, ui.ActionRow))
    button = action_row.children[0]
    assert isinstance(button, ui.Button)
    assert button.style is discord.ButtonStyle.link
    assert button.label == "Ver introducción"
    assert button.url == f"https://discord.com/channels/{GUILD_ID}/{WELCOME_CHANNEL_ID}"


def test_join_notice_pings_member_and_uses_success_accent() -> None:
    member = _member()
    view = join_notice(member, welcome_channel_id=WELCOME_CHANNEL_ID)
    container = _container(view)

    assert container.accent_colour.value == SUCCESS
    section = next(item for item in container.children if isinstance(item, ui.Section))
    text = "\n".join(child.content for child in section.children)
    assert member.mention in text


async def test_on_member_join_announces_in_general_channel(tmp_path: Path) -> None:
    settings = load_settings()
    database = Database(tmp_path / "rumibot.sqlite3")
    await database.connect()
    try:
        channel = AsyncMock(spec=discord.abc.Messageable)
        member = _member()
        member.guild = SimpleNamespace(id=GUILD_ID, get_channel=Mock(return_value=channel))
        cog = WelcomeCog(settings, database)

        await cog.on_member_join(member)

        member.guild.get_channel.assert_called_once_with(settings.channels.general)
        channel.send.assert_awaited_once()
        assert "view" in channel.send.await_args.kwargs
    finally:
        await database.close()


async def test_on_member_join_ignores_bots(tmp_path: Path) -> None:
    settings = load_settings()
    database = Database(tmp_path / "rumibot.sqlite3")
    await database.connect()
    try:
        channel = AsyncMock(spec=discord.abc.Messageable)
        member = _member(bot=True)
        member.guild = SimpleNamespace(id=GUILD_ID, get_channel=Mock(return_value=channel))
        cog = WelcomeCog(settings, database)

        await cog.on_member_join(member)

        channel.send.assert_not_awaited()
    finally:
        await database.close()
