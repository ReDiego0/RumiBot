from __future__ import annotations

import re
from pathlib import Path

import pytest

from rumibot.config import configuration_issues, load_secrets, load_settings


def test_load_settings_reads_project_config() -> None:
    settings = load_settings()

    assert settings.bot.name == "Rumi Bot"
    assert settings.bot.language == "es"
    assert isinstance(settings.bot.guild_id, int)
    assert isinstance(settings.channels.ticket_panel, int)
    assert isinstance(settings.roles.staff, tuple)
    assert settings.ui.components_v2 is True
    assert settings.tickets.enabled is True
    assert settings.tickets.support.label == "Soporte general"


def test_configuration_issues_report_enabled_modules() -> None:
    issues = configuration_issues(load_settings())

    assert "discord.channels.ticket_panel todavía está en 0" not in issues
    assert "discord.categories.tickets todavía está en 0" not in issues
    assert "discord.channels.suggestion_panel todavía está en 0" not in issues
    assert "discord.channels.suggestion_review todavía está en 0" not in issues
    assert "discord.channels.suggestion_public todavía está en 0" not in issues
    assert "discord.channels.twitch todavía está en 0" in issues
    assert "discord.roles.staff debe contener al menos un rol" not in issues


def test_load_settings_reports_missing_section(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text("[bot]\nname = 'Rumi Bot'\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="ui"):
        load_settings(config_path)


def test_load_settings_reports_wrong_type(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    source = Path(__file__).resolve().parents[1] / "config.toml"
    content = re.sub(
        r"(?m)^guild_id = .*$",
        'guild_id = "muchos"',
        source.read_text(encoding="utf-8"),
        count=1,
    )
    config_path.write_text(content, encoding="utf-8")

    with pytest.raises(RuntimeError, match="guild_id"):
        load_settings(config_path)


def test_load_secrets_reports_missing_values(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("DISCORD_TOKEN=\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="TWITCH_CLIENT_ID"):
        load_secrets(env_path, required=True)
