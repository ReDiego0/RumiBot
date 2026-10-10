from __future__ import annotations

import logging
from typing import Any

import pytest

from rumibot import __main__ as entrypoint


class FakeBot:
    def __init__(self) -> None:
        self.run_kwargs: dict[str, Any] = {}
        self.token: str | None = None

    def run(self, token: str, **kwargs: Any) -> None:
        self.token = token
        self.run_kwargs = kwargs


@pytest.fixture
def fake_bot(monkeypatch: pytest.MonkeyPatch) -> FakeBot:
    bot = FakeBot()
    monkeypatch.setattr(entrypoint, "create_bot", lambda settings: bot)
    monkeypatch.setattr(entrypoint, "load_secrets", lambda *a, **k: {"DISCORD_TOKEN": "token"})
    monkeypatch.setattr(logging, "basicConfig", lambda **kwargs: None)
    return bot


def test_main_disables_library_log_handler(fake_bot: FakeBot) -> None:
    entrypoint.main()

    assert fake_bot.token == "token"
    assert fake_bot.run_kwargs["log_handler"] is None
