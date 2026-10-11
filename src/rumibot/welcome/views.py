from __future__ import annotations

import discord
from discord import ui

from rumibot.common import SUCCESS, quote

SUGGESTION_PANEL_CHANNEL = 1548901003733106738
WELCOME_ACCENT = 0x981D1C

INTRO = (
    "RUMI Network es una network de Minecraft con varios minijuegos custom y una "
    "modalidad de Survival en constante evolución. En este mensaje encontrarás los "
    "canales más importantes del servidor y qué puedes encontrar en cada uno."
)

WELCOME_CHANNELS: tuple[tuple[str, int, str], ...] = (
    (
        "Anuncios",
        1548902147721269269,
        (
            "Canal oficial donde la administración publica avisos relevantes sobre el estado "
            "de los servidores y otros asuntos de interés general."
        ),
    ),
    (
        "Reglamento",
        1548900843678335029,
        "Documento con las normas de convivencia de Discord y las reglas vigentes en la network.",
    ),
    (
        "Tickets",
        1548901973980479580,
        (
            "Panel con distintas categorías de soporte. Al seleccionar una se abre un "
            "formulario y se crea un canal privado en el que recibirás asistencia "
            "personalizada por parte del staff."
        ),
    ),
    (
        "Encuestas",
        1548901088659247175,
        "Espacio donde el staff publica encuestas para conocer la opinión de la comunidad.",
    ),
    (
        "Sugerencias",
        1551287810672033943,
        (
            "Canal donde se publican las sugerencias aprobadas y se someten a votación. "
            "Para {crear_sugerencia}, acceda al panel correspondiente."
        ),
    ),
    (
        "Información",
        1548901869215154286,
        (
            "Foro en el que la administración publica documentación detallada sobre los "
            "distintos sistemas, a modo de base de conocimientos."
        ),
    ),
    (
        "Eventos",
        1548911220751343686,
        (
            "Canal donde la administración anuncia los próximos eventos y sus recompensas, "
            "con especial atención a las colaboraciones con streamers y al lanzamiento de "
            "nuevas modalidades."
        ),
    ),
    (
        "Soporte comunitario",
        1548902062983479376,
        "Foro de ayuda donde los usuarios de la comunidad pueden resolver sus dudas entre ellos.",
    ),
)


def _link(guild_id: int, channel_id: int) -> ui.Button:
    return ui.Button(
        label="Ir al canal",
        style=discord.ButtonStyle.link,
        url=f"https://discord.com/channels/{guild_id}/{channel_id}",
    )


def welcome_view(guild_id: int, image: discord.File | None = None) -> ui.LayoutView:
    view = ui.LayoutView(timeout=None)
    if image is not None:
        gallery = ui.MediaGallery()
        gallery.add_item(
            media=f"attachment://{image.filename}",
            description="Bienvenida a RUMI Network",
        )
        view.add_item(gallery)

    suggestion_link = (
        f"[crear sugerencia](https://discord.com/channels/{guild_id}/{SUGGESTION_PANEL_CHANNEL})"
    )
    children: list[ui.Item] = [
        ui.TextDisplay(INTRO),
        ui.Separator(spacing=discord.SeparatorSpacing.large),
    ]
    for label, channel_id, description in WELCOME_CHANNELS:
        text = quote(f"**{label}**\n{description.format(crear_sugerencia=suggestion_link)}")
        children.append(
            ui.Section(
                ui.TextDisplay(text),
                accessory=_link(guild_id, channel_id),
            )
        )
    view.add_item(ui.Container(*children, accent_colour=discord.Colour(WELCOME_ACCENT)))
    return view


def join_notice(member: discord.Member, *, welcome_channel_id: int) -> ui.LayoutView:
    view = ui.LayoutView(timeout=None)
    section = ui.Section(
        ui.TextDisplay(f"¡Bienvenido/a a RUMI Network, {member.mention}!"),
        accessory=ui.Thumbnail(member.display_avatar.url, description=member.display_name),
    )
    button = ui.Button(
        label="Ver introducción",
        style=discord.ButtonStyle.link,
        url=f"https://discord.com/channels/{member.guild.id}/{welcome_channel_id}",
    )
    view.add_item(
        ui.Container(section, ui.ActionRow(button), accent_colour=discord.Colour(SUCCESS))
    )
    return view
