from __future__ import annotations

import html
import logging
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime

import discord
import pytz
from DiscordTranscript import raw_export
from DiscordTranscript.construct.attachment_handler import AttachmentToDataURIHandler

from rumibot.common.theme import BRAND_HEX
from rumibot.tickets.models import Ticket, TicketAnswer

log = logging.getLogger(__name__)

CHAT_ANCHOR = '<div class="chatlog">'
BODY_CLOSE = "</body>"
DEFAULT_MAX_BYTES = 8 * 1024 * 1024
ATTACHMENT_MAX_DIMENSION = 1280
ATTACHMENT_QUALITY = 80

_CATEGORY_LABELS = {
    "support": "Soporte",
    "player_report": "Reporte de jugador",
    "bug_report": "Reporte de error",
    "staff_application": "Postulación a staff",
    "purchases": "Compras",
}


class TranscriptError(RuntimeError):
    """No se ha podido generar el documento HTML del transcript."""


def build_header(ticket: Ticket, answers: Iterable[TicketAnswer], *, timezone: str = "UTC") -> str:
    fields = [
        ("Categoría", _CATEGORY_LABELS.get(ticket.category.value, ticket.category.value)),
        ("Solicitante", f"{ticket.opener_name} ({ticket.opener_id})"),
        ("Abierto", _moment(ticket.created_at, timezone)),
        ("Reclamado por", ticket.claimed_by_name or "Sin reclamar"),
        ("Reclamado", _moment(ticket.claimed_at, timezone)),
        ("Cerrado por", ticket.closed_by_name or "Pendiente"),
        ("Cerrado", _moment(ticket.closed_at, timezone)),
        ("Motivo de cierre", ticket.close_reason or "Sin motivo"),
    ]
    for label, value in (
        ("Decisión", ticket.decision),
        ("Motivo de la decisión", ticket.decision_reason),
        ("Sanción", ticket.sanction_detail),
        ("Compra atendida", ticket.purchase_note),
    ):
        if value:
            fields.append((label, value))
    rows = "".join(
        f'<tr><th style="{_LABEL_STYLE}">{html.escape(label)}</th>'
        f'<td style="{_VALUE_STYLE}">{html.escape(value)}</td></tr>'
        for label, value in fields
    )
    blocks = [
        f'<h1 style="{_TITLE_STYLE}">RUMI BOT · TRANSCRIPT {html.escape(ticket.code)}</h1>',
        f'<table style="{_TABLE_STYLE}">{rows}</table>',
    ]
    answer_rows = "".join(
        f'<tr><th style="{_LABEL_STYLE}">{html.escape(answer.prompt)}</th>'
        f'<td style="{_VALUE_STYLE}">{html.escape(answer.body)}</td></tr>'
        for answer in answers
    )
    if answer_rows:
        blocks.append(f'<h2 style="{_SUBTITLE_STYLE}">Respuestas del formulario</h2>')
        blocks.append(f'<table style="{_TABLE_STYLE}">{answer_rows}</table>')
    return (
        f'<div class="rumi-transcript-header" style="{_WRAPPER_STYLE}">'
        + "".join(blocks)
        + "</div>"
    )


def inject_header(document: str, header: str) -> str:
    anchor = CHAT_ANCHOR if CHAT_ANCHOR in document else BODY_CLOSE
    position = document.find(anchor)
    if position < 0:
        return document + header
    cut = position + (len(anchor) if anchor is CHAT_ANCHOR else 0)
    return f"{document[:cut]}\n{header}{document[cut:]}"


def exceeds_limit(document: str, max_bytes: int) -> bool:
    return len(document.encode("utf-8")) > max_bytes


async def render_transcript(
    ticket: Ticket,
    answers: Sequence[TicketAnswer],
    channel: discord.TextChannel,
    messages: Sequence[discord.Message],
    *,
    bot: discord.Client | None = None,
    timezone: str = "UTC",
    embed_attachments: bool = True,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> str:
    document = await _export(
        channel,
        messages,
        bot=bot,
        timezone=timezone,
        embed_attachments=embed_attachments,
    )
    if embed_attachments and exceeds_limit(document, max_bytes):
        log.warning(
            "Transcript de %s supera %d bytes con adjuntos incrustados; se reintenta sin ellos",
            ticket.code,
            max_bytes,
        )
        document = await _export(
            channel, messages, bot=bot, timezone=timezone, embed_attachments=False
        )
    return inject_header(document, build_header(ticket, answers, timezone=timezone))


async def _export(
    channel: discord.TextChannel,
    messages: Sequence[discord.Message],
    *,
    bot: discord.Client | None,
    timezone: str,
    embed_attachments: bool,
) -> str:
    handler = (
        AttachmentToDataURIHandler(
            only_expiring=True,
            optimize_images=True,
            max_image_dimension=ATTACHMENT_MAX_DIMENSION,
            quality=ATTACHMENT_QUALITY,
        )
        if embed_attachments
        else None
    )
    document = await raw_export(
        channel,
        messages=list(reversed(messages)),
        tz_info=timezone,
        military_time=True,
        fancy_times=False,
        bot=bot,
        guild=channel.guild,
        attachment_handler=handler,
        language="es",
    )
    if not document or "<html" not in document.lower():
        raise TranscriptError(f"La librería no ha podido generar el HTML de {channel}")
    return document


def _moment(value: str | None, timezone: str) -> str:
    if not value:
        return "—"
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return value
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    try:
        moment = moment.astimezone(pytz.timezone(timezone))
    except pytz.UnknownTimeZoneError:
        log.warning("Zona horaria desconocida en el transcript: %s", timezone)
    return moment.strftime("%d/%m/%Y %H:%M")


_WRAPPER_STYLE = (
    "margin: 0 0 1.5rem 0; padding: 1rem 1.25rem; border-radius: 8px; "
    "background-color: #2b2d31; border-left: 4px solid "
    f"{BRAND_HEX}; font-family: inherit;"
)
_TITLE_STYLE = "margin: 0 0 0.75rem 0; font-size: 1.25rem; font-weight: 700; color: #ffffff;"
_SUBTITLE_STYLE = "margin: 1.25rem 0 0.5rem 0; font-size: 1rem; font-weight: 700; color: #ffffff;"
_TABLE_STYLE = "border-collapse: collapse; width: 100%; font-size: 0.9rem;"
_LABEL_STYLE = (
    "text-align: left; vertical-align: top; padding: 4px 16px 4px 0; "
    "color: #949ba4; font-weight: 500; white-space: nowrap;"
)
_VALUE_STYLE = (
    "text-align: left; vertical-align: top; padding: 4px 0; color: #dbdee1; "
    "font-weight: 400; overflow-wrap: anywhere;"
)
