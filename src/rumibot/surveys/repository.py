from __future__ import annotations

from datetime import UTC, datetime

from rumibot.database import Database
from rumibot.surveys.models import (
    Survey,
    SurveyField,
    SurveyMode,
    SurveyOption,
    SurveyResponse,
    SurveyState,
)


class SurveyRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def create(
        self,
        *,
        author_id: int,
        author_name: str,
        public_name: str,
        question: str,
        mode: SurveyMode,
        closes_at: str | None,
        audience_size: int,
        options: tuple[str, ...] = (),
        fields: tuple[str, ...] = (),
    ) -> Survey:
        cursor = await self.database.connection.execute(
            """
            INSERT INTO surveys (
                author_id, author_name, public_name, question, mode, state,
                closes_at, audience_size
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                author_id,
                author_name,
                public_name,
                question,
                mode,
                SurveyState.OPEN,
                closes_at,
                audience_size,
            ),
        )
        survey_id = cursor.lastrowid
        await cursor.close()
        code = f"E-{survey_id:04d}"
        await self.database.connection.execute(
            "UPDATE surveys SET code = ? WHERE id = ?", (code, survey_id)
        )
        for position, label in enumerate(options):
            await self.database.connection.execute(
                "INSERT INTO survey_options (survey_id, position, label) VALUES (?, ?, ?)",
                (survey_id, position, label),
            )
        for position, prompt in enumerate(fields):
            await self.database.connection.execute(
                "INSERT INTO survey_fields (survey_id, position, prompt) VALUES (?, ?, ?)",
                (survey_id, position, prompt),
            )
        await self.database.connection.commit()
        survey = await self.get_by_id(survey_id)
        if survey is None:
            raise RuntimeError("No se pudo recuperar la encuesta creada")
        return survey

    async def get_by_id(self, survey_id: int) -> Survey | None:
        cursor = await self.database.connection.execute(
            "SELECT * FROM surveys WHERE id = ?", (survey_id,)
        )
        row = await cursor.fetchone()
        await cursor.close()
        return _to_survey(row) if row else None

    async def get_by_code(self, code: str) -> Survey | None:
        cursor = await self.database.connection.execute(
            "SELECT * FROM surveys WHERE code = ?", (code.strip().upper(),)
        )
        row = await cursor.fetchone()
        await cursor.close()
        return _to_survey(row) if row else None

    async def active(self) -> list[Survey]:
        cursor = await self.database.connection.execute(
            "SELECT * FROM surveys WHERE state = ? ORDER BY id", (SurveyState.OPEN,)
        )
        rows = await cursor.fetchall()
        await cursor.close()
        return [_to_survey(row) for row in rows]

    async def expired(self, now: str) -> list[Survey]:
        cursor = await self.database.connection.execute(
            """SELECT * FROM surveys
               WHERE state = ? AND closes_at IS NOT NULL AND closes_at <= ?""",
            (SurveyState.OPEN, now),
        )
        rows = await cursor.fetchall()
        await cursor.close()
        return [_to_survey(row) for row in rows]

    async def options(self, survey_id: int) -> tuple[SurveyOption, ...]:
        cursor = await self.database.connection.execute(
            "SELECT id, position, label FROM survey_options WHERE survey_id = ? ORDER BY position",
            (survey_id,),
        )
        rows = await cursor.fetchall()
        await cursor.close()
        return tuple(SurveyOption(row["position"], row["label"], row["id"]) for row in rows)

    async def fields(self, survey_id: int) -> tuple[SurveyField, ...]:
        cursor = await self.database.connection.execute(
            "SELECT position, prompt FROM survey_fields WHERE survey_id = ? ORDER BY position",
            (survey_id,),
        )
        rows = await cursor.fetchall()
        await cursor.close()
        return tuple(SurveyField(row["position"], row["prompt"]) for row in rows)

    async def set_messages(
        self,
        code: str,
        *,
        message_channel_id: int,
        message_id: int,
        control_channel_id: int,
        control_message_id: int,
        response_thread_id: int | None,
    ) -> None:
        await self.database.connection.execute(
            """UPDATE surveys SET message_channel_id = ?, message_id = ?,
               control_channel_id = ?, control_message_id = ?, response_thread_id = ?
               WHERE code = ?""",
            (
                message_channel_id,
                message_id,
                control_channel_id,
                control_message_id,
                response_thread_id,
                code.upper(),
            ),
        )
        await self.database.connection.commit()

    async def set_audience_size(self, survey_id: int, audience_size: int) -> None:
        await self.database.connection.execute(
            "UPDATE surveys SET audience_size = ? WHERE id = ?",
            (audience_size, survey_id),
        )
        await self.database.connection.commit()

    async def vote(self, code: str, user_id: int, option_id: int) -> bool:
        survey = await self.get_by_code(code)
        if survey is None or survey.state is not SurveyState.OPEN:
            return False
        await self.database.connection.execute(
            """INSERT INTO survey_votes (survey_id, user_id, option_id)
               VALUES (?, ?, ?)
               ON CONFLICT(survey_id, user_id) DO UPDATE SET
               option_id = excluded.option_id, updated_at = CURRENT_TIMESTAMP""",
            (survey.id, user_id, option_id),
        )
        await self.database.connection.commit()
        return True

    async def has_vote(self, survey_id: int, user_id: int) -> bool:
        cursor = await self.database.connection.execute(
            "SELECT 1 FROM survey_votes WHERE survey_id = ? AND user_id = ?",
            (survey_id, user_id),
        )
        row = await cursor.fetchone()
        await cursor.close()
        return row is not None

    async def vote_counts(self, survey_id: int) -> tuple[tuple[int, int], ...]:
        cursor = await self.database.connection.execute(
            """SELECT option_id, COUNT(*) AS count FROM survey_votes
               WHERE survey_id = ? GROUP BY option_id""",
            (survey_id,),
        )
        rows = await cursor.fetchall()
        await cursor.close()
        return tuple((row["option_id"], row["count"]) for row in rows)

    async def save_answers(
        self,
        code: str,
        user_id: int,
        author_name: str,
        answers: tuple[str, ...],
    ) -> SurveyResponse | None:
        survey = await self.get_by_code(code)
        if survey is None or survey.state is not SurveyState.OPEN:
            return None
        await self.database.connection.execute(
            "DELETE FROM survey_answers WHERE survey_id = ? AND user_id = ? AND field_index >= ?",
            (survey.id, user_id, len(answers)),
        )
        for index, body in enumerate(answers):
            await self.database.connection.execute(
                """INSERT INTO survey_answers
                   (survey_id, user_id, field_index, body)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(survey_id, user_id, field_index) DO UPDATE SET body = excluded.body""",
                (survey.id, user_id, index, body),
            )
        await self.database.connection.execute(
            """INSERT INTO survey_votes (survey_id, user_id, option_id)
               VALUES (?, ?, NULL)
               ON CONFLICT(survey_id, user_id) DO UPDATE SET updated_at = CURRENT_TIMESTAMP""",
            (survey.id, user_id),
        )
        await self.database.connection.commit()
        return SurveyResponse(user_id, author_name, tuple(enumerate(answers)), None)

    async def participation(self, survey_id: int) -> int:
        cursor = await self.database.connection.execute(
            "SELECT COUNT(*) AS count FROM survey_votes WHERE survey_id = ? AND option_id IS NULL",
            (survey_id,),
        )
        row = await cursor.fetchone()
        await cursor.close()
        return row["count"]

    async def response(self, survey_id: int, user_id: int) -> SurveyResponse | None:
        cursor = await self.database.connection.execute(
            """SELECT field_index, body, thread_message_id FROM survey_answers
               WHERE survey_id = ? AND user_id = ? ORDER BY field_index""",
            (survey_id, user_id),
        )
        rows = await cursor.fetchall()
        await cursor.close()
        if not rows:
            return None
        return SurveyResponse(
            user_id,
            "",
            tuple((row["field_index"], row["body"]) for row in rows),
            rows[0]["thread_message_id"],
        )

    async def set_thread_message(self, survey_id: int, user_id: int, message_id: int) -> None:
        await self.database.connection.execute(
            """UPDATE survey_answers SET thread_message_id = ?
               WHERE survey_id = ? AND user_id = ?""",
            (message_id, survey_id, user_id),
        )
        await self.database.connection.commit()

    async def close(
        self, code: str, *, closed_by_id: int | None, closed_by_name: str | None
    ) -> bool:
        cursor = await self.database.connection.execute(
            """UPDATE surveys SET state = ?, closed_at = ?, closed_by_id = ?, closed_by_name = ?
               WHERE code = ? AND state = ?""",
            (
                SurveyState.CLOSED,
                datetime.now(UTC).replace(tzinfo=None).isoformat(sep=" "),
                closed_by_id,
                closed_by_name,
                code.upper(),
                SurveyState.OPEN,
            ),
        )
        changed = cursor.rowcount > 0
        await cursor.close()
        await self.database.connection.commit()
        return changed

    async def cancel(self, code: str) -> bool:
        cursor = await self.database.connection.execute(
            "UPDATE surveys SET state = ? WHERE code = ? AND state = ?",
            (SurveyState.CANCELLED, code.upper(), SurveyState.OPEN),
        )
        changed = cursor.rowcount > 0
        await cursor.close()
        await self.database.connection.commit()
        return changed


def _to_survey(row) -> Survey:
    return Survey(
        id=row["id"],
        code=row["code"],
        author_id=row["author_id"],
        author_name=row["author_name"],
        public_name=row["public_name"],
        question=row["question"],
        mode=SurveyMode(row["mode"]),
        state=SurveyState(row["state"]),
        closes_at=row["closes_at"],
        closed_at=row["closed_at"],
        closed_by_id=row["closed_by_id"],
        closed_by_name=row["closed_by_name"],
        audience_size=row["audience_size"],
        message_channel_id=row["message_channel_id"],
        message_id=row["message_id"],
        control_channel_id=row["control_channel_id"],
        control_message_id=row["control_message_id"],
        response_thread_id=row["response_thread_id"],
        created_at=row["created_at"],
    )
