from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class TicketCategory(StrEnum):
    SUPPORT = "support"
    PLAYER_REPORT = "player_report"
    BUG_REPORT = "bug_report"
    STAFF_APPLICATION = "staff_application"
    PURCHASES = "purchases"


class TicketState(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


@dataclass(frozen=True, slots=True)
class TicketField:
    prompt: str
    short: bool = False
    required: bool = True


@dataclass(frozen=True, slots=True)
class TicketAnswer:
    position: int
    prompt: str
    body: str


@dataclass(frozen=True, slots=True)
class Ticket:
    id: int
    code: str
    category: TicketCategory
    opener_id: int
    opener_name: str
    channel_id: int | None
    control_message_id: int | None
    state: TicketState
    claimed_by_id: int | None
    claimed_by_name: str | None
    close_reason: str | None
    log_message_id: int | None
    sanction_detail: str | None
    decision: str | None
    decision_reason: str | None
    purchase_note: str | None
    created_at: str
    claimed_at: str | None
    closed_at: str | None
    closed_by_name: str | None
