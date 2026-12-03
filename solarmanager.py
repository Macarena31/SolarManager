# -*- coding: utf-8 -*-
"""Solar Manager | avance funcional (datos sintéticos).
Ejecutar desde el repositorio: python solarmanager.py
CSV de origen: ingenieria_datos/datos_sinteticos/
SQLite local: solarmanager_integrado.db (se inicializa una sola vez).
"""

from datetime import date, datetime, timedelta
from pathlib import Path
from contextlib import contextmanager, closing
import calendar
import sqlite3
import sys
import pandas as pd
import numpy as np

from config import (
    ROOT,
    DATA,
    DB,
    CORTE,
    INICIO,
    FIN,
    GREEN,
    COLORS,
    HORARIOS,
    MESES,
    FILES,
)
from database import (
    connection,
    read,
    read_filtered,
    init_db,
    new_id,
    insert,
    event,
    get_client,
)
from services.fechas import hoy, to_date
from services.formatos import as_num, txt, fmt
from services.alertas import active_alerts, alert_view
from services.mantenimientos import sync_maintenance, register_maintenance
from services.agenda import minutes, hhmm, check_slot, book, visit_change, day_agenda
from services.contactos import register_contact
from services.clientes import cartera, add_client
from services.perfiles import actualizar, direccion


# ---------- Datos y reglas de negocio (independientes de Dash) ----------


# ---------- Interfaz Dash ----------
# Los imports se dejan aquí para que la lógica de datos pueda probarse por separado.
if "--check-data" in sys.argv:
    init_db()
    print(
        "Clientes:",
        len(read("clientes")),
        " | Monitoreo:",
        len(read("monitoreo")),
        " | Alertas activas:",
        len(active_alerts()),
    )
    raise SystemExit(0)

from dash import Dash, Input, Output, State, ALL, MATCH, dcc, html, ctx, no_update
import dash_bootstrap_components as dbc
import plotly.express as px
import plotly.graph_objects as go

from components.comunes import (
    action,
    opener,
    field,
    options,
    client_options,
    panel,
    title,
    kpi,
    badge,
    table,
    empty,
)
from components.mapas import mapa_frame
from components.comunes import link_cliente, link_direccion
from components.graficos import stylefig, energy_fig
from components.recomendaciones import (
    page_recommendations,
    recommendations_content,
    exploration_panel,
    exploration_content,
)
from services.gestion_recomendaciones import guardar_decision
from components.calendario import day_rows
from components.modales import nav_back, client_modal, client_tab, render_modal_content
from recursos_locales import VENDOR, local_or_remote
from flask import send_from_directory

app = Dash(
    __name__,
    external_stylesheets=[local_or_remote("bootstrap.min.css", dbc.themes.BOOTSTRAP)],
    suppress_callback_exceptions=True,
    title="Solar Manager",
)


@app.server.route("/solar-static/<path:filename>")
def solar_static(filename):
    return send_from_directory(VENDOR, filename, max_age=86400)


def page_home():
    c = cartera()
    a = active_alerts()
    ag = read("agenda")
    op = a[a["origen"].eq("Monitoreo energético")]
    prev = a[a["origen"].eq("Mantenimiento preventivo")]
    future = ag[
        ag["estado"].eq("Confirmada") & ag["fecha"].astype(str).str[:10].ge(str(hoy()))
    ].sort_values(["fecha", "hora"])
    upcoming = future.head(6).merge(
        c[["id_cliente", "nombre_completo"]], on="id_cliente", how="left"
    )
    urgent = c[c["nivel"].isin(["Alta", "Media", "Baja"])].head(8)
    counts = a.groupby(["tipo_alerta", "prioridad"]).size().reset_index(name="cantidad")
    fig = (
        px.bar(
            counts,
            x="cantidad",
            y="tipo_alerta",
            color="prioridad",
            orientation="h",
            color_discrete_map=COLORS,
            labels={"cantidad": "Alertas", "tipo_alerta": "", "prioridad": "Prioridad"},
        )
        if len(counts)
        else go.Figure().add_annotation(text="Sin alertas activas", showarrow=False)
    )
    return [
        title(
            "Panel general",
        ),
        dbc.Row(
            [
                kpi("Instalaciones", len(c), "Cartera residencial"),
                kpi(
                    "Alertas operacionales",
                    len(op),
                    f"{int(op.prioridad.eq('Alta').sum())} de prioridad alta",
                ),
                kpi("Mantenciones pendientes", len(prev), "Vencidas o próximas"),
                kpi("Visitas confirmadas", len(future), "Agenda futura"),
            ],
            className="g-3 mb-3",
        ),
        dbc.Row(
            [
                dbc.Col(
                    panel(
                        [
                            html.H5("Alertas activas"),
                            dcc.Graph(
                                figure=stylefig(fig), config={"displayModeBar": False}
                            ),
                        ]
                    ),
                    lg=7,
                ),
                dbc.Col(
                    panel(
                        [
                            html.H5("Próximas visitas"),
                            table(
                                ["Fecha", "Cliente", "Hora"],
                                [
                                    [
                                        txt(r.fecha),
                                        link_cliente(
                                            r.id_cliente,
                                            r.nombre_completo,
                                            f"home|{r.id_visita}",
                                        ),
                                        r.hora,
                                    ]
                                    for r in upcoming.itertuples()
                                ],
                            )
                            if not upcoming.empty
                            else empty(),
                        ]
                    ),
                    lg=5,
                ),
            ],
            className="g-3 mb-3",
        ),
        panel(
            [
                html.H5("Clientes que requieren atención"),
                table(
                    ["Cliente", "Comuna", "Prioridad", "Alertas"],
                    [
                        [
                            link_cliente(r.id_cliente, r.nombre_completo, f"home2"),
                            r.comuna,
                            badge(r.nivel),
                            r.n_alertas,
                        ]
                        for r in urgent.itertuples()
                    ],
                ),
            ]
        ),
    ]


def page_clients():
    c = read("clientes")
    return [
        title("Clientes", "Cartera y fichas individuales."),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            dcc.Dropdown(
                                id="client-search",
                                options=[
                                    {
                                        "label": f"{r.nombre_completo} · {r.id_cliente} · {r.comuna}",
                                        "value": r.id_cliente,
                                    }
                                    for r in c.sort_values(
                                        "nombre_completo"
                                    ).itertuples()
                                ],
                                placeholder="Escribe nombre, apellido o identificador",
                                searchable=True,
                                clearable=True,
                            ),
                            md=6,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id="client-town",
                                options=options(sorted(c.comuna.dropna().unique())),
                                placeholder="Todas las comunas",
                            ),
                            md=4,
                        ),
                        dbc.Col(
                            opener(
                                "add",
                                "new",
                                "＋ Gestión de clientes",
                                "success",
                                className="w-100",
                            ),
                            md=2,
                        ),
                    ],
                    className="g-2",
                ),
                html.Div(id="client-list", className="mt-3"),
            ]
        ),
    ]


def client_list(search=None, town=None):
    c = cartera()
    if town:
        c = c[c.comuna.eq(town)]
    if search:
        q = str(search).strip()
        c = c[
            c.nombre_completo.str.contains(q, case=False, regex=False, na=False)
            | c.id_cliente.str.contains(q, case=False, regex=False, na=False)
        ]
    if c.empty:
        return empty("No se encontraron clientes.")
    return table(
        [
            "Cliente",
            "Dirección referencial",
            "Paneles",
            "Potencia (kW)",
            "Prioridad",
            "Ficha",
        ],
        [
            [
                link_cliente(r.id_cliente, r.nombre_completo, f"name"),
                link_direccion(
                    r.id_instalacion,
                    direccion(r.calle, r.numero_sintetico, r.comuna),
                    "cartera",
                ),
                txt(r.cantidad_paneles),
                fmt(r.potencia_instalacion_kw, 2),
                badge(r.nivel),
                opener("client", r.id_cliente, "Ver ficha", outline=True),
            ]
            for r in c.itertuples()
        ],
    )


def page_diagnostic():
    c = cartera()
    p = c.copy()
    p["nivel_num"] = p["nivel"].map(
        {"Alta": 4, "Media": 3, "Baja": 2, "Sin alertas": 1}
    )
    p = p.sort_values(["nivel_num", "perdida_7d"], ascending=[True, True])
    fig = px.bar(
        p,
        x="nivel_num",
        y="nombre_completo",
        color="nivel",
        orientation="h",
        color_discrete_map=COLORS,
        labels={"nivel_num": "Nivel", "nombre_completo": "", "nivel": "Prioridad"},
        hover_data=["n_alertas"],
        custom_data=["id_cliente"],
    )
    fig.update_xaxes(
        tickvals=[1, 2, 3, 4],
        ticktext=["Sin alertas", "Baja", "Media", "Alta"],
        range=[0, 4.3],
    )
    return [
        title(
            "Diagnóstico",
            "Prioridad basada en las alertas detectadas, no en un índice arbitrario.",
        ),
        panel(
            [
                html.Div(
                    [badge(k) for k in ["Alta", "Media", "Baja", "Sin alertas"]],
                    className="d-flex flex-wrap gap-2 mb-2",
                ),
                dcc.Graph(
                    id={"type": "client-graph", "scope": "diagnostic"},
                    figure=stylefig(fig, max(440, len(p) * 18)),
                    config={"displayModeBar": False},
                ),
                html.Small(
                    "La pérdida de los últimos 7 días usa únicamente días con producción observada.",
                    className="muted",
                ),
            ],
            "mb-3",
        ),
        panel(
            table(
                ["Cliente", "Prioridad", "Pérdida 7 días", "Preventiva", "Alertas"],
                [
                    [
                        link_cliente(r.id_cliente, r.nombre_completo, "diagnostic"),
                        badge(r.nivel),
                        fmt(r.perdida_7d, 1, " %"),
                        txt(r.estado_preventivo),
                        r.n_alertas,
                    ]
                    for r in c.itertuples()
                ],
            )
        ),
    ]


def page_monitor():
    o = client_options()
    return [
        title(
            "Análisis energético",
            "Producción diaria esperada y observada simulada. Los datos faltantes se mantienen como vacíos.",
        ),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            dcc.Dropdown(
                                id="monitor-client",
                                options=o,
                                value=o[0]["value"] if o else None,
                                clearable=False,
                            ),
                            md=6,
                        ),
                        dbc.Col(
                            dcc.DatePickerRange(
                                id="monitor-range",
                                start_date=INICIO,
                                end_date=FIN,
                                min_date_allowed=INICIO,
                                max_date_allowed=FIN,
                                display_format="DD/MM/YYYY",
                            ),
                            md=6,
                        ),
                    ],
                    className="g-2",
                ),
                html.Div(id="monitor-content", className="mt-3"),
            ]
        ),
        exploration_panel(),
    ]


def monitor_content(cid, start, end):
    if not cid:
        return empty()
    c = get_client(cid)
    m = read_filtered(
        "monitoreo",
        installation=c["id_instalacion"],
        start=start or INICIO,
        end=str(end or FIN) + "T23:59:59",
    )
    m = m[m.fecha.astype(str).str[:10].between(str(start or INICIO), str(end or FIN))]
    v = m[m.energia_observada_kwh.notna()]
    loss = (
        100 * (1 - v.energia_observada_kwh.sum() / v.energia_esperada_kwh.sum())
        if len(v) and v.energia_esperada_kwh.sum() > 0
        else None
    )
    return [
        dbc.Row(
            [
                kpi(
                    "Observada",
                    fmt(v.energia_observada_kwh.sum() if len(v) else None, 1, " kWh"),
                ),
                kpi(
                    "Esperada comparable",
                    fmt(v.energia_esperada_kwh.sum() if len(v) else None, 1, " kWh"),
                ),
                kpi("Pérdida comparable", fmt(loss, 1, " %")),
                kpi("Días sin datos", int(m.energia_observada_kwh.isna().sum())),
            ],
            className="g-2 mb-2",
        ),
        dcc.Graph(figure=energy_fig(c["id_instalacion"], start, end, data=m)),
        link_cliente(cid, c["nombre_completo"], "monitor"),
        html.Div(
            link_direccion(
                c["id_instalacion"],
                direccion(c.get("calle"), c.get("numero_sintetico"), c.get("comuna")),
                "monitor",
            )
        ),
    ]


def map_content(town=None, level=None):
    c = cartera()
    if town:
        c = c[c.comuna.eq(town)]
    if level:
        c = c[c.nivel.eq(level)]
    c = c.dropna(subset=["lat", "lon"])
    if c.empty:
        return empty("No hay coordenadas para este filtro.")
    fig = px.scatter(
        c,
        x="lon",
        y="lat",
        color="nivel",
        color_discrete_map=COLORS,
        hover_name="nombre_completo",
        custom_data=["id_cliente"],
        labels={"lon": "Longitud", "lat": "Latitud", "nivel": "Prioridad"},
    )
    return [
        mapa_frame(c, "general"),
        html.Small(
            "Cartografía © OpenStreetMap contributors. Ubicaciones de referencia, no clientes reales.",
            className="muted",
        ),
        html.Details(
            [
                html.Summary(
                    "Vista alternativa de coordenadas (si no carga el mapa base)"
                ),
                dcc.Graph(
                    id={"type": "client-graph", "scope": "map"}, figure=stylefig(fig)
                ),
            ]
        ),
        table(
            ["Instalación", "Cliente", "Dirección referencial", "Prioridad"],
            [
                [
                    r.id_instalacion,
                    link_cliente(r.id_cliente, r.nombre_completo, "map-table"),
                    link_direccion(
                        r.id_instalacion,
                        direccion(r.calle, r.numero_sintetico, r.comuna),
                        "map-table",
                    ),
                    badge(r.nivel),
                ]
                for r in c.itertuples()
            ],
        ),
    ]


def page_map():
    return [
        title(
            "Mapa de instalaciones",
            "Ubicaciones de referencia y prioridad de atención.",
        ),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            dcc.Dropdown(
                                id="map-town",
                                options=options(
                                    sorted(read("clientes").comuna.dropna().unique())
                                ),
                                placeholder="Todas las comunas",
                            ),
                            md=6,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id="map-level",
                                options=options(COLORS),
                                placeholder="Todas las prioridades",
                            ),
                            md=6,
                        ),
                    ],
                    className="g-2 mb-3",
                ),
                html.Div(id="map-content"),
            ]
        ),
    ]


def page_alerts():
    return [
        title(
            "Alertas",
            "Distingue los problemas de generación y comunicación de los recordatorios preventivos.",
        ),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            dcc.Dropdown(
                                id="alert-filter",
                                options=options(["Activa", "No vigente", "Todas"]),
                                value="Activa",
                                clearable=False,
                            ),
                            md=4,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id="alert-origin",
                                options=options(
                                    ["Monitoreo energético", "Mantenimiento preventivo"]
                                ),
                                placeholder="Todos los orígenes",
                            ),
                            md=4,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id="alert-level",
                                options=options(["Alta", "Media", "Baja"]),
                                placeholder="Todas las prioridades",
                            ),
                            md=4,
                        ),
                    ],
                    className="g-2 mb-3",
                ),
                html.Div(id="alert-list"),
            ]
        ),
    ]


def alerts_content(status, origin, level):
    a = alert_view()
    if status and status != "Todas":
        a = a[a.estado.eq(status)]
    if origin:
        a = a[a.origen.eq(origin)]
    if level:
        a = a[a.prioridad.eq(level)]
    return (
        table(
            [
                "Cliente",
                "Alerta",
                "Detectada",
                "Prioridad",
                "Detección",
                "Gestión",
                "Acción",
            ],
            [
                [
                    link_cliente(
                        r.id_cliente, txt(r.nombre_completo), f"{r.id_alerta}"
                    ),
                    r.tipo_alerta,
                    r.fecha_deteccion,
                    badge(r.prioridad),
                    r.estado,
                    r.gestion,
                    opener("alert", r.id_alerta, "Gestionar", outline=True),
                ]
                for r in a.itertuples()
            ],
        )
        if len(a)
        else empty()
    )


def page_requests():
    c = cartera()
    a = active_alerts()
    c = c[c.id_cliente.isin(a.id_cliente)]
    contacts = (
        read("contactos")
        .merge(
            read("clientes")[["id_cliente", "nombre_completo"]],
            on="id_cliente",
            how="left",
        )
        .sort_values("fecha", ascending=False)
    )
    return [
        title(
            "Solicitudes y comunicaciones",
            "Preparar mensajes y registrar respuestas. No se envían mensajes reales en la demostración.",
        ),
        panel(
            [
                html.H5("Clientes con alertas activas"),
                table(
                    ["Cliente", "Prioridad", "Canales"],
                    [
                        [
                            link_cliente(r.id_cliente, r.nombre_completo, "requests"),
                            badge(r.nivel),
                            html.Div(
                                [
                                    opener(
                                        "contact",
                                        f"{r.id_cliente}|WhatsApp",
                                        "WhatsApp",
                                        "success",
                                        outline=True,
                                    ),
                                    opener(
                                        "contact",
                                        f"{r.id_cliente}|Correo",
                                        "Correo",
                                        "secondary",
                                        outline=True,
                                    ),
                                ],
                                className="d-flex gap-1 flex-wrap",
                            ),
                        ]
                        for r in c.itertuples()
                    ],
                ),
            ],
            "mb-3",
        ),
        panel(
            [
                html.H5("Historial de contactos"),
                table(
                    ["Fecha", "Cliente", "Canal", "Respuesta", "Nota"],
                    [
                        [
                            r.fecha,
                            link_cliente(
                                r.id_cliente,
                                txt(r.nombre_completo),
                                f"contact-{r.id_contacto}",
                            ),
                            r.canal,
                            r.respuesta,
                            txt(r.nota),
                        ]
                        for r in contacts.itertuples()
                    ],
                ),
            ]
        ),
    ]


def calendar_content(mode, anchor):
    d = to_date(anchor) or hoy()
    a = read("agenda")
    a = a.merge(
        read("clientes")[["id_cliente", "nombre_completo"]], on="id_cliente", how="left"
    )
    if mode == "Día":
        return [
            html.H5(f"{d:%d/%m/%Y}"),
            opener("day", str(d), "Abrir detalle del día", "success", className="mb-2"),
            table(
                ["Hora", "Cliente", "Estado"],
                [
                    [
                        r.hora,
                        link_cliente(
                            r.id_cliente,
                            txt(r.nombre_completo),
                            f"calendar-day-{r.id_visita}",
                        ),
                        r.estado,
                    ]
                    for r in day_agenda(d).itertuples()
                ],
            ),
        ]
    if mode == "Semana":
        first = d - timedelta(days=d.weekday())
        weeks = [[first + timedelta(days=i) for i in range(7)]]
    else:
        weeks = calendar.Calendar().monthdatescalendar(d.year, d.month)
    grid = [
        html.Div(
            [
                html.Div(x, className="weekday")
                for x in ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
            ],
            className="calendar-grid",
        )
    ]
    for week in weeks:
        cells = []
        for day in week:
            subset = a[a.fecha.astype(str).str[:10].eq(str(day))].sort_values("hora")
            entries = [
                html.Div(
                    [
                        html.Span(f"{r.hora} · "),
                        link_cliente(
                            r.id_cliente,
                            txt(r.nombre_completo),
                            f"calendar-{r.id_visita}",
                        ),
                    ],
                    className="day-event cancelled"
                    if r.estado == "Cancelada"
                    else "day-event",
                )
                for r in subset.head(3).itertuples()
            ]
            if len(subset) > 3:
                entries.append(html.Small(f"+{len(subset) - 3} visitas"))
            cells.append(
                html.Div(
                    [
                        html.Button(
                            str(day.day),
                            id={"type": "open-modal", "kind": "day", "key": str(day)},
                            n_clicks=0,
                            type="button",
                            className="calendar-day-link",
                            title="Abrir detalle del día",
                        ),
                        *entries,
                    ],
                    className="day-cell"
                    + (" other-month" if mode == "Mes" and day.month != d.month else "")
                    + (" current-day" if day == hoy() else ""),
                )
            )
        grid.append(html.Div(cells, className="calendar-grid"))
    return [
        html.H5(
            f"{MESES[d.month]} {d.year}"
            if mode == "Mes"
            else f"Semana {weeks[0][0]:%d/%m} – {weeks[0][-1]:%d/%m}"
        ),
        *grid,
    ]


def page_calendar():
    return [
        title(
            "Calendario",
            "Haz clic en un día para ampliar sus visitas, agendar, reagendar o cancelar.",
        ),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            dcc.RadioItems(
                                id="calendar-mode",
                                options=options(["Mes", "Semana", "Día"]),
                                value="Mes",
                                inline=True,
                                inputStyle={"marginRight": "5px"},
                                labelStyle={"marginRight": "15px"},
                            ),
                            md=5,
                        ),
                        dbc.Col(
                            dcc.DatePickerSingle(
                                id="calendar-anchor",
                                date=hoy(),
                                display_format="DD/MM/YYYY",
                            ),
                            md=4,
                        ),
                        dbc.Col(
                            dbc.Button(
                                "Hoy",
                                id="calendar-today",
                                color="secondary",
                                outline=True,
                                size="sm",
                            ),
                            md=3,
                        ),
                    ],
                    className="g-2 mb-3",
                ),
                html.Div(id="calendar-content"),
            ]
        ),
    ]


def page_optimization():
    return [
        title(
            "Planificación de jornada",
            "Propón una lista de visitas según prioridad y disponibilidad. No se reserva sin confirmación.",
        ),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                dbc.Label("Fecha"),
                                dcc.DatePickerSingle(
                                    id="opt-date",
                                    date=hoy() + timedelta(days=1),
                                    display_format="DD/MM/YYYY",
                                ),
                            ],
                            md=3,
                        ),
                        dbc.Col(
                            [
                                dbc.Label("Inicio del bloque"),
                                dbc.Input(id="opt-start", type="time", value="09:00"),
                            ],
                            md=3,
                        ),
                        dbc.Col(
                            [
                                dbc.Label("Fin del bloque"),
                                dbc.Input(id="opt-end", type="time", value="13:00"),
                            ],
                            md=3,
                        ),
                        dbc.Col(
                            [
                                dbc.Label("Duración (min)"),
                                dbc.Input(
                                    id="opt-duration",
                                    type="number",
                                    min=30,
                                    max=240,
                                    step=15,
                                    value=90,
                                ),
                            ],
                            md=3,
                        ),
                    ],
                    className="g-2",
                ),
                dbc.Button(
                    "Proponer jornada", id="opt-run", color="success", className="mt-3"
                ),
                html.Div(id="opt-results", className="mt-3"),
            ]
        ),
    ]


def plan(d, start, end, duration):
    try:
        d = to_date(d)
        s = minutes(start)
        e = minutes(end)
        dur = int(duration)
        if not d or d < hoy() or d.weekday() >= 5 or not 30 <= dur <= 240 or e <= s:
            raise ValueError("Revisa fecha, bloque y duración.")
        a = read("agenda")
        booked = set(
            a.loc[
                a.estado.isin(["Confirmada", "Agendada"])
                & a.fecha.astype(str).str[:10].ge(str(hoy())),
                "id_cliente",
            ]
        )
        c = cartera()
        c = c[c.n_alertas.gt(0) & ~c.id_cliente.isin(booked)]
        latest = (
            read("contactos")
            .sort_values(["fecha", "id_contacto"])
            .drop_duplicates("id_cliente", keep="last")
            .set_index("id_cliente")["respuesta"]
        )
        # No recomendar clientes que rechazaron la última solicitud.
        c = c[~c.id_cliente.map(latest).eq("Rechazada")]
        slots = []
        with connection() as con:
            t = s
            while t + dur <= e:
                try:
                    check_slot(con, d, hhmm(t), dur)
                    slots.append(t)
                    t += dur + 30
                except ValueError:
                    t += 15
        rows = []
        for r, t in zip(c.itertuples(), slots):
            key = f"{r.id_cliente}|{d}|{hhmm(t)}|{dur}"
            rows.append(
                [
                    hhmm(t),
                    hhmm(t + dur),
                    link_cliente(r.id_cliente, r.nombre_completo, "plan"),
                    r.comuna,
                    badge(r.nivel),
                    opener("schedule", key, "Coordinar visita", outline=True),
                ]
            )
        return [
            html.P(
                f"{len(rows)} propuestas · intervalo de 30 minutos entre propuestas; no se calcula una ruta.",
                className="muted",
            ),
            table(["Inicio", "Fin", "Cliente", "Comuna", "Prioridad", "Acción"], rows)
            if rows
            else empty("No hay candidatos o bloques disponibles."),
        ]
    except (ValueError, TypeError) as ex:
        return dbc.Alert(str(ex), color="warning")


def page_results():
    m = read("monitoreo")
    v = m[m.energia_observada_kwh.notna()].copy()
    v["mes"] = v.fecha.astype(str).str[:7]
    g = v.groupby("mes", as_index=False)[
        ["energia_esperada_kwh", "energia_observada_kwh"]
    ].sum()
    fig = go.Figure(
        [
            go.Bar(
                x=g.mes,
                y=g.energia_esperada_kwh,
                name="Esperada comparable",
                marker_color="#d9a441",
            ),
            go.Bar(
                x=g.mes, y=g.energia_observada_kwh, name="Observada", marker_color=GREEN
            ),
        ]
    )
    fig.update_layout(barmode="group")
    fig.update_yaxes(title="kWh")
    ag = read("agenda")
    ag["mes"] = ag.fecha.astype(str).str[:7]
    gr = ag.groupby(["mes", "estado"]).size().reset_index(name="visitas")
    visits = px.bar(
        gr,
        x="mes",
        y="visitas",
        color="estado",
        barmode="stack",
        color_discrete_map={
            "Realizada": GREEN,
            "Confirmada": "#4383b8",
            "Cancelada": "#a5aeb0",
        },
    )
    total = v.energia_esperada_kwh.sum()
    gap = 100 * (1 - v.energia_observada_kwh.sum() / total) if total > 0 else None
    return [
        title(
            "Resultados", "Indicadores del escenario sintético y actividad del técnico."
        ),
        dbc.Row(
            [
                kpi(
                    "Generación observada",
                    fmt(v.energia_observada_kwh.sum(), 0, " kWh"),
                ),
                kpi("Pérdida comparable", fmt(gap, 1, " %")),
                kpi(
                    "Cobertura", fmt(100 * len(v) / len(m) if len(m) else None, 2, " %")
                ),
                kpi("Visitas realizadas", int(ag.estado.eq("Realizada").sum())),
            ],
            className="g-3 mb-3",
        ),
        panel(
            [
                html.H5("Producción mensual"),
                dcc.Graph(figure=stylefig(fig, 360)),
                html.Small(
                    "Comparación solo en registros con observación disponible.",
                    className="muted",
                ),
            ],
            "mb-3",
        ),
        panel(
            [
                html.H5("Actividad de visitas por mes"),
                dcc.Graph(figure=stylefig(visits, 330)),
            ]
        ),
    ]


# ---------- Ventanas modales ----------


def page_agenda():
    return [
        title("Agenda", "Coordina y ejecuta las decisiones técnicas."),
        dcc.Tabs(
            value="cal",
            children=[
                dcc.Tab(label="Calendario", value="cal", children=page_calendar()),
                dcc.Tab(
                    label="Contactos y solicitudes",
                    value="contacts",
                    children=page_requests(),
                ),
                dcc.Tab(
                    label="Proponer jornada", value="plan", children=page_optimization()
                ),
            ],
        ),
    ]


PAGES = {
    "Inicio": page_home,
    "Clientes": page_clients,
    "Análisis energético": page_monitor,
    "Recomendaciones": page_recommendations,
    "Agenda": page_agenda,
    "Mapa": page_map,
}
ICONS = {
    "Inicio": "⌂",
    "Clientes": "♙",
    "Análisis energético": "↗",
    "Recomendaciones": "!",
    "Agenda": "▦",
    "Mapa": "⌖",
}

app.layout = html.Div(
    [
        dcc.Store(id="revision", data=0),
        dcc.Store(id="modal-context"),
        dbc.Row(
            [
                dbc.Col(
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Span("☀", className="brand-sun"),
                                    html.Div(
                                        [
                                            html.H4("Solar Manager", className="mb-0"),
                                            html.Small(
                                                "Gestión fotovoltaica",
                                                className="muted",
                                            ),
                                        ]
                                    ),
                                ],
                                className="brand",
                            ),
                            dcc.RadioItems(
                                id="page",
                                options=[
                                    {
                                        "label": html.Span(
                                            [
                                                html.Span(
                                                    ICONS[k], className="nav-symbol"
                                                ),
                                                k,
                                            ]
                                        ),
                                        "value": k,
                                    }
                                    for k in PAGES
                                ],
                                value="Inicio",
                                className="nav-menu",
                                inputClassName="nav-radio",
                                labelClassName="nav-label",
                            ),
                            html.Div(
                                "Escenario sintético · UV", className="sidebar-foot"
                            ),
                        ],
                        className="sidebar",
                    ),
                    xs=12,
                    md=3,
                    lg=2,
                ),
                dbc.Col(
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Div("Solar Manager", className="topbrand"),
                                    html.Span(
                                        "Demostración · 01/12/2026",
                                        className="demo-tag",
                                    ),
                                ],
                                className="topbar",
                            ),
                            html.Div(id="page-body", className="main-body"),
                        ],
                        className="main-area",
                    ),
                    xs=12,
                    md=9,
                    lg=10,
                ),
            ],
            className="g-0",
        ),
        dbc.Modal(
            [
                dbc.ModalHeader(dbc.ModalTitle(id="modal-title"), close_button=False),
                dbc.ModalBody(
                    [html.Div(id="modal-feedback"), html.Div(id="modal-body")]
                ),
                dbc.ModalFooter(
                    dbc.Button(
                        "Cerrar",
                        id="close-modal",
                        color="secondary",
                        outline=True,
                        n_clicks=0,
                    )
                ),
            ],
            id="detail-modal",
            size="xl",
            is_open=False,
            scrollable=True,
            backdrop="static",
            keyboard=False,
        ),
    ],
    className="app-shell",
)


@app.callback(
    Output("page-body", "children"), Input("page", "value"), Input("revision", "data")
)
def render_page(page, revision):
    return PAGES.get(page, page_home)()


@app.callback(
    Output("rec-content", "children"),
    Input("rec-order", "value"),
    Input("rec-status", "value"),
)
def filter_recommendations(criterion, status):
    return recommendations_content(criterion, status)


@app.callback(
    Output("expl-content", "children"),
    Input("expl-loss", "value"),
    Input("expl-days", "value"),
)
def filter_exploration(loss, days):
    return exploration_content(loss, days)


@app.callback(
    Output("client-list", "children"),
    Input("client-search", "value"),
    Input("client-town", "value"),
)
def filter_clients(search, town):
    return client_list(search, town)


@app.callback(
    Output("monitor-content", "children"),
    Input("monitor-client", "value"),
    Input("monitor-range", "start_date"),
    Input("monitor-range", "end_date"),
)
def filter_monitor(cid, start, end):
    return monitor_content(cid, start, end)


@app.callback(
    Output("map-content", "children"),
    Input("map-town", "value"),
    Input("map-level", "value"),
)
def filter_map(town, level):
    return map_content(town, level)


@app.callback(
    Output("alert-list", "children"),
    Input("alert-filter", "value"),
    Input("alert-origin", "value"),
    Input("alert-level", "value"),
)
def filter_alerts(status, origin, level):
    return alerts_content(status, origin, level)


@app.callback(
    Output("calendar-content", "children"),
    Input("calendar-mode", "value"),
    Input("calendar-anchor", "date"),
)
def filter_calendar(mode, anchor):
    return calendar_content(mode, anchor)


@app.callback(
    Output("calendar-anchor", "date"),
    Input("calendar-today", "n_clicks"),
    prevent_initial_call=True,
)
def calendar_today(n):
    return str(hoy()) if n else no_update


@app.callback(
    Output("opt-results", "children"),
    Input("opt-run", "n_clicks"),
    State("opt-date", "date"),
    State("opt-start", "value"),
    State("opt-end", "value"),
    State("opt-duration", "value"),
    prevent_initial_call=True,
)
def optimize(n, d, s, e, dur):
    return plan(d, s, e, dur) if n else no_update


@app.callback(
    Output("draft-text", "children"),
    Input({"type": "field", "name": "contact-date"}, "value"),
    Input({"type": "field", "name": "contact-time"}, "value"),
    State("modal-context", "data"),
)
def update_draft(d, h, context):
    if not context or context["kind"] != "contact":
        return no_update
    c = get_client(context["key"].split("|")[0])
    day = to_date(d)
    return (
        f"Hola, {c['nombre_completo']}. Somos Solar Manager. Queremos coordinar una visita técnica a su instalación. ¿Podría confirmar su disponibilidad para el {day:%d/%m/%Y} a las {h}? Gracias."
        if day and h
        else "Selecciona fecha y hora para preparar el mensaje."
    )


@app.callback(
    Output("page", "value"),
    Input({"type": "open-modal", "kind": "map-general", "key": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def open_general_map(clicks):
    trigger = ctx.triggered_id
    if isinstance(trigger, dict) and any(
        x.get("id") == trigger and x.get("value", 0) for x in ctx.inputs_list[0]
    ):
        return "Mapa"
    return no_update


@app.callback(
    Output({"type": "client-tab-content", "cid": MATCH}, "children"),
    Input({"type": "client-tabs", "cid": MATCH}, "active_tab"),
    State({"type": "client-tabs", "cid": MATCH}, "id"),
    prevent_initial_call=True,
)
def show_client_tab(tab, identity):
    if not tab:
        return no_update
    return client_tab(identity["cid"], tab)


@app.callback(
    Output("detail-modal", "is_open"),
    Output("modal-title", "children"),
    Output("modal-body", "children"),
    Input("modal-context", "data"),
    Input("revision", "data"),
)
def show_modal(context, revision):
    if not context:
        return False, "", []
    try:
        t, b = render_modal_content(context)
        return True, t, b
    except (ValueError, KeyError, IndexError) as exc:
        return True, "Aviso", dbc.Alert(str(exc), color="warning")


@app.callback(
    Output("modal-context", "data"),
    Output("revision", "data"),
    Output("modal-feedback", "children"),
    Input({"type": "open-modal", "kind": ALL, "key": ALL}, "n_clicks"),
    Input({"type": "action", "kind": ALL, "key": ALL}, "n_clicks"),
    Input("close-modal", "n_clicks"),
    Input({"type": "client-graph", "scope": ALL}, "clickData"),
    State({"type": "field", "name": ALL}, "id"),
    State({"type": "field", "name": ALL}, "value"),
    State("modal-context", "data"),
    State("revision", "data"),
    prevent_initial_call=True,
)
def modal_actions(
    open_clicks,
    action_clicks,
    close_clicks,
    graph_clicks,
    field_ids,
    field_values,
    context,
    rev,
):
    trigger = ctx.triggered_id
    if trigger == "close-modal":
        return None, no_update, ""
    if not isinstance(trigger, dict):
        return no_update, no_update, no_update
    if trigger.get("type") == "client-graph":
        data = next(
            (x.get("value") for x in ctx.inputs_list[3] if x.get("id") == trigger), None
        )
        if not data or not data.get("points"):
            return no_update, no_update, no_update
        custom = data["points"][0].get("customdata")
        if not custom:
            return no_update, no_update, no_update
        return {"kind": "client", "key": str(custom[0])}, no_update, ""
    # Una actualización del layout también cambia el conjunto de IDs dinámicos.
    # Solo se procesa un clic verdadero del botón correspondiente.
    group = ctx.inputs_list[0 if trigger.get("type") == "open-modal" else 1]
    if not any(x.get("id") == trigger and x.get("value", 0) for x in group):
        return no_update, no_update, no_update
    kind = trigger.get("kind")
    key = str(trigger.get("key"))
    parts = key.split("|")
    first = parts[0]
    if trigger.get("type") == "open-modal":
        if kind == "map-general":
            return None, no_update, ""
        return {"kind": kind, "key": key}, no_update, ""
    f = {x["name"]: v for x, v in zip(field_ids, field_values)}

    def next_context(k, v):
        return {"kind": k, "key": str(v)}

    try:
        with connection() as con:
            # Serializa escrituras y validación de horarios.
            con.execute("BEGIN IMMEDIATE")
            newcontext = no_update
            message = "Cambios guardados."
            if kind == "add":
                cid = add_client(con, f)
                newcontext = next_context("client", cid)
                message = f"Cliente {cid} creado correctamente."
            elif kind == "edit":
                c = get_client(first, con)
                name = str(f.get("name") or "").strip()
                if not name:
                    raise ValueError("Indica un nombre.")
                con.execute(
                    "UPDATE clientes SET nombre_completo=?,correo=?,telefono=? WHERE id_cliente=?",
                    (name, f.get("email") or "", f.get("phone") or "", first),
                )
                actualizar(con, first, f)
                event(
                    con,
                    first,
                    c["id_instalacion"],
                    hoy(),
                    "Cliente",
                    "Ficha del cliente actualizada",
                    "Registro modificado por el técnico.",
                )
                newcontext = next_context("client", first)
            elif kind == "note":
                c = get_client(first, con)
                note = str(f.get("note") or "").strip()
                if not note:
                    raise ValueError("Escribe una nota.")
                event(
                    con,
                    first,
                    c["id_instalacion"],
                    hoy(),
                    "Nota técnica",
                    str(f.get("note-title") or "Observación técnica"),
                    note,
                )
                newcontext = next_context("client", first)
                message = "Nota agregada a la bitácora."
            elif kind == "maintenance":
                mid = register_maintenance(
                    con,
                    first,
                    f.get("maint-kind"),
                    f.get("maint-date"),
                    f.get("diagnostic"),
                    f.get("work"),
                    f.get("note"),
                    f.get("clean") == "Sí",
                    parts[1] if len(parts) > 1 else None,
                )
                newcontext = next_context("client", first)
                message = f"Mantención {mid} registrada. Estado preventivo actualizado."
            elif kind == "alert":
                cid = guardar_decision(con, first, f.get("alert-status"), f.get("note"))
                message = "Decisión registrada; se conserva el estado de detección y no se crea una visita automáticamente."
                newcontext = next_context("client", cid)
            elif kind == "contact":
                coid, vid = register_contact(
                    con,
                    first,
                    parts[1],
                    f.get("contact-response"),
                    f.get("contact-date"),
                    f.get("contact-time"),
                    f.get("note"),
                    parts[2] if len(parts) > 2 and parts[2] else None,
                )
                message = f"Contacto simulado {coid} registrado." + (
                    f" Visita {vid} confirmada." if vid else ""
                )
                newcontext = next_context("client", first)
            elif kind == "schedule":
                if f.get("schedule-confirm") != "Sí":
                    raise ValueError("Registra primero la confirmación del cliente.")
                vid = book(
                    con,
                    f.get("schedule-client"),
                    f.get("schedule-date"),
                    f.get("schedule-time"),
                    f.get("schedule-duration"),
                    f.get("schedule-motive") or "Visita técnica",
                    note=f.get("note") or "Confirmación registrada por el técnico.",
                )
                message = f"Visita {vid} confirmada."
                newcontext = next_context("day", f.get("schedule-date"))
            elif kind in ["cancel", "reschedule"]:
                r = con.execute(
                    "SELECT fecha FROM agenda WHERE id_visita=?", (first,)
                ).fetchone()
                if not r:
                    raise ValueError("Visita no encontrada.")
                visit_change(
                    con, first, kind, f.get("schedule-date"), f.get("schedule-time")
                )
                newcontext = next_context(
                    "day",
                    f.get("schedule-date")
                    if kind == "reschedule"
                    else str(r["fecha"])[:10],
                )
                message = (
                    "Visita reprogramada."
                    if kind == "reschedule"
                    else "Visita cancelada. Bloque liberado."
                )
            else:
                raise ValueError("Acción desconocida.")
        return (
            newcontext,
            (rev or 0) + 1,
            dbc.Alert(message, color="success", className="mb-3"),
        )
    except (ValueError, TypeError, sqlite3.Error) as exc:
        return (
            no_update,
            no_update,
            dbc.Alert(str(exc), color="warning", className="mb-3"),
        )


# ---------- Plantilla HTML; estilos en assets/style.css ----------
app.index_string = """<!DOCTYPE html><html lang="es"><head>{%metas%}<title>{%title%}</title>{%favicon%}{%css%}
</head><body>{%app_entry%}<footer>{%config%}{%scripts%}{%renderer%}</footer></body></html>"""

if __name__ == "__main__":
    init_db()
    print(f"Solar Manager · {DB.name} · {len(read('clientes'))} clientes")
    # Dash 2 y 3/4: usar run() cuando está disponible.
    app.run(host="127.0.0.1", port=8050, debug=False)
