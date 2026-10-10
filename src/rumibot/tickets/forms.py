from __future__ import annotations

from rumibot.tickets.models import TicketCategory, TicketField

TICKET_FIELDS: dict[TicketCategory, tuple[TicketField, ...]] = {
    TicketCategory.SUPPORT: (
        TicketField("Asunto", short=True),
        TicketField("Descripción de la consulta"),
    ),
    TicketCategory.PLAYER_REPORT: (
        TicketField("Nombre del jugador", short=True),
        TicketField("Motivo"),
        TicketField("Pruebas (enlace o descripción)"),
    ),
    TicketCategory.BUG_REPORT: (
        TicketField("Qué falló", short=True),
        TicketField("Dónde ocurre", short=True),
        TicketField("Cómo reproducirlo"),
    ),
    TicketCategory.STAFF_APPLICATION: (
        TicketField("Motivo"),
        TicketField("Experiencia"),
    ),
    TicketCategory.PURCHASES: (
        TicketField("Compra o concepto", short=True),
        TicketField("Descripción del problema"),
        TicketField("Evidencia de pago", required=False),
    ),
}

CATEGORY_SLUGS = {
    TicketCategory.SUPPORT: "soporte",
    TicketCategory.PLAYER_REPORT: "reporte-jugador",
    TicketCategory.BUG_REPORT: "reporte-bug",
    TicketCategory.STAFF_APPLICATION: "postulacion",
    TicketCategory.PURCHASES: "compras",
}


def fields_for(category: TicketCategory) -> tuple[TicketField, ...]:
    return TICKET_FIELDS[category]
