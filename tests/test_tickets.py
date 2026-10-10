from __future__ import annotations

from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from rumibot.config import load_settings
from rumibot.database import Database
from rumibot.tickets.channel import channel_name
from rumibot.tickets.cog import TicketCog
from rumibot.tickets.forms import fields_for
from rumibot.tickets.models import Ticket, TicketAnswer, TicketCategory, TicketState
from rumibot.tickets.repository import TicketRepository
from rumibot.tickets.transcript import build_header, exceeds_limit, inject_header
from rumibot.tickets.views import TicketActionModal, TicketFormModal, TicketPanelView, log_view

STAFF_ID = 4242


@pytest.fixture
async def repository(tmp_path: Path) -> TicketRepository:
    database = Database(tmp_path / "rumibot.sqlite3")
    await database.connect()
    yield TicketRepository(database)
    await database.close()


def closed_ticket(**overrides: object) -> Ticket:
    fields: dict[str, object] = {
        "id": 1,
        "code": "T-0001",
        "category": TicketCategory.BUG_REPORT,
        "opener_id": 10,
        "opener_name": "Usuario",
        "channel_id": 100,
        "control_message_id": None,
        "state": TicketState.CLOSED,
        "claimed_by_id": STAFF_ID,
        "claimed_by_name": "Staff",
        "close_reason": "Corregido",
        "log_message_id": None,
        "sanction_detail": None,
        "decision": None,
        "decision_reason": None,
        "purchase_note": None,
        "created_at": "2026-01-01 00:00:00",
        "claimed_at": "2026-01-01 00:01:00",
        "closed_at": "2026-01-01 00:05:00",
        "closed_by_name": "Staff",
    }
    fields.update(overrides)
    return Ticket(**fields)  # type: ignore[arg-type]


def staff_interaction() -> MagicMock:
    interaction = MagicMock()
    member = MagicMock(spec=discord.Member)
    member.id = STAFF_ID
    member.display_name = "Staff"
    member.roles = [SimpleNamespace(id=load_settings().roles.staff[0])]
    interaction.user = member
    interaction.response.is_done.return_value = True
    interaction.followup.send = AsyncMock()
    return interaction


def text_channel(channel_id: int) -> MagicMock:
    channel = MagicMock(spec=discord.TextChannel)
    channel.id = channel_id
    channel.delete = AsyncMock()
    channel.send = AsyncMock()
    return channel


async def test_ticket_lifecycle_and_single_open_ticket(repository: TicketRepository) -> None:
    answers = tuple(
        TicketAnswer(index, field.prompt, f"respuesta {index}")
        for index, field in enumerate(fields_for(TicketCategory.SUPPORT))
    )
    ticket = await repository.create(
        category=TicketCategory.SUPPORT,
        opener_id=10,
        opener_name="Usuario",
        answers=answers,
    )

    assert ticket.code == "T-0001"
    assert ticket.state is TicketState.OPEN
    assert (await repository.open_for_user(10)).code == ticket.code
    assert await repository.answers(ticket.id) == answers
    assert channel_name(ticket) == "t-0001-soporte"

    assert await repository.claim(ticket.code, 20, "Staff") is True
    assert await repository.claim(ticket.code, 21, "Otro staff") is False
    assert await repository.set_action(ticket.code, purchase_note="No aplica") is True
    assert await repository.close(ticket.code, staff_id=20, staff_name="Staff", reason="Resuelto")
    assert (await repository.get_by_code(ticket.code)).state is TicketState.CLOSED
    assert await repository.open_for_user(10) is None


def test_transcript_header_contains_metadata_and_answers() -> None:
    header = build_header(
        closed_ticket(), (TicketAnswer(0, "Qué falló", "No carga"),), timezone="Europe/Madrid"
    )

    assert "T-0001" in header
    assert "Reporte de error" in header
    assert "Qué falló" in header
    assert "No carga" in header
    assert "Corregido" in header
    assert "01/01/2026 01:05" in header


def test_transcript_header_escapes_user_content() -> None:
    header = build_header(closed_ticket(close_reason='<script>alert("x")</script>'), ())

    assert "<script>" not in header
    assert "&lt;script&gt;" in header


def test_inject_header_prefers_chat_anchor() -> None:
    document = '<html><body><div class="chatlog">\n<messages></div></body></html>'

    result = inject_header(document, "<header/>")

    assert result.startswith('<html><body><div class="chatlog">\n<header/>')
    assert result.endswith("</div></body></html>")


def test_inject_header_falls_back_to_body() -> None:
    result = inject_header("<html><body>otro marcado</body></html>", "<header/>")

    assert result == "<html><body>otro marcado\n<header/></body></html>"


def test_exceeds_limit_counts_utf8_bytes() -> None:
    assert exceeds_limit("á" * 10, 10) is True
    assert exceeds_limit("á" * 10, 20) is False


async def test_close_action_routes_to_close_ticket() -> None:
    cog = TicketCog(load_settings(), Database(Path(":memory:")))
    interaction = staff_interaction()
    cog.close_ticket = AsyncMock()
    cog.repository.set_action = AsyncMock()

    await cog.perform_action(interaction, "T-0001", "close", "Resuelto")

    cog.close_ticket.assert_awaited_once_with(interaction, "T-0001", "Resuelto")
    cog.repository.set_action.assert_not_awaited()


async def test_ticket_action_modal_defers_before_work() -> None:
    cog = MagicMock()
    cog.perform_action = AsyncMock()
    modal = TicketActionModal(cog, "T-0001", "close")
    modal.detail = SimpleNamespace(value="Resuelto")
    interaction = MagicMock()
    interaction.response.defer = AsyncMock()

    await modal.on_submit(interaction)

    interaction.response.defer.assert_awaited_once_with(ephemeral=True)
    cog.perform_action.assert_awaited_once_with(interaction, "T-0001", "close", "Resuelto")


async def test_ticket_form_modal_defers_before_work() -> None:
    cog = MagicMock()
    cog.create_ticket = AsyncMock()
    modal = TicketFormModal(cog, TicketCategory.SUPPORT)
    modal.inputs = [SimpleNamespace(value="respuesta") for _ in modal.inputs]
    interaction = MagicMock()
    interaction.response.defer = AsyncMock()

    await modal.on_submit(interaction)

    interaction.response.defer.assert_awaited_once_with(ephemeral=True)
    cog.create_ticket.assert_awaited_once()


async def test_close_publishes_html_before_closing(repository: TicketRepository) -> None:
    ticket = await repository.create(
        category=TicketCategory.BUG_REPORT, opener_id=10, opener_name="Usuario", answers=()
    )
    cog = TicketCog(load_settings(), repository.database)
    cog._transcript = AsyncMock(return_value=("<html></html>", None))
    cog._notify_closed = AsyncMock()
    interaction = staff_interaction()
    state_when_logged: dict[str, bool] = {}

    async def send_log(**_kwargs: object) -> MagicMock:
        current = await repository.get_by_code(ticket.code)
        state_when_logged["open"] = current.state is TicketState.OPEN
        return MagicMock(
            id=555,
            attachments=[SimpleNamespace(filename=f"{ticket.code}.html")],
            components=[
                SimpleNamespace(type=discord.ComponentType.file, name=f"{ticket.code}.html")
            ],
        )

    ticket_channel = text_channel(100)
    log_channel = text_channel(300)
    log_channel.send = AsyncMock(side_effect=send_log)
    events: list[str] = []

    async def send_notice(**_kwargs: object) -> None:
        events.append("notice")

    async def delete_channel(**_kwargs: object) -> None:
        events.append("delete")

    interaction.followup.send = AsyncMock(side_effect=send_notice)
    ticket_channel.delete = AsyncMock(side_effect=delete_channel)
    cog._configured_channel = AsyncMock(
        side_effect=lambda channel_id: (
            log_channel if channel_id == cog.settings.channels.ticket_logs else ticket_channel
        )
    )

    await cog.close_ticket(interaction, ticket.code, "Resuelto")

    closed = await repository.get_by_code(ticket.code)
    assert state_when_logged["open"] is True
    assert closed.state is TicketState.CLOSED
    assert closed.log_message_id == 555
    assert closed.close_reason == "Resuelto"
    assert log_channel.send.await_args.kwargs["file"].filename == f"{ticket.code}.html"
    ticket_channel.delete.assert_awaited_once()
    assert events == ["notice", "delete"]


async def test_close_still_deletes_when_confirmation_fails(repository: TicketRepository) -> None:
    ticket = await repository.create(
        category=TicketCategory.BUG_REPORT, opener_id=10, opener_name="Usuario", answers=()
    )
    cog = TicketCog(load_settings(), repository.database)
    cog._transcript = AsyncMock(return_value=("<html></html>", None))
    cog._notify_closed = AsyncMock()
    interaction = staff_interaction()
    interaction.followup.send = AsyncMock(
        side_effect=discord.NotFound(MagicMock(), "unknown channel")
    )
    log_channel = text_channel(300)
    log_channel.send = AsyncMock(
        return_value=MagicMock(
            id=555,
            attachments=[SimpleNamespace(filename=f"{ticket.code}.html")],
            components=[
                SimpleNamespace(type=discord.ComponentType.file, name=f"{ticket.code}.html")
            ],
        )
    )
    ticket_channel = text_channel(100)
    cog._configured_channel = AsyncMock(
        side_effect=lambda channel_id: (
            log_channel if channel_id == cog.settings.channels.ticket_logs else ticket_channel
        )
    )

    await cog.close_ticket(interaction, ticket.code, "Resuelto")

    assert (await repository.get_by_code(ticket.code)).state is TicketState.CLOSED
    ticket_channel.delete.assert_awaited_once()


async def test_close_keeps_ticket_open_when_log_fails(repository: TicketRepository) -> None:
    ticket = await repository.create(
        category=TicketCategory.BUG_REPORT, opener_id=10, opener_name="Usuario", answers=()
    )
    cog = TicketCog(load_settings(), repository.database)
    cog._transcript = AsyncMock(return_value=("<html></html>", None))
    cog._notify_closed = AsyncMock()
    interaction = staff_interaction()
    log_channel = text_channel(300)
    log_channel.send = AsyncMock(side_effect=discord.HTTPException(MagicMock(), "boom"))
    ticket_channel = text_channel(100)
    cog._configured_channel = AsyncMock(
        side_effect=lambda channel_id: (
            log_channel if channel_id == cog.settings.channels.ticket_logs else ticket_channel
        )
    )

    await cog.close_ticket(interaction, ticket.code, "Resuelto")

    current = await repository.get_by_code(ticket.code)
    assert current.state is TicketState.OPEN
    assert current.log_message_id is None
    ticket_channel.delete.assert_not_awaited()
    view = interaction.followup.send.await_args.kwargs["view"]
    notice = "\n".join(
        getattr(item, "content", "") for item in view.walk_children() if hasattr(item, "content")
    )
    assert "sigue abierto" in notice


async def test_close_keeps_ticket_open_when_attachment_is_missing(
    repository: TicketRepository,
) -> None:
    ticket = await repository.create(
        category=TicketCategory.BUG_REPORT, opener_id=10, opener_name="Usuario", answers=()
    )
    cog = TicketCog(load_settings(), repository.database)
    cog._transcript = AsyncMock(return_value=("<html></html>", None))
    cog._notify_closed = AsyncMock()
    interaction = staff_interaction()
    log_message = MagicMock(id=555, attachments=[], components=[])
    log_message.delete = AsyncMock()
    log_channel = text_channel(300)
    log_channel.send = AsyncMock(return_value=log_message)
    ticket_channel = text_channel(100)
    cog._configured_channel = AsyncMock(
        side_effect=lambda channel_id: (
            log_channel if channel_id == cog.settings.channels.ticket_logs else ticket_channel
        )
    )

    await cog.close_ticket(interaction, ticket.code, "Resuelto")

    assert (await repository.get_by_code(ticket.code)).state is TicketState.OPEN
    ticket_channel.delete.assert_not_awaited()
    log_message.delete.assert_awaited_once()
    view = interaction.followup.send.await_args.kwargs["view"]
    notice = "\n".join(
        getattr(item, "content", "") for item in view.walk_children() if hasattr(item, "content")
    )
    assert "no devolvió el componente File" in notice


async def test_close_keeps_ticket_open_when_transcript_generation_fails(
    repository: TicketRepository,
) -> None:
    ticket = await repository.create(
        category=TicketCategory.BUG_REPORT, opener_id=10, opener_name="Usuario", answers=()
    )
    cog = TicketCog(load_settings(), repository.database)
    cog._transcript = AsyncMock(return_value=(None, "RuntimeError: render falló"))
    cog._notify_closed = AsyncMock()
    interaction = staff_interaction()
    log_channel = text_channel(300)
    ticket_channel = text_channel(100)
    cog._configured_channel = AsyncMock(
        side_effect=lambda channel_id: (
            log_channel if channel_id == cog.settings.channels.ticket_logs else ticket_channel
        )
    )

    await cog.close_ticket(interaction, ticket.code, "Resuelto")

    assert (await repository.get_by_code(ticket.code)).state is TicketState.OPEN
    log_channel.send.assert_not_awaited()
    ticket_channel.delete.assert_not_awaited()
    view = interaction.followup.send.await_args.kwargs["view"]
    notice = "\n".join(
        getattr(item, "content", "") for item in view.walk_children() if hasattr(item, "content")
    )
    assert "render falló" in notice


def test_ticket_panel_matches_requested_labels_and_disabled_application() -> None:
    cog = TicketCog(load_settings(), Database(Path(":memory:")))
    view = TicketPanelView(cog)
    buttons = [item for item in view.walk_children() if hasattr(item, "label")]
    labels = [button.label for button in buttons]

    assert labels == [
        "Soporte general",
        "Reportar usuario",
        "Reportar bug/error",
        "Compras",
        "Postular a Staff",
    ]
    assert buttons[-1].disabled is True


def test_ticket_log_view_contains_summary() -> None:
    ticket = Ticket(
        id=1,
        code="T-0001",
        category=TicketCategory.SUPPORT,
        opener_id=10,
        opener_name="Usuario",
        channel_id=100,
        control_message_id=200,
        state=TicketState.CLOSED,
        claimed_by_id=20,
        claimed_by_name="Staff",
        close_reason="Resuelto",
        log_message_id=None,
        sanction_detail=None,
        decision=None,
        decision_reason=None,
        purchase_note=None,
        created_at="2026-01-01 00:00:00",
        claimed_at="2026-01-01 00:01:00",
        closed_at="2026-01-01 00:05:00",
        closed_by_name="Staff",
    )
    cog = TicketCog(load_settings(), Database(Path(":memory:")))
    file = discord.File(BytesIO(b"<html></html>"), filename="T-0001.html")
    view = log_view(cog, ticket, (TicketAnswer(0, "Asunto", "Ayuda"),), file)
    text = "\n".join(
        getattr(item, "content", "") for item in view.walk_children() if hasattr(item, "content")
    )

    assert "T-0001" in text
    assert "Ayuda" in text
    assert "Resuelto" in text
    assert any(
        isinstance(item, discord.ui.File) and item.url == "attachment://T-0001.html"
        for item in view.children
    )
