from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from rumibot.bot import RumiBot, create_bot
from rumibot.cogs.config import ConfigCog
from rumibot.cogs.ping import PingCog
from rumibot.config import load_settings


class FakeResponse:
    def __init__(self, done: bool) -> None:
        self._done = done
        self.sent: list[tuple[str | None, bool, object]] = []

    def is_done(self) -> bool:
        return self._done

    async def send_message(
        self, content: str | None = None, *, ephemeral: bool, view: object = None
    ) -> None:
        self.sent.append((content, ephemeral, view))


class FakeFollowup:
    def __init__(self) -> None:
        self.sent: list[tuple[str | None, bool, object]] = []

    async def send(
        self, content: str | None = None, *, ephemeral: bool, view: object = None
    ) -> None:
        self.sent.append((content, ephemeral, view))


class FakeInteraction:
    def __init__(self, already_responded: bool) -> None:
        self.command = SimpleNamespace(qualified_name="ping")
        self.response = FakeResponse(done=already_responded)
        self.followup = FakeFollowup()


@pytest.fixture
def bot() -> RumiBot:
    return create_bot(load_settings())


async def test_ping_command_is_registered_in_tree(bot: RumiBot) -> None:
    await bot.add_cog(PingCog(bot))

    registered = bot.tree.get_commands()

    assert [command.name for command in registered] == ["ping"]
    assert registered[0].description


async def test_bot_disables_prefix_commands(bot: RumiBot) -> None:
    assert bot.command_prefix == []


async def test_bot_ignores_message_events(bot: RumiBot) -> None:
    await bot.on_message(SimpleNamespace())


async def test_config_group_is_registered(bot: RumiBot) -> None:
    await bot.add_cog(ConfigCog(bot.settings, bot.database))

    config_group = next(command for command in bot.tree.get_commands() if command.name == "config")

    assert [command.name for command in config_group.commands] == ["estado"]


async def test_setup_hook_connects_database_and_registers_cogs(
    tmp_path: Path,
) -> None:
    settings = load_settings()
    settings = replace(
        settings,
        bot=replace(settings.bot, database_path=str(tmp_path / "rumibot.sqlite3")),
        discord=replace(settings.discord, sync_commands=False),
    )
    bot = create_bot(settings)

    await bot.setup_hook()

    assert bot.database.connected is True
    assert {command.name for command in bot.tree.get_commands()} == {
        "ping",
        "config",
        "bienvenida",
        "sugerir",
        "encuesta",
        "ticket",
    }

    await bot.close()
    assert bot.database.connected is False


async def test_sync_commands_copies_to_guild_and_clears_global_commands(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot = create_bot(load_settings())
    await bot.add_cog(PingCog(bot))
    guild = SimpleNamespace(id=bot.settings.bot.guild_id)
    copy_global_to = Mock()
    sync = AsyncMock(return_value=[])
    monkeypatch.setattr(bot, "fetch_guild", AsyncMock(return_value=guild))
    monkeypatch.setattr(bot.tree, "copy_global_to", copy_global_to)
    monkeypatch.setattr(bot.tree, "sync", sync)

    await bot.sync_commands()

    copy_global_to.assert_called_once_with(guild=guild)
    assert sync.await_count == 2
    assert sync.await_args_list[0].args == ()
    assert sync.await_args_list[0].kwargs == {}
    assert sync.await_args_list[1].kwargs == {"guild": guild}


async def test_error_handler_uses_initial_response(bot: RumiBot) -> None:
    interaction = FakeInteraction(already_responded=False)

    await bot.on_app_command_error(interaction, RuntimeError("fallo"))

    assert interaction.response.sent
    assert interaction.followup.sent == []
    assert interaction.response.sent[0][1] is True


async def test_error_handler_uses_followup_after_defer(bot: RumiBot) -> None:
    interaction = FakeInteraction(already_responded=True)

    await bot.on_app_command_error(interaction, RuntimeError("fallo"))

    assert interaction.response.sent == []
    assert interaction.followup.sent
    assert interaction.followup.sent[0][1] is True
