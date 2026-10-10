from __future__ import annotations

import sqlite3

from rumibot.database import Database
from rumibot.suggestions.models import Suggestion, SuggestionState, VoteChoice


class SuggestionRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def create(
        self,
        *,
        author_id: int,
        author_name: str,
        anonymous: bool,
        notify_validation: bool,
        title: str,
        description: str,
    ) -> Suggestion:
        cursor = await self.database.connection.execute(
            """
            INSERT INTO suggestions (
                author_id, author_name, public_name, anonymous, notify_validation,
                title, description, state
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                author_id,
                author_name,
                "Anónimo" if anonymous else author_name,
                int(anonymous),
                int(notify_validation),
                title,
                description,
                SuggestionState.PENDING,
            ),
        )
        suggestion_id = cursor.lastrowid
        await cursor.close()
        code = f"S-{suggestion_id:04d}"
        await self.database.connection.execute(
            "UPDATE suggestions SET code = ? WHERE id = ?", (code, suggestion_id)
        )
        await self.database.connection.commit()
        suggestion = await self.get_by_id(suggestion_id)
        if suggestion is None:
            raise RuntimeError("No se pudo recuperar la sugerencia creada")
        return suggestion

    async def get_by_id(self, suggestion_id: int) -> Suggestion | None:
        cursor = await self.database.connection.execute(
            "SELECT * FROM suggestions WHERE id = ?", (suggestion_id,)
        )
        row = await cursor.fetchone()
        await cursor.close()
        return _to_suggestion(row) if row else None

    async def get_by_code(self, code: str) -> Suggestion | None:
        cursor = await self.database.connection.execute(
            "SELECT * FROM suggestions WHERE code = ?", (code.upper().strip(),)
        )
        row = await cursor.fetchone()
        await cursor.close()
        return _to_suggestion(row) if row else None

    async def transition(
        self,
        *,
        code: str,
        expected: SuggestionState | tuple[SuggestionState, ...],
        state: SuggestionState,
        staff_id: int,
        staff_display_name: str,
        reason: str | None = None,
        duplicate_code: str | None = None,
        staff_response: str | None = None,
    ) -> bool:
        expected_states = expected if isinstance(expected, tuple) else (expected,)
        placeholders = ", ".join("?" for _ in expected_states)
        cursor = await self.database.connection.execute(
            f"""
            UPDATE suggestions
            SET state = ?, reason = ?, duplicate_code = ?, staff_id = ?,
                staff_display_name = ?, staff_response = ?, updated_at = CURRENT_TIMESTAMP
            WHERE code = ? AND state IN ({placeholders})
            """,
            (
                state,
                reason,
                duplicate_code,
                staff_id,
                staff_display_name,
                staff_response,
                code.upper().strip(),
                *expected_states,
            ),
        )
        changed = cursor.rowcount == 1
        await cursor.close()
        await self.database.connection.commit()
        return changed

    async def set_messages(
        self,
        *,
        code: str,
        log_channel_id: int | None = None,
        log_message_id: int | None = None,
        public_channel_id: int | None = None,
        public_message_id: int | None = None,
    ) -> None:
        await self.database.connection.execute(
            """
            UPDATE suggestions
            SET log_channel_id = COALESCE(?, log_channel_id),
                log_message_id = COALESCE(?, log_message_id),
                public_channel_id = COALESCE(?, public_channel_id),
                public_message_id = COALESCE(?, public_message_id),
                updated_at = CURRENT_TIMESTAMP
            WHERE code = ?
            """,
            (
                log_channel_id,
                log_message_id,
                public_channel_id,
                public_message_id,
                code.upper().strip(),
            ),
        )
        await self.database.connection.commit()

    async def add_vote(self, code: str, user_id: int, vote: VoteChoice) -> bool:
        try:
            await self.database.connection.execute(
                "INSERT INTO suggestion_votes (suggestion_id, user_id, vote) "
                "SELECT id, ?, ? FROM suggestions WHERE code = ? AND state IN (?, ?)",
                (
                    user_id,
                    vote,
                    code.upper().strip(),
                    SuggestionState.VALID,
                    SuggestionState.UNDECIDED,
                ),
            )
        except sqlite3.IntegrityError:
            return False
        cursor = await self.database.connection.execute("SELECT changes()")
        changed = (await cursor.fetchone())[0] == 1
        await cursor.close()
        await self.database.connection.commit()
        return changed

    async def vote_counts(self, code: str) -> tuple[int, int]:
        cursor = await self.database.connection.execute(
            """
            SELECT
                COALESCE(SUM(vote = 'yes'), 0),
                COALESCE(SUM(vote = 'no'), 0)
            FROM suggestion_votes
            WHERE suggestion_id = (SELECT id FROM suggestions WHERE code = ?)
            """,
            (code.upper().strip(),),
        )
        row = await cursor.fetchone()
        await cursor.close()
        return int(row[0]), int(row[1])

    async def add_report(self, code: str, reporter_id: int) -> bool:
        try:
            await self.database.connection.execute(
                "INSERT INTO suggestion_reports (suggestion_id, reporter_id) "
                "SELECT id, ? FROM suggestions WHERE code = ? AND state IN (?, ?)",
                (
                    reporter_id,
                    code.upper().strip(),
                    SuggestionState.VALID,
                    SuggestionState.UNDECIDED,
                ),
            )
        except sqlite3.IntegrityError:
            return False
        cursor = await self.database.connection.execute("SELECT changes()")
        changed = (await cursor.fetchone())[0] == 1
        await cursor.close()
        await self.database.connection.commit()
        return changed

    async def report_count(self, code: str) -> int:
        cursor = await self.database.connection.execute(
            """
            SELECT COUNT(*) FROM suggestion_reports
            WHERE suggestion_id = (SELECT id FROM suggestions WHERE code = ?)
            """,
            (code.upper().strip(),),
        )
        row = await cursor.fetchone()
        await cursor.close()
        return int(row[0])

    async def set_panel(self, key: str, channel_id: int, message_id: int) -> None:
        await self.database.connection.execute(
            """
            INSERT INTO panels (key, channel_id, message_id)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                channel_id = excluded.channel_id,
                message_id = excluded.message_id,
                updated_at = CURRENT_TIMESTAMP
            """,
            (key, channel_id, message_id),
        )
        await self.database.connection.commit()

    async def active_suggestions(self) -> list[Suggestion]:
        cursor = await self.database.connection.execute(
            """
            SELECT * FROM suggestions
            WHERE state IN (?, ?, ?) AND (log_message_id IS NOT NULL OR public_message_id IS NOT NULL)
            """,
            (SuggestionState.PENDING, SuggestionState.VALID, SuggestionState.UNDECIDED),
        )
        rows = await cursor.fetchall()
        await cursor.close()
        return [_to_suggestion(row) for row in rows]


def _to_suggestion(row: sqlite3.Row) -> Suggestion:
    return Suggestion(
        id=row["id"],
        code=row["code"],
        author_id=row["author_id"],
        author_name=row["author_name"],
        public_name=row["public_name"],
        anonymous=bool(row["anonymous"]),
        notify_validation=bool(row["notify_validation"]),
        title=row["title"],
        description=row["description"],
        state=SuggestionState(row["state"]),
        reason=row["reason"],
        duplicate_code=row["duplicate_code"],
        staff_id=row["staff_id"],
        staff_display_name=row["staff_display_name"],
        staff_response=row["staff_response"],
        log_channel_id=row["log_channel_id"],
        log_message_id=row["log_message_id"],
        public_channel_id=row["public_channel_id"],
        public_message_id=row["public_message_id"],
        created_at=row["created_at"],
    )
