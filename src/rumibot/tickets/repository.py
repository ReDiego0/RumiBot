from __future__ import annotations

from rumibot.database import Database
from rumibot.tickets.models import Ticket, TicketAnswer, TicketCategory, TicketState


class TicketRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def create(
        self,
        *,
        category: TicketCategory,
        opener_id: int,
        opener_name: str,
        answers: tuple[TicketAnswer, ...],
    ) -> Ticket:
        cursor = await self.database.connection.execute(
            "INSERT INTO tickets (code, category, opener_id, opener_name, state) VALUES (?, ?, ?, ?, ?)",
            ("pending", category, opener_id, opener_name, TicketState.OPEN),
        )
        ticket_id = cursor.lastrowid
        await cursor.close()
        code = f"T-{ticket_id:04d}"
        await self.database.connection.execute(
            "UPDATE tickets SET code = ? WHERE id = ?", (code, ticket_id)
        )
        for answer in answers:
            await self.database.connection.execute(
                "INSERT INTO ticket_answers (ticket_id, position, prompt, body) VALUES (?, ?, ?, ?)",
                (ticket_id, answer.position, answer.prompt, answer.body),
            )
        await self.database.connection.commit()
        ticket = await self.get_by_id(ticket_id)
        if ticket is None:
            raise RuntimeError("No se pudo recuperar el ticket creado")
        return ticket

    async def get_by_id(self, ticket_id: int) -> Ticket | None:
        cursor = await self.database.connection.execute(
            "SELECT * FROM tickets WHERE id = ?", (ticket_id,)
        )
        row = await cursor.fetchone()
        await cursor.close()
        return _ticket(row) if row else None

    async def get_by_code(self, code: str) -> Ticket | None:
        cursor = await self.database.connection.execute(
            "SELECT * FROM tickets WHERE code = ?", (code.upper().strip(),)
        )
        row = await cursor.fetchone()
        await cursor.close()
        return _ticket(row) if row else None

    async def open_for_user(self, user_id: int) -> Ticket | None:
        cursor = await self.database.connection.execute(
            "SELECT * FROM tickets WHERE opener_id = ? AND state = ? ORDER BY id DESC LIMIT 1",
            (user_id, TicketState.OPEN),
        )
        row = await cursor.fetchone()
        await cursor.close()
        return _ticket(row) if row else None

    async def active(self) -> tuple[Ticket, ...]:
        cursor = await self.database.connection.execute(
            "SELECT * FROM tickets WHERE state = ? ORDER BY id", (TicketState.OPEN,)
        )
        rows = await cursor.fetchall()
        await cursor.close()
        return tuple(_ticket(row) for row in rows)

    async def answers(self, ticket_id: int) -> tuple[TicketAnswer, ...]:
        cursor = await self.database.connection.execute(
            "SELECT position, prompt, body FROM ticket_answers WHERE ticket_id = ? ORDER BY position",
            (ticket_id,),
        )
        rows = await cursor.fetchall()
        await cursor.close()
        return tuple(TicketAnswer(int(row[0]), row[1], row[2]) for row in rows)

    async def set_channel(self, code: str, channel_id: int, control_message_id: int) -> None:
        await self.database.connection.execute(
            "UPDATE tickets SET channel_id = ?, control_message_id = ?, updated_at = CURRENT_TIMESTAMP WHERE code = ?",
            (channel_id, control_message_id, code.upper().strip()),
        )
        await self.database.connection.commit()

    async def claim(self, code: str, staff_id: int, staff_name: str) -> bool:
        cursor = await self.database.connection.execute(
            "UPDATE tickets SET claimed_by_id = ?, claimed_by_name = ?, claimed_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP "
            "WHERE code = ? AND state = ? AND claimed_by_id IS NULL",
            (staff_id, staff_name, code.upper().strip(), TicketState.OPEN),
        )
        changed = cursor.rowcount == 1
        await cursor.close()
        await self.database.connection.commit()
        return changed

    async def set_action(
        self,
        code: str,
        *,
        sanction_detail: str | None = None,
        decision: str | None = None,
        decision_reason: str | None = None,
        purchase_note: str | None = None,
    ) -> bool:
        cursor = await self.database.connection.execute(
            "UPDATE tickets SET sanction_detail = COALESCE(?, sanction_detail), decision = COALESCE(?, decision), "
            "decision_reason = COALESCE(?, decision_reason), purchase_note = COALESCE(?, purchase_note), updated_at = CURRENT_TIMESTAMP "
            "WHERE code = ? AND state = ?",
            (
                sanction_detail,
                decision,
                decision_reason,
                purchase_note,
                code.upper().strip(),
                TicketState.OPEN,
            ),
        )
        changed = cursor.rowcount == 1
        await cursor.close()
        await self.database.connection.commit()
        return changed

    async def close(self, code: str, *, staff_id: int, staff_name: str, reason: str) -> bool:
        cursor = await self.database.connection.execute(
            "UPDATE tickets SET state = ?, closed_at = CURRENT_TIMESTAMP, closed_by_id = ?, closed_by_name = ?, "
            "close_reason = ?, updated_at = CURRENT_TIMESTAMP WHERE code = ? AND state = ?",
            (
                TicketState.CLOSED,
                staff_id,
                staff_name,
                reason,
                code.upper().strip(),
                TicketState.OPEN,
            ),
        )
        changed = cursor.rowcount == 1
        await cursor.close()
        await self.database.connection.commit()
        return changed

    async def set_log_message(self, code: str, message_id: int) -> None:
        await self.database.connection.execute(
            "UPDATE tickets SET log_message_id = ?, updated_at = CURRENT_TIMESTAMP WHERE code = ?",
            (message_id, code.upper().strip()),
        )
        await self.database.connection.commit()

    async def get_panel(self) -> tuple[int, int] | None:
        cursor = await self.database.connection.execute(
            "SELECT channel_id, message_id FROM panels WHERE key = 'tickets'"
        )
        row = await cursor.fetchone()
        await cursor.close()
        return (int(row[0]), int(row[1])) if row else None

    async def set_panel(self, channel_id: int, message_id: int) -> None:
        await self.database.connection.execute(
            "INSERT INTO panels (key, channel_id, message_id) VALUES ('tickets', ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET channel_id = excluded.channel_id, message_id = excluded.message_id, "
            "updated_at = CURRENT_TIMESTAMP",
            (channel_id, message_id),
        )
        await self.database.connection.commit()


def _ticket(row) -> Ticket:
    return Ticket(
        id=int(row["id"]),
        code=row["code"],
        category=TicketCategory(row["category"]),
        opener_id=int(row["opener_id"]),
        opener_name=row["opener_name"],
        channel_id=row["channel_id"],
        control_message_id=row["control_message_id"],
        state=TicketState(row["state"]),
        claimed_by_id=row["claimed_by_id"],
        claimed_by_name=row["claimed_by_name"],
        close_reason=row["close_reason"],
        log_message_id=row["log_message_id"],
        sanction_detail=row["sanction_detail"],
        decision=row["decision"],
        decision_reason=row["decision_reason"],
        purchase_note=row["purchase_note"],
        created_at=row["created_at"],
        claimed_at=row["claimed_at"],
        closed_at=row["closed_at"],
        closed_by_name=row["closed_by_name"],
    )
