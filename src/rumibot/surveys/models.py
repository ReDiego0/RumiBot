from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class SurveyMode(StrEnum):
    CHOICES = "choices"
    OPEN = "open"


class SurveyState(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class SurveyOption:
    position: int
    label: str
    option_id: int


@dataclass(frozen=True, slots=True)
class SurveyField:
    position: int
    prompt: str


@dataclass(frozen=True, slots=True)
class Survey:
    id: int
    code: str
    author_id: int
    author_name: str
    public_name: str
    question: str
    mode: SurveyMode
    state: SurveyState
    closes_at: str | None
    closed_at: str | None
    closed_by_id: int | None
    closed_by_name: str | None
    audience_size: int | None
    message_channel_id: int | None
    message_id: int | None
    control_channel_id: int | None
    control_message_id: int | None
    response_thread_id: int | None
    created_at: str


@dataclass(frozen=True, slots=True)
class SurveyResponse:
    user_id: int
    author_name: str
    answers: tuple[tuple[int, str], ...]
    thread_message_id: int | None
