from __future__ import annotations

import discord
import pytest

from rumibot.cogs.ping import build_ping_view


def test_ping_view_uses_components_v2() -> None:
    view = build_ping_view(42.4, 87.6)

    assert view.has_components_v2() is True


def test_ping_view_serializes_styled_container() -> None:
    view = build_ping_view(42.4, 87.6)

    components = view.to_components()

    assert [component["type"] for component in components] == [
        discord.ComponentType.container.value
    ]

    children = components[0]["components"]

    assert [child["type"] for child in children] == [discord.ComponentType.text_display.value]
    assert "42" in children[0]["content"]
    assert "88" in children[0]["content"]
    assert components[0]["accent_color"] == 0xF2E243


def test_ping_view_respects_component_budget() -> None:
    view = build_ping_view(1.0, 1.0)

    assert view.total_children_count <= 40
    assert view.content_length() <= 4000


@pytest.mark.parametrize("gateway_ms, rest_ms", [(0.0, 0.0), (999.9, 1234.5)])
def test_ping_view_accepts_boundary_latencies(gateway_ms: float, rest_ms: float) -> None:
    view = build_ping_view(gateway_ms, rest_ms)

    assert view.children
