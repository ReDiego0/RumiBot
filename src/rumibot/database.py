from __future__ import annotations

import sqlite3
from pathlib import Path

import aiosqlite

from rumibot.config import PROJECT_ROOT

MIGRATIONS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS panels (
        key TEXT PRIMARY KEY,
        channel_id INTEGER NOT NULL,
        message_id INTEGER NOT NULL,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS suggestions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE,
        author_id INTEGER NOT NULL,
        author_name TEXT NOT NULL,
        public_name TEXT NOT NULL,
        anonymous INTEGER NOT NULL,
        notify_validation INTEGER NOT NULL,
        title TEXT NOT NULL,
        description TEXT NOT NULL,
        state TEXT NOT NULL,
        reason TEXT,
        duplicate_code TEXT,
        staff_id INTEGER,
        staff_display_name TEXT,
        staff_response TEXT,
        log_channel_id INTEGER,
        log_message_id INTEGER,
        public_channel_id INTEGER,
        public_message_id INTEGER,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS suggestion_votes (
        suggestion_id INTEGER NOT NULL REFERENCES suggestions(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL,
        vote TEXT NOT NULL CHECK (vote IN ('yes', 'no')),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (suggestion_id, user_id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS suggestion_reports (
        suggestion_id INTEGER NOT NULL REFERENCES suggestions(id) ON DELETE CASCADE,
        reporter_id INTEGER NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (suggestion_id, reporter_id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS surveys (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE,
        author_id INTEGER NOT NULL,
        author_name TEXT NOT NULL,
        public_name TEXT NOT NULL,
        question TEXT NOT NULL,
        mode TEXT NOT NULL CHECK (mode IN ('choices', 'open')),
        state TEXT NOT NULL CHECK (state IN ('open', 'closed', 'cancelled')),
        closes_at TEXT,
        closed_at TEXT,
        closed_by_id INTEGER,
        closed_by_name TEXT,
        audience_size INTEGER,
        message_channel_id INTEGER,
        message_id INTEGER,
        control_channel_id INTEGER,
        control_message_id INTEGER,
        response_thread_id INTEGER,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS survey_options (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        survey_id INTEGER NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        label TEXT NOT NULL,
        UNIQUE (survey_id, position)
    );

    CREATE TABLE IF NOT EXISTS survey_votes (
        survey_id INTEGER NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL,
        option_id INTEGER REFERENCES survey_options(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (survey_id, user_id)
    );

    CREATE TABLE IF NOT EXISTS survey_fields (
        survey_id INTEGER NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        prompt TEXT NOT NULL,
        PRIMARY KEY (survey_id, position)
    );

    CREATE TABLE IF NOT EXISTS survey_answers (
        survey_id INTEGER NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL,
        field_index INTEGER NOT NULL,
        body TEXT NOT NULL,
        thread_message_id INTEGER,
        PRIMARY KEY (survey_id, user_id, field_index)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE,
        category TEXT NOT NULL,
        opener_id INTEGER NOT NULL,
        opener_name TEXT NOT NULL,
        channel_id INTEGER,
        control_message_id INTEGER,
        state TEXT NOT NULL CHECK (state IN ('open', 'closed')),
        claimed_by_id INTEGER,
        claimed_by_name TEXT,
        claimed_at TEXT,
        closed_at TEXT,
        closed_by_id INTEGER,
        closed_by_name TEXT,
        close_reason TEXT,
        log_message_id INTEGER,
        sanction_detail TEXT,
        decision TEXT,
        decision_reason TEXT,
        purchase_note TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS ticket_answers (
        ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        prompt TEXT NOT NULL,
        body TEXT NOT NULL,
        PRIMARY KEY (ticket_id, position)
    );
    """,
)


def resolve_database_path(database_path: str) -> Path:
    path = Path(database_path)
    return path if path.is_absolute() else PROJECT_ROOT / path


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._connection: aiosqlite.Connection | None = None

    @property
    def connection(self) -> aiosqlite.Connection:
        if self._connection is None:
            raise RuntimeError("La base de datos no está conectada")
        return self._connection

    @property
    def connected(self) -> bool:
        return self._connection is not None

    async def connect(self) -> None:
        if self._connection is not None:
            return

        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = await aiosqlite.connect(self.path)
        self._connection.row_factory = sqlite3.Row
        await self.connection.execute("PRAGMA foreign_keys = ON")
        await self.connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)"
        )

        cursor = await self.connection.execute("SELECT MAX(version) FROM schema_version")
        row = await cursor.fetchone()
        current_version = row[0] or 0
        await cursor.close()

        for version, migration in enumerate(MIGRATIONS, start=1):
            if version <= current_version:
                continue
            await self.connection.executescript(migration)
            await self.connection.execute(
                "INSERT INTO schema_version (version) VALUES (?)", (version,)
            )

        await self.connection.commit()

    async def close(self) -> None:
        if self._connection is None:
            return
        await self._connection.close()
        self._connection = None
