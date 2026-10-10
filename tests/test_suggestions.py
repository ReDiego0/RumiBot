from __future__ import annotations

import io
from pathlib import Path

import pytest
from matplotlib.image import imread

from rumibot.assets import PANEL_IMAGE_FILENAME, panel_image
from rumibot.config import load_settings
from rumibot.database import Database
from rumibot.suggestions.chart import render_vote_chart, vote_shares
from rumibot.suggestions.cog import SuggestionCog
from rumibot.suggestions.models import Suggestion, SuggestionState, VoteChoice
from rumibot.suggestions.repository import SuggestionRepository
from rumibot.suggestions.views import (
    DecisionModal,
    SuggestionAdminView,
    SuggestionPanelView,
    SuggestionPublicView,
    SuggestionSubmitModal,
    final_public_view,
)


@pytest.fixture
async def repository(tmp_path: Path) -> SuggestionRepository:
    database = Database(tmp_path / "rumibot.sqlite3")
    await database.connect()
    yield SuggestionRepository(database)
    await database.close()


async def test_suggestion_lifecycle_and_final_votes(
    repository: SuggestionRepository,
) -> None:
    suggestion = await repository.create(
        author_id=10,
        author_name="Autor",
        anonymous=True,
        notify_validation=True,
        title="Mejora",
        description="Una idea",
    )

    assert suggestion.code == "S-0001"
    assert suggestion.public_name == "Anónimo"
    assert suggestion.state is SuggestionState.PENDING

    assert await repository.transition(
        code=suggestion.code,
        expected=SuggestionState.PENDING,
        state=SuggestionState.VALID,
        staff_id=20,
        staff_display_name="Staff",
    )
    assert await repository.add_vote(suggestion.code, 30, VoteChoice.YES)
    assert not await repository.add_vote(suggestion.code, 30, VoteChoice.NO)
    assert await repository.add_vote(suggestion.code, 31, VoteChoice.NO)
    assert await repository.vote_counts(suggestion.code) == (1, 1)
    assert await repository.add_report(suggestion.code, 40)
    assert not await repository.add_report(suggestion.code, 40)
    assert await repository.add_report(suggestion.code, 41)
    assert await repository.report_count(suggestion.code) == 2

    assert await repository.transition(
        code=suggestion.code,
        expected=SuggestionState.VALID,
        state=SuggestionState.ACCEPTED,
        staff_id=20,
        staff_display_name="Equipo de RUMI",
        reason="Se implementara",
        staff_response="La incorporaremos en la proxima version.",
    )
    assert not await repository.add_vote(suggestion.code, 32, VoteChoice.YES)


async def test_suggestion_cannot_skip_validation(
    repository: SuggestionRepository,
) -> None:
    suggestion = await repository.create(
        author_id=10,
        author_name="Autor",
        anonymous=False,
        notify_validation=False,
        title="Mejora",
        description="Una idea",
    )

    assert not await repository.transition(
        code=suggestion.code,
        expected=SuggestionState.VALID,
        state=SuggestionState.ACCEPTED,
        staff_id=20,
        staff_display_name="Staff",
        reason="No",
        staff_response="No",
    )


def test_vote_chart_is_png() -> None:
    chart = render_vote_chart(7, 3)

    assert chart.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(chart) > 400
    assert chart[25] == 6

    image = imread(io.BytesIO(chart), format="png")
    assert image.shape[1] == 1200
    assert image[0, 0, 3] < 0.05

    opaque_rows = [y for y in range(image.shape[0]) if (image[y, :, 3] > 0.8).any()]
    assert opaque_rows == list(range(min(opaque_rows), max(opaque_rows) + 1))
    assert len(opaque_rows) <= 30

    center_y = opaque_rows[len(opaque_rows) // 2]
    top_y = min(opaque_rows)
    center_opaque = [x for x in range(image.shape[1]) if image[center_y, x, 3] > 0.8]
    top_opaque = [x for x in range(image.shape[1]) if image[top_y, x, 3] > 0.8]
    assert min(top_opaque) > min(center_opaque) + 2
    assert max(image[center_y, min(center_opaque), :3]) > 0.15

    bar_left = min(center_opaque)
    bar_right = max(center_opaque)
    yes_pixel = image[center_y, bar_left + int((bar_right - bar_left) * 0.3), :3]
    no_pixel = image[center_y, bar_left + int((bar_right - bar_left) * 0.85), :3]
    assert yes_pixel[1] > yes_pixel[0]
    assert no_pixel[0] > no_pixel[1]


def test_vote_shares_always_sum_to_100() -> None:
    assert vote_shares(7, 3) == (70, 30)
    assert vote_shares(1, 6) == (14, 86)
    assert vote_shares(0, 0) == (50, 50)


def test_suggestion_views_use_components_v2() -> None:
    cog = SuggestionCog(load_settings(), Database(Path("data/test.sqlite3")))
    suggestion = Suggestion(
        id=1,
        code="S-0001",
        author_id=10,
        author_name="Autor",
        public_name="Autor",
        anonymous=False,
        notify_validation=False,
        title="Titulo",
        description="Descripcion",
        state=SuggestionState.PENDING,
        reason=None,
        duplicate_code=None,
        staff_id=None,
        staff_display_name=None,
        staff_response=None,
        log_channel_id=None,
        log_message_id=None,
        public_channel_id=None,
        public_message_id=None,
        created_at="2026-09-27 12:00:00",
    )

    panel = SuggestionPanelView(cog)
    admin = SuggestionAdminView(cog, suggestion, yes_votes=3, no_votes=1, reports=2)
    public = SuggestionPublicView(cog, suggestion)

    assert panel.is_persistent()
    assert admin.is_persistent()
    assert public.is_persistent()

    panel_components = panel.to_components()
    assert [component["type"] for component in panel_components] == [12, 17, 1]
    assert panel_components[1]["accent_color"] == 0xF2E243
    assert panel_components[0]["items"][0]["media"]["url"] == (
        f"attachment://{PANEL_IMAGE_FILENAME}"
    )
    assert all(
        component.get("divider") is True
        for component in panel_components[1]["components"]
        if component["type"] == 14
    )

    admin_components = admin.to_components()
    assert [component["type"] for component in admin_components] == [17, 1]
    assert [child["type"] for child in admin_components[0]["components"]] == [
        10,
        10,
        14,
        10,
        14,
        10,
    ]
    assert "Votos" in admin_components[0]["components"][-1]["content"]
    assert all(
        component.get("divider") is True
        for component in admin_components[0]["components"]
        if component["type"] == 14
    )

    public_components = public.to_components()
    assert [component["type"] for component in public_components] == [17, 1]
    assert [child["type"] for child in public_components[0]["components"]] == [
        10,
        10,
        14,
        10,
        14,
        9,
    ]
    assert public_components[0]["components"][5]["accessory"]["style"] == 4
    assert all(
        component.get("divider") is True
        for component in public_components[0]["components"]
        if component["type"] == 14
    )
    assert [button["style"] for button in public_components[1]["components"]] == [2, 2]

    image = panel_image()
    assert image.filename == PANEL_IMAGE_FILENAME
    image.close()


def test_submission_modal_uses_selects_and_labels() -> None:
    cog = SuggestionCog(load_settings(), Database(Path("data/test.sqlite3")))
    modal = SuggestionSubmitModal(cog)
    components = modal.to_components()

    assert [component["type"] for component in components] == [18, 18, 18, 18]
    assert [component["component"]["type"] for component in components] == [3, 4, 4, 3]


def test_admin_view_clips_large_text_to_components_limit() -> None:
    cog = SuggestionCog(load_settings(), Database(Path("data/test.sqlite3")))
    suggestion = Suggestion(
        id=1,
        code="S-0001",
        author_id=10,
        author_name="Autor",
        public_name="Autor",
        anonymous=False,
        notify_validation=False,
        title="Titulo",
        description=("linea\n" * 500) + "fin",
        state=SuggestionState.INVALID,
        reason="respuesta " * 400,
        duplicate_code=None,
        staff_id=20,
        staff_display_name="Staff",
        staff_response=None,
        log_channel_id=None,
        log_message_id=None,
        public_channel_id=None,
        public_message_id=None,
        created_at="2026-09-27 12:00:00",
    )

    view = SuggestionAdminView(cog, suggestion, yes_votes=3, no_votes=1, reports=2)

    assert view.content_length() <= 4000
    assert "…" in view.to_components()[0]["components"][3]["content"]


def test_decision_modal_uses_signature_select() -> None:
    cog = SuggestionCog(load_settings(), Database(Path("data/test.sqlite3")))
    modal = DecisionModal(cog, "S-0001", SuggestionState.ACCEPTED)
    components = modal.to_components()

    assert [component["type"] for component in components] == [18, 18]
    assert [component["component"]["type"] for component in components] == [4, 3]
    assert [option["value"] for option in components[1]["component"]["options"]] == [
        "name",
        "team",
    ]


def test_final_public_view_renders_chart_as_media_gallery() -> None:
    suggestion = Suggestion(
        id=1,
        code="S-0001",
        author_id=10,
        author_name="Autor",
        public_name="Autor",
        anonymous=False,
        notify_validation=False,
        title="Titulo",
        description="Descripcion",
        state=SuggestionState.ACCEPTED,
        reason=None,
        duplicate_code=None,
        staff_id=20,
        staff_display_name="Equipo de RUMI",
        staff_response="Se implementara.",
        log_channel_id=None,
        log_message_id=None,
        public_channel_id=None,
        public_message_id=None,
        created_at="2026-09-27 12:00:00",
    )
    cog = SuggestionCog(load_settings(), Database(Path("data/test.sqlite3")))
    view, file = final_public_view(cog, suggestion, render_vote_chart(3, 1), 3, 1)
    components = view.to_components()

    assert [component["type"] for component in components] == [17]
    assert [child["type"] for child in components[0]["components"]] == [
        10,
        10,
        14,
        10,
        14,
        10,
        12,
    ]
    assert components[0]["components"][-1]["items"][0]["media"]["url"] == (
        "attachment://votos-S-0001.png"
    )
    assert all(
        component.get("divider") is True
        for component in components[0]["components"]
        if component["type"] == 14
    )
    assert components[0]["accent_color"] == 0x16A34A
    assert view.content_length() <= 4000
    assert all(component["type"] != 13 for component in components)
    file.close()
