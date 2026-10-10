from __future__ import annotations

import discord

from rumibot.common import BRAND, DANGER, SUCCESS, card, notice_view


def test_card_uses_brand_accent_and_text_display() -> None:
    container = card("-# RUMI\n> ## Título\n> Mensaje")
    payload = container.to_component_dict()

    assert payload["type"] == discord.ComponentType.container.value
    assert payload["accent_color"] == BRAND
    assert [child["type"] for child in payload["components"]] == [
        discord.ComponentType.text_display.value
    ]


def test_notice_view_uses_semantic_accent() -> None:
    view = notice_view("Algo salió bien", accent=SUCCESS)
    payload = view.to_components()[0]

    assert payload["accent_color"] == SUCCESS
    assert "Algo salió bien" in payload["components"][0]["content"]


def test_notice_view_supports_danger_accent() -> None:
    view = notice_view("No tienes permisos", accent=DANGER)

    assert view.to_components()[0]["accent_color"] == DANGER
    assert view.total_children_count <= 40
    assert view.content_length() <= 4000
