"""Solar Manager: components/calendario.py (refactorizacion sin cambios de reglas)."""

from dash import html
from services.agenda import day_agenda
from services.fechas import hoy, to_date
from services.formatos import txt
from components.comunes import opener, table, empty

def day_rows(d):
    a = day_agenda(d)
    rows = []
    for r in a.itertuples():
        buttons = [
            opener(
                "client",
                f"{r.id_cliente}|{r.id_visita}",
                txt(r.nombre_completo),
                "link",
            )
        ]
        ops = []
        if r.estado in ["Confirmada", "Agendada"]:
            ops = [
                opener("reschedule", r.id_visita, "Reagendar", outline=True),
                opener("cancel", r.id_visita, "Cancelar", "danger", outline=True),
            ]
            if to_date(r.fecha) <= hoy():
                ops.append(
                    opener(
                        "maintenance",
                        f"{r.id_cliente}|{r.id_visita}",
                        "Registrar mantención",
                        "success",
                    )
                )
        rows.append(
            [
                r.hora,
                f"{r.duracion_min} min",
                buttons[0],
                r.motivo,
                r.estado,
                html.Div(ops, className="d-flex flex-wrap gap-1"),
            ]
        )
    return (
        table(["Hora", "Duración", "Cliente", "Motivo", "Estado", "Acciones"], rows)
        if rows
        else empty("No hay visitas registradas para este día.")
    )
