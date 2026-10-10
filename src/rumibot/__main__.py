from __future__ import annotations

import logging

from rumibot.bot import create_bot
from rumibot.config import load_secrets, load_settings


def main() -> None:
    settings = load_settings()
    secrets = load_secrets()

    logging.basicConfig(
        level=getattr(logging, settings.bot.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )

    create_bot(settings).run(secrets["DISCORD_TOKEN"], log_handler=None)


if __name__ == "__main__":
    main()
