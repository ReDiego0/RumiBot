from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class SuggestionState(StrEnum):
    PENDING = "pending"
    VALID = "valid"
    INVALID = "invalid"
    DUPLICATE = "duplicate"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    UNDECIDED = "undecided"


class VoteChoice(StrEnum):
    YES = "yes"
    NO = "no"


@dataclass(frozen=True, slots=True)
class Suggestion:
    id: int
    code: str
    author_id: int
    author_name: str
    public_name: str
    anonymous: bool
    notify_validation: bool
    title: str
    description: str
    state: SuggestionState
    reason: str | None
    duplicate_code: str | None
    staff_id: int | None
    staff_display_name: str | None
    staff_response: str | None
    log_channel_id: int | None
    log_message_id: int | None
    public_channel_id: int | None
    public_message_id: int | None
    created_at: str
