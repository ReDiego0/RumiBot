from __future__ import annotations

import logging

import discord

from rumibot.common import DANGER, SUCCESS, notice_view
from rumibot.config import SuggestionDMSettings
from rumibot.suggestions.models import Suggestion

log = logging.getLogger(__name__)


async def send_validation_dm(
    user: discord.User | discord.Member,
    suggestion: Suggestion,
    templates: SuggestionDMSettings,
) -> None:
    if not suggestion.notify_validation:
        return

    if suggestion.state.value == "valid":
        template = templates.validated
        reference = ""
    elif suggestion.state.value == "duplicate":
        template = templates.duplicate
        reference = suggestion.duplicate_code or "desconocida"
    else:
        template = templates.invalid
        reference = ""

    message = template.format(
        mention=user.mention,
        code=suggestion.code,
        title=suggestion.title,
        reason=suggestion.reason or "Sin motivo indicado",
        reference=reference,
    )
    accent = SUCCESS if suggestion.state.value == "valid" else DANGER
    try:
        await user.send(view=notice_view(message, accent=accent))
    except discord.HTTPException:
        log.warning("No se pudo enviar el DM de validacion para %s", suggestion.code)
