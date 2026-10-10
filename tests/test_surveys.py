from __future__ import annotations

import io
from pathlib import Path

import pytest
from matplotlib.image import imread

from rumibot.config import load_settings
from rumibot.database import Database
from rumibot.surveys.chart import render_donut, render_participation
from rumibot.surveys.cog import SurveyCog
from rumibot.surveys.models import SurveyMode, SurveyState
from rumibot.surveys.repository import SurveyRepository
from rumibot.surveys.views import (
    SurveyCreateModal,
    SurveyFieldsModal,
    SurveyOptionsModal,
    SurveyPublicView,
)


@pytest.fixture
async def repository(tmp_path: Path) -> SurveyRepository:
    database = Database(tmp_path / "rumibot.sqlite3")
    await database.connect()
    yield SurveyRepository(database)
    await database.close()


async def test_survey_lifecycle_and_open_answers(repository: SurveyRepository) -> None:
    survey = await repository.create(
        author_id=10,
        author_name="Staff",
        public_name="Equipo de RUMI",
        question="¿Qué mejorarías?",
        mode=SurveyMode.OPEN,
        closes_at=None,
        audience_size=100,
        fields=("¿Qué mejorarías?", "¿Por qué?"),
    )

    assert survey.code == "E-0001"
    assert survey.state is SurveyState.OPEN
    assert [field.prompt for field in await repository.fields(survey.id)] == [
        "¿Qué mejorarías?",
        "¿Por qué?",
    ]

    response = await repository.save_answers(
        survey.code, 20, "Usuario", ("Más eventos", "Porque unen al servidor")
    )
    assert response is not None
    assert await repository.participation(survey.id) == 1
    assert await repository.response(survey.id, 20) is not None

    await repository.set_thread_message(survey.id, 20, 500)
    assert (await repository.response(survey.id, 20)).thread_message_id == 500

    await repository.save_answers(survey.code, 20, "Usuario", ("Más eventos", "Cambio"))
    assert await repository.participation(survey.id) == 1
    assert (await repository.response(survey.id, 20)).answers[1][1] == "Cambio"
    assert (await repository.response(survey.id, 20)).thread_message_id == 500

    assert await repository.close(survey.code, closed_by_id=30, closed_by_name="Staff")
    assert not await repository.save_answers(survey.code, 21, "Otro", ("No", "No"))


async def test_choice_votes_are_updated_without_duplicates(repository: SurveyRepository) -> None:
    survey = await repository.create(
        author_id=10,
        author_name="Staff",
        public_name="Staff",
        question="¿Qué prefieres?",
        mode=SurveyMode.CHOICES,
        closes_at=None,
        audience_size=100,
        options=("Sí", "No", "Tal vez"),
    )
    options = await repository.options(survey.id)

    assert await repository.vote(survey.code, 20, options[0].option_id)
    assert await repository.vote(survey.code, 20, options[1].option_id)
    counts = dict(await repository.vote_counts(survey.id))
    assert counts == {options[1].option_id: 1}


def test_survey_charts_are_transparent_pngs() -> None:
    donut = imread(io.BytesIO(render_donut((7, 2, 1))), format="png")
    participation = imread(io.BytesIO(render_participation(7, 10)), format="png")

    assert donut.shape[:2] == (640, 640)
    assert donut[0, 0, 3] < 0.05
    assert participation.shape[1] == 1200
    assert participation[0, 0, 3] < 0.05


def test_survey_modals_have_the_expected_step_sizes() -> None:
    assert len(SurveyCreateModal(load_settings()).children) == 4
    assert len(SurveyOptionsModal(load_settings()).children) == 5
    assert len(SurveyFieldsModal(load_settings()).children) == 5


def test_public_survey_view_uses_components_v2() -> None:
    from rumibot.surveys.models import Survey, SurveyOption

    survey = Survey(
        id=1,
        code="E-0001",
        author_id=1,
        author_name="Staff",
        public_name="Equipo de RUMI",
        question="¿Qué prefieres?",
        mode=SurveyMode.CHOICES,
        state=SurveyState.OPEN,
        closes_at=None,
        closed_at=None,
        closed_by_id=None,
        closed_by_name=None,
        audience_size=10,
        message_channel_id=None,
        message_id=None,
        control_channel_id=None,
        control_message_id=None,
        response_thread_id=None,
        created_at="2026-09-27 12:00:00",
    )
    view = SurveyPublicView(load_settings(), survey, (SurveyOption(0, "Sí", 1),), ())
    assert any(type(item).__name__ == "Container" for item in view.children)


class _FakeResponse:
    def __init__(self) -> None:
        self.modal = None
        self.messages: list[dict] = []

    def is_done(self) -> bool:
        return bool(self.modal or self.messages)

    async def send_modal(self, modal) -> None:
        self.modal = modal

    async def send_message(self, **kwargs) -> None:
        self.messages.append(kwargs)


class _FakeUser:
    id = 20
    display_name = "Usuario"


class _FakeThreadMessage:
    def __init__(self, message_id: int) -> None:
        self.id = message_id
        self.view = None

    async def edit(self, **kwargs) -> None:
        self.view = kwargs.get("view")


class _FakeThread:
    def __init__(self) -> None:
        self.id = 300
        self.messages: list[_FakeThreadMessage] = []

    async def send(self, **kwargs) -> _FakeThreadMessage:
        message = _FakeThreadMessage(400 + len(self.messages))
        message.view = kwargs.get("view")
        self.messages.append(message)
        return message

    async def fetch_message(self, message_id: int) -> _FakeThreadMessage:
        return next(message for message in self.messages if message.id == message_id)


class _FakeControlMessage:
    def __init__(self) -> None:
        self.id = 200
        self.edits = 0

    async def edit(self, **kwargs) -> None:
        self.edits += 1


class _FakeChannel:
    def __init__(self, message: _FakeControlMessage) -> None:
        self.message = message

    async def fetch_message(self, message_id: int) -> _FakeControlMessage:
        return self.message


class _FakeBot:
    def __init__(self, channels: dict[int, object]) -> None:
        self.channels = channels

    def get_channel(self, channel_id: int):
        return self.channels.get(channel_id)


class _FakeInteraction:
    def __init__(self) -> None:
        self.user = _FakeUser()
        self.response = _FakeResponse()


@pytest.mark.asyncio
async def test_open_response_refreshes_control_and_posts_to_thread(
    repository: SurveyRepository,
) -> None:
    database = repository.database
    settings = load_settings()
    cog = SurveyCog(settings, database)
    control_message = _FakeControlMessage()
    thread = _FakeThread()
    cog.bot = _FakeBot({200: _FakeChannel(control_message), 300: thread})
    stale = await repository.create(
        author_id=10,
        author_name="Staff",
        public_name="Equipo de RUMI",
        question="¿Qué mejorarías?",
        mode=SurveyMode.OPEN,
        closes_at=None,
        audience_size=10,
        fields=("¿Qué mejorarías?",),
    )
    await repository.set_messages(
        stale.code,
        message_channel_id=100,
        message_id=101,
        control_channel_id=200,
        control_message_id=200,
        response_thread_id=300,
    )

    view = SurveyPublicView(cog, stale, (), await repository.fields(stale.id))
    button = view.children[1].children[0]
    open_interaction = _FakeInteraction()
    await button.callback(open_interaction)
    assert open_interaction.response.modal.code == stale.code

    submit_interaction = _FakeInteraction()
    await cog.submit_open_response(
        submit_interaction, open_interaction.response.modal.code, ("Respuesta",)
    )

    assert len(thread.messages) == 1
    assert control_message.edits == 1
    assert await repository.participation(stale.id) == 1
