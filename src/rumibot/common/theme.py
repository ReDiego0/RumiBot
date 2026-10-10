from __future__ import annotations

import discord

BRAND = 0xF2E243
NEUTRAL = BRAND
SUCCESS = 0x16A34A
DANGER = 0xDC2626
BRAND_HEX = "#F2E243"
TEXT_HEX = "#808080"
TRACK_HEX = "#5C5F66"
SUCCESS_HEX = "#16A34A"
DANGER_HEX = "#DC2626"


def colour(value: int) -> discord.Colour:
    return discord.Colour(value)
