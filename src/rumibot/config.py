from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.toml"
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"
SECRET_NAMES = ("DISCORD_TOKEN", "TWITCH_CLIENT_ID", "TWITCH_CLIENT_SECRET")


@dataclass(frozen=True, slots=True)
class BotSettings:
    name: str
    language: str
    guild_id: int
    timezone: str
    database_path: str
    log_level: str


@dataclass(frozen=True, slots=True)
class ChannelSettings:
    general: int
    ticket_panel: int
    ticket_logs: int
    suggestion_panel: int
    suggestion_review: int
    suggestion_public: int
    survey_public: int
    survey_control: int
    twitch: int
    welcome: int


@dataclass(frozen=True, slots=True)
class RoleSettings:
    staff: tuple[int, ...]
    member: int


@dataclass(frozen=True, slots=True)
class CategorySettings:
    tickets: int


@dataclass(frozen=True, slots=True)
class UISettings:
    components_v2: bool
    traditional_embeds: bool


@dataclass(frozen=True, slots=True)
class DiscordSettings:
    sync_commands: bool


@dataclass(frozen=True, slots=True)
class TicketCategorySettings:
    enabled: bool
    label: str


@dataclass(frozen=True, slots=True)
class TicketSettings:
    enabled: bool
    delete_channel_after_transcript: bool
    staff_application_enabled: bool
    support: TicketCategorySettings
    player_report: TicketCategorySettings
    bug_report: TicketCategorySettings
    staff_application: TicketCategorySettings
    purchases: TicketCategorySettings


@dataclass(frozen=True, slots=True)
class SurveySettings:
    enabled: bool
    results_hidden_while_open: bool
    allow_vote_change: bool


@dataclass(frozen=True, slots=True)
class SuggestionSettings:
    enabled: bool
    votes_are_final: bool
    votes_affect_workflow: bool
    dm: SuggestionDMSettings


@dataclass(frozen=True, slots=True)
class SuggestionDMSettings:
    validated: str
    invalid: str
    duplicate: str


@dataclass(frozen=True, slots=True)
class TwitchSettings:
    enabled: bool
    check_interval_seconds: int
    announce_repeat_live_stream: bool


@dataclass(frozen=True, slots=True)
class WelcomeSettings:
    enabled: bool
    announce_joins: bool


@dataclass(frozen=True, slots=True)
class TranscriptSettings:
    format: str
    delete_ticket_only_after_log_success: bool
    embed_attachments: bool
    max_size_mb: int

    @property
    def max_size_bytes(self) -> int:
        return self.max_size_mb * 1024 * 1024


@dataclass(frozen=True, slots=True)
class Settings:
    bot: BotSettings
    ui: UISettings
    discord: DiscordSettings
    channels: ChannelSettings
    roles: RoleSettings
    categories: CategorySettings
    tickets: TicketSettings
    surveys: SurveySettings
    suggestions: SuggestionSettings
    twitch: TwitchSettings
    welcome: WelcomeSettings
    transcripts: TranscriptSettings


def load_settings(path: Path = DEFAULT_CONFIG_PATH) -> Settings:
    with path.open("rb") as config_file:
        raw = tomllib.load(config_file)

    bot = _section(raw, "bot")
    ui = _section(raw, "ui")
    discord = _section(raw, "discord")
    channels = _section(raw, "discord", "channels")
    roles = _section(raw, "discord", "roles")
    categories = _section(raw, "discord", "categories")
    tickets = _section(raw, "tickets")
    ticket_categories = _section(raw, "tickets", "categories")
    surveys = _section(raw, "surveys")
    suggestions = _section(raw, "suggestions")
    suggestions_dm = _section(raw, "suggestions", "dm")
    twitch = _section(raw, "twitch")
    welcome = _section(raw, "welcome")
    transcripts = _section(raw, "transcripts")

    return Settings(
        bot=BotSettings(
            name=_field(bot, "name", str),
            language=_field(bot, "language", str),
            guild_id=_field(bot, "guild_id", int),
            timezone=_field(bot, "timezone", str),
            database_path=_field(bot, "database_path", str),
            log_level=_field(bot, "log_level", str),
        ),
        ui=UISettings(
            components_v2=_field(ui, "components_v2", bool),
            traditional_embeds=_field(ui, "traditional_embeds", bool),
        ),
        discord=DiscordSettings(
            sync_commands=_field(discord, "sync_commands", bool),
        ),
        channels=ChannelSettings(
            general=_field(channels, "general", int),
            ticket_panel=_field(channels, "ticket_panel", int),
            ticket_logs=_field(channels, "ticket_logs", int),
            suggestion_panel=_field(channels, "suggestion_panel", int),
            suggestion_review=_field(channels, "suggestion_review", int),
            suggestion_public=_field(channels, "suggestion_public", int),
            survey_public=_field(channels, "survey_public", int),
            survey_control=_field(channels, "survey_control", int),
            twitch=_field(channels, "twitch", int),
            welcome=_field(channels, "welcome", int),
        ),
        roles=RoleSettings(
            staff=_id_tuple(roles, "staff"),
            member=_field(roles, "member", int),
        ),
        categories=CategorySettings(
            tickets=_field(categories, "tickets", int),
        ),
        tickets=TicketSettings(
            enabled=_field(tickets, "enabled", bool),
            delete_channel_after_transcript=_field(
                tickets, "delete_channel_after_transcript", bool
            ),
            staff_application_enabled=_field(tickets, "staff_application_enabled", bool),
            support=_ticket_category(ticket_categories, "support"),
            player_report=_ticket_category(ticket_categories, "player_report"),
            bug_report=_ticket_category(ticket_categories, "bug_report"),
            staff_application=_ticket_category(ticket_categories, "staff_application"),
            purchases=_ticket_category(ticket_categories, "purchases"),
        ),
        surveys=SurveySettings(
            enabled=_field(surveys, "enabled", bool),
            results_hidden_while_open=_field(surveys, "results_hidden_while_open", bool),
            allow_vote_change=_field(surveys, "allow_vote_change", bool),
        ),
        suggestions=SuggestionSettings(
            enabled=_field(suggestions, "enabled", bool),
            votes_are_final=_field(suggestions, "votes_are_final", bool),
            votes_affect_workflow=_field(suggestions, "votes_affect_workflow", bool),
            dm=SuggestionDMSettings(
                validated=_field(suggestions_dm, "validated", str),
                invalid=_field(suggestions_dm, "invalid", str),
                duplicate=_field(suggestions_dm, "duplicate", str),
            ),
        ),
        twitch=TwitchSettings(
            enabled=_field(twitch, "enabled", bool),
            check_interval_seconds=_field(twitch, "check_interval_seconds", int),
            announce_repeat_live_stream=_field(twitch, "announce_repeat_live_stream", bool),
        ),
        welcome=WelcomeSettings(
            enabled=_field(welcome, "enabled", bool),
            announce_joins=_field(welcome, "announce_joins", bool),
        ),
        transcripts=TranscriptSettings(
            format=_field(transcripts, "format", str),
            delete_ticket_only_after_log_success=_field(
                transcripts, "delete_ticket_only_after_log_success", bool
            ),
            embed_attachments=_field(transcripts, "embed_attachments", bool),
            max_size_mb=_field(transcripts, "max_size_mb", int),
        ),
    )


def load_secrets(path: Path = DEFAULT_ENV_PATH, *, required: bool = True) -> dict[str, str]:
    load_dotenv(path)
    secrets = {name: os.getenv(name, "") for name in SECRET_NAMES}

    if required:
        missing = [name for name, value in secrets.items() if not value]
        if missing:
            raise RuntimeError(f"Faltan secretos en .env: {', '.join(missing)}")

    return secrets


def _section(raw: dict, *path: str) -> dict:
    node: object = raw
    for key in path:
        if not isinstance(node, dict) or key not in node:
            raise RuntimeError(f"Falta la sección '{'.'.join(path)}' en config.toml")
        node = node[key]
    return node


def _field(table: dict, key: str, expected: type):
    if key not in table:
        raise RuntimeError(f"Falta la clave '{key}' en config.toml")
    value = table[key]
    if type(value) is not expected:
        raise RuntimeError(f"La clave '{key}' de config.toml debe ser {expected.__name__}")
    return value


def _id_tuple(table: dict, key: str) -> tuple[int, ...]:
    values = _field(table, key, list)
    if any(type(value) is not int for value in values):
        raise RuntimeError(f"La clave '{key}' de config.toml debe contener solo enteros")
    return tuple(values)


def _ticket_category(categories: dict, name: str) -> TicketCategorySettings:
    category = _section(categories, name)
    return TicketCategorySettings(
        enabled=_field(category, "enabled", bool),
        label=_field(category, "label", str),
    )


def configuration_issues(settings: Settings) -> tuple[str, ...]:
    issues: list[str] = []

    if settings.tickets.enabled:
        _require_channel(issues, settings.channels.ticket_panel, "discord.channels.ticket_panel")
        _require_channel(issues, settings.channels.ticket_logs, "discord.channels.ticket_logs")
        _require_channel(issues, settings.categories.tickets, "discord.categories.tickets")

    if settings.suggestions.enabled:
        _require_channel(
            issues, settings.channels.suggestion_panel, "discord.channels.suggestion_panel"
        )
        _require_channel(
            issues, settings.channels.suggestion_review, "discord.channels.suggestion_review"
        )
        _require_channel(
            issues, settings.channels.suggestion_public, "discord.channels.suggestion_public"
        )

    if settings.surveys.enabled:
        _require_channel(issues, settings.channels.survey_public, "discord.channels.survey_public")
        _require_channel(
            issues, settings.channels.survey_control, "discord.channels.survey_control"
        )

    if settings.twitch.enabled:
        _require_channel(issues, settings.channels.twitch, "discord.channels.twitch")

    if settings.welcome.enabled:
        _require_channel(issues, settings.channels.welcome, "discord.channels.welcome")
        _require_id(issues, settings.roles.member, "discord.roles.member")

    if settings.welcome.announce_joins:
        _require_channel(issues, settings.channels.general, "discord.channels.general")
        _require_channel(issues, settings.channels.welcome, "discord.channels.welcome")

    if (
        settings.tickets.enabled or settings.surveys.enabled or settings.suggestions.enabled
    ) and not settings.roles.staff:
        issues.append("discord.roles.staff debe contener al menos un rol")

    return tuple(issues)


def _require_channel(issues: list[str], value: int, key: str) -> None:
    _require_id(issues, value, key)


def _require_id(issues: list[str], value: int, key: str) -> None:
    if value == 0:
        issues.append(f"{key} todavía está en 0")
