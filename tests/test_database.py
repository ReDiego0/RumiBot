from __future__ import annotations

from pathlib import Path

import pytest

from rumibot.database import Database, resolve_database_path


def test_resolve_database_path_uses_project_root_for_relative_paths() -> None:
    path = resolve_database_path("data/test.sqlite3")

    assert path.name == "test.sqlite3"
    assert path.parent.name == "data"
    assert path.is_absolute()


@pytest.mark.asyncio
async def test_database_creates_schema_and_panel_table(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "rumibot.sqlite3"
    database = Database(path)

    await database.connect()

    assert database.connected is True
    cursor = await database.connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
    )
    tables = {row[0] for row in await cursor.fetchall()}
    await cursor.close()

    assert path.exists()
    assert {"panels", "schema_version", "suggestions", "suggestion_reports"} <= tables
    await database.close()


@pytest.mark.asyncio
async def test_database_connect_is_idempotent(tmp_path: Path) -> None:
    database = Database(tmp_path / "rumibot.sqlite3")

    await database.connect()
    connection = database.connection
    await database.connect()

    assert database.connection is connection
    await database.close()
