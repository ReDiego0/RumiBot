from __future__ import annotations

from rumibot.database import Database


class WelcomeRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def get_panel(self) -> tuple[int, int] | None:
        cursor = await self.database.connection.execute(
            "SELECT channel_id, message_id FROM panels WHERE key = 'welcome'"
        )
        row = await cursor.fetchone()
        await cursor.close()
        return (int(row[0]), int(row[1])) if row else None

    async def set_panel(self, channel_id: int, message_id: int) -> None:
        await self.database.connection.execute(
            "INSERT INTO panels (key, channel_id, message_id) VALUES ('welcome', ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET channel_id = excluded.channel_id, "
            "message_id = excluded.message_id, updated_at = CURRENT_TIMESTAMP",
            (channel_id, message_id),
        )
        await self.database.connection.commit()
