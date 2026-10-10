from __future__ import annotations

from collections.abc import Awaitable, Callable
from io import BytesIO
from typing import TYPE_CHECKING

import discord
from discord import ui

from rumibot.common import BRAND, clip, quote
from rumibot.surveys.models import Survey, SurveyField, SurveyMode, SurveyOption

if TYPE_CHECKING:
    from rumibot.surveys.cog import SurveyCog

ButtonHandler = Callable[[discord.Interaction], Awaitable[None]]


class CallbackButton(ui.Button):
    def __init__(self, *, handler: ButtonHandler, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._handler = handler

    async def callback(self, interaction: discord.Interaction) -> None:
        await self._handler(interaction)


def _button(
    *, label: str, custom_id: str, handler: ButtonHandler, style=discord.ButtonStyle.secondary
) -> CallbackButton:
    return CallbackButton(label=label, custom_id=custom_id, style=style, handler=handler)


def _timestamp(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(discord.utils.parse_time(value).timestamp())
    except AttributeError, ValueError, TypeError:
        return None


def _header(survey: Survey, *, closed: bool = False) -> tuple[ui.TextDisplay, ui.TextDisplay]:
    status = " · Cerrada" if closed else ""
    close = f" · Cierra: <t:{_timestamp(survey.closes_at)}:R>" if survey.closes_at else ""
    return (
        ui.TextDisplay(f"-# {survey.code}{status}"),
        ui.TextDisplay(f"**Creada por:** {survey.public_name}{close}\n\n> ## {survey.question}"),
    )


class SurveyCreateModal(ui.Modal, title="Nueva encuesta"):
    def __init__(self, cog: SurveyCog) -> None:
        super().__init__(timeout=300)
        self.cog = cog
        self.question_input = ui.TextInput(
            custom_id="rumi:surveys:question",
            placeholder="Escribe la pregunta de la encuesta",
            max_length=300,
        )
        self.identity_select = ui.Select(
            custom_id="rumi:surveys:identity",
            placeholder="Elige el autor público",
            options=[
                discord.SelectOption(label="Equipo RUMI", value="team", default=True),
                discord.SelectOption(label="Mi nombre", value="name"),
            ],
        )
        self.mode_select = ui.Select(
            custom_id="rumi:surveys:mode",
            placeholder="Elige cómo responderán",
            options=[
                discord.SelectOption(label="Alternativas", value="choices", default=True),
                discord.SelectOption(label="Respuesta abierta", value="open"),
            ],
        )
        self.duration_select = ui.Select(
            custom_id="rumi:surveys:duration",
            placeholder="Elige la duración",
            options=[
                discord.SelectOption(label="1 hora", value="1h", default=True),
                discord.SelectOption(label="6 horas", value="6h"),
                discord.SelectOption(label="12 horas", value="12h"),
                discord.SelectOption(label="24 horas", value="24h"),
                discord.SelectOption(label="3 días", value="3d"),
                discord.SelectOption(label="1 semana", value="1w"),
                discord.SelectOption(label="Sin cierre automático", value="none"),
            ],
        )
        self.add_item(ui.Label(text="Pregunta", component=self.question_input))
        self.add_item(ui.Label(text="Autor público", component=self.identity_select))
        self.add_item(ui.Label(text="Modo de respuesta", component=self.mode_select))
        self.add_item(ui.Label(text="Duración", component=self.duration_select))

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.prepare_survey(
            interaction,
            question=self.question_input.value.strip(),
            identity=self.identity_select.values[0],
            mode=SurveyMode(self.mode_select.values[0]),
            duration=self.duration_select.values[0],
        )


class ConfigureSurveyView(ui.LayoutView):
    def __init__(self, cog: SurveyCog, user_id: int) -> None:
        super().__init__(timeout=300)
        self.add_item(
            ui.Container(
                ui.TextDisplay("-# Configuración de encuesta"),
                ui.Separator(),
                ui.TextDisplay("> Pulsa el botón para definir las respuestas."),
                accent_colour=discord.Colour(BRAND),
            )
        )
        self.add_item(
            ui.ActionRow(
                _button(
                    label="Configurar respuestas",
                    custom_id=f"rumi:surveys:configure:{user_id}",
                    handler=lambda interaction: cog.open_configuration(interaction),
                )
            )
        )


class SurveyOptionsModal(ui.Modal, title="Alternativas de encuesta"):
    def __init__(self, cog: SurveyCog, count: int = 5) -> None:
        super().__init__(timeout=300)
        self.cog = cog
        self.inputs: list[ui.TextInput] = []
        for index in range(count):
            field = ui.TextInput(
                custom_id=f"rumi:surveys:option:{index}",
                placeholder=f"Alternativa {index + 1}",
                max_length=80,
                required=False,
            )
            self.inputs.append(field)
            self.add_item(ui.Label(text=f"Alternativa {index + 1}", component=field))

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.finish_survey(
            interaction,
            tuple(field.value.strip() for field in self.inputs if field.value.strip()),
            (),
        )


class SurveyFieldsModal(ui.Modal, title="Preguntas abiertas"):
    def __init__(self, cog: SurveyCog, count: int = 5) -> None:
        super().__init__(timeout=300)
        self.cog = cog
        self.inputs: list[ui.TextInput] = []
        for index in range(count):
            field = ui.TextInput(
                custom_id=f"rumi:surveys:field:{index}",
                placeholder=f"Texto de la pregunta {index + 1}",
                style=discord.TextStyle.paragraph,
                max_length=500,
                required=False,
            )
            self.inputs.append(field)
            self.add_item(ui.Label(text=f"Campo {index + 1}", component=field))

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.finish_survey(
            interaction,
            (),
            tuple(field.value.strip() for field in self.inputs if field.value.strip()),
        )


class OpenResponseModal(ui.Modal, title="Responder encuesta"):
    def __init__(
        self,
        cog: SurveyCog,
        code: str,
        fields: tuple[SurveyField, ...],
        values: tuple[str, ...],
    ) -> None:
        super().__init__(timeout=300)
        self.cog = cog
        self.code = code
        self.inputs: list[ui.TextInput] = []
        for field, value in zip(fields, values, strict=False):
            input_field = ui.TextInput(
                custom_id=f"rumi:surveys:answer:{field.position}",
                placeholder=field.prompt,
                style=discord.TextStyle.paragraph,
                max_length=1000,
                default=value,
            )
            self.inputs.append(input_field)
            self.add_item(ui.Label(text=clip(field.prompt, 45), component=input_field))

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.submit_open_response(
            interaction,
            self.code,
            tuple(input_field.value.strip() for input_field in self.inputs),
        )


class SurveyPublicView(ui.LayoutView):
    def __init__(
        self,
        cog: SurveyCog,
        survey: Survey,
        options: tuple[SurveyOption, ...],
        fields: tuple[SurveyField, ...],
    ) -> None:
        super().__init__(timeout=None)
        self.cog = cog
        header_code, header = _header(survey)
        body = [header_code, header, ui.Separator(spacing=discord.SeparatorSpacing.large)]
        if survey.mode is SurveyMode.OPEN:
            body.append(ui.TextDisplay("> Pulsa **Responder** para contestar los campos."))
        else:
            body.append(ui.TextDisplay("> Elige una alternativa para registrar tu voto."))
        body.append(ui.Separator(spacing=discord.SeparatorSpacing.large))
        self.add_item(ui.Container(*body, accent_colour=discord.Colour(BRAND)))
        if survey.mode is SurveyMode.OPEN:
            buttons = [
                _button(
                    label="Responder",
                    custom_id=f"rumi:surveys:{survey.code}:answer",
                    handler=lambda interaction: cog.open_response(interaction, survey.code),
                )
            ]
        else:
            buttons = [
                _button(
                    label=option.label,
                    custom_id=f"rumi:surveys:{survey.code}:vote:{option.position}",
                    handler=lambda interaction, option_id=option.option_id: cog.vote(
                        interaction, survey.code, option_id
                    ),
                )
                for option in options
            ]
        self.add_item(ui.ActionRow(*buttons))


class SurveyControlView(ui.LayoutView):
    def __init__(
        self,
        cog: SurveyCog,
        survey: Survey,
        options: tuple[SurveyOption, ...],
        fields: tuple[SurveyField, ...],
        counts: tuple[int, ...],
        participation: int,
        *,
        closed: bool = False,
    ) -> None:
        super().__init__(timeout=None)
        header_code, header = _header(survey)
        if survey.mode is SurveyMode.CHOICES:
            lines = "\n".join(
                f"> **{option.label}:** `{counts[index] if index < len(counts) else 0}`"
                for index, option in enumerate(options)
            )
        else:
            lines = f"> **Respuestas recibidas:** `{participation}`"
        if survey.response_thread_id:
            lines += f"\n> **Respuestas:** <#{survey.response_thread_id}>"
        self.add_item(
            ui.Container(
                header_code,
                header,
                ui.Separator(spacing=discord.SeparatorSpacing.large),
                ui.TextDisplay(quote(lines)),
                ui.Separator(spacing=discord.SeparatorSpacing.large),
                ui.TextDisplay("-# Control privado de la encuesta"),
                accent_colour=discord.Colour(BRAND),
            )
        )
        if not closed:
            self.add_item(
                ui.ActionRow(
                    _button(
                        label="Cerrar encuesta",
                        custom_id=f"rumi:surveys:{survey.code}:close",
                        handler=lambda interaction: cog.close_survey(interaction, survey.code),
                        style=discord.ButtonStyle.danger,
                    )
                )
            )


def result_view(
    survey: Survey,
    options: tuple[SurveyOption, ...],
    counts: tuple[int, ...],
    fields: tuple[SurveyField, ...],
    participation: int,
    chart: bytes,
) -> tuple[ui.LayoutView, discord.File]:
    file = discord.File(BytesIO(chart), filename=f"encuesta-{survey.code}.png")
    header_code, header = _header(survey, closed=True)
    total = sum(counts) if survey.mode is SurveyMode.CHOICES else survey.audience_size or 0
    if survey.mode is SurveyMode.CHOICES:
        result = "**Resultados**\n" + "\n".join(
            f"**{option.label}:** `{count}` ({round(count / total * 100) if total else 0}%)"
            for option, count in zip(options, counts, strict=False)
        )
    else:
        result = (
            f"**Participación:** `{participation}` de `{survey.audience_size or 0}` "
            f"({round(participation / total * 100) if total else 0}%)"
        )
    view = ui.LayoutView(timeout=None)
    gallery = ui.MediaGallery()
    gallery.add_item(media=file, description=f"Resultados de {survey.code}")
    view.add_item(
        ui.Container(
            header_code,
            header,
            ui.Separator(spacing=discord.SeparatorSpacing.large),
            ui.TextDisplay(result),
            gallery,
            accent_colour=discord.Colour(BRAND),
        )
    )
    return view, file


def response_view(
    author_id: int, fields: tuple[SurveyField, ...], answers: tuple[str, ...]
) -> ui.LayoutView:
    lines = [f"-# <@{author_id}> · <t:{int(discord.utils.utcnow().timestamp())}:F>"]
    for field, answer in zip(fields, answers, strict=False):
        lines.append(f"**{field.prompt}**\n{quote(answer, limit=900)}")
    view = ui.LayoutView(timeout=None)
    view.add_item(
        ui.Container(ui.TextDisplay("\n\n".join(lines)), accent_colour=discord.Colour(BRAND))
    )
    return view
