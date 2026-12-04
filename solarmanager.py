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
from services.fechas import modo_reloj
from services.formatos import as_num, txt, fmt
from services.alertas import active_alerts, alert_view
from services.mantenimientos import sync_maintenance, register_maintenance
from services.agenda import minutes, hhmm, check_slot, book, visit_change, day_agenda
from services.contactos import register_contact
from services.clientes import cartera, add_client
from services.perfiles import actualizar, direccion


# ---------- Datos y reglas de negocio (independientes de Dash) ----------


if __name__ == "__main__" and "--check-data" not in sys.argv:
    from reloj_operativo import preparar_reloj
    preparar_reloj(real=True)
    from services.monitoreo_vivo import iniciar_emulador
    iniciar_emulador()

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
from components.graficos import stylefig, energy_fig, rendimiento_fig
from components.vista_monitoreo_vivo import panel_vivo, registrar_callbacks
from services.monitoreo_vivo import ultimo_dia_monitoreo
from components.recomendaciones import (
    page_recommendations,
    recommendations_content,
    exploration_panel,
    exploration_content,
)
from services.gestion_recomendaciones import (
    guardar_decision,
    casos,
    ACCIONES,
    aplicar_criterio,
)
from components.calendario import day_rows
from components.cartera_clientes import page_clients, client_list
from components.modales import nav_back, client_modal, client_tab, render_modal_content
from recursos_locales import VENDOR, local_or_remote
from flask import send_from_directory

app = Dash(
    __name__,
    external_stylesheets=[local_or_remote("bootstrap.min.css", dbc.themes.BOOTSTRAP)],
    suppress_callback_exceptions=True,
    title="Solar Manager",
)


registrar_callbacks(app)
from components.vista_pauta_tecnica import registrar_rutas_pauta
registrar_rutas_pauta(app)


@app.server.route("/solar-static/<path:filename>")
def solar_static(filename):
    return send_from_directory(VENDOR, filename, max_age=86400)


def confirmed_visits():
    from services.tiempo_agenda import estado_visita
    from services.capacidad_jornadas import etiqueta_visita
    ag = read("agenda")
    ag = ag[ag.estado.eq("Confirmada") & ag.fecha.astype(str).str[:10].ge(str(hoy()))].copy()
    with connection() as con:
        ag["estado_temporal"] = [estado_visita(con,r) for r in ag.to_dict('records')]
    ag = ag[ag.estado_temporal.ne('Pendiente de registrar resultado')].copy()
    ag['ventana_etiqueta']=[etiqueta_visita(r.id_visita,r.hora) for r in ag.itertuples()]
    return ag.sort_values(["fecha", "hora"]).merge(read("clientes")[["id_cliente", "nombre_completo"]],on="id_cliente",how="left")


def home_link(key, label):
    return html.Button(
        label,
        id={"type": "home-nav", "key": key},
        n_clicks=0,
        className="context-link home-link",
        type="button",
    )


def visit_table(visits, context):
    return (
        table(
            ["Fecha", "Ventana / hora anterior", "Cliente"],
            [
                [
                    pd.Timestamp(r.fecha).strftime("%d/%m/%Y"),
                    getattr(r,"ventana_etiqueta",r.hora),
                    link_cliente(
                        r.id_cliente, txt(r.nombre_completo), f"{context}-{r.id_visita}"
                    ),
                ]
                for r in visits.itertuples()
            ],
        )
        if not visits.empty
        else empty("Sin visitas confirmadas próximas.")
    )


def page_home():
    a = casos(gestion="abiertas")
    op = a[a.origen.eq("Monitoreo energético")]
    prev = a[a.origen.eq("Mantenimiento preventivo")]
    future = confirmed_visits()
    from services.prioridad_operativa import contexto_operativo
    visitas_abiertas, _, _ = contexto_operativo()
    por_registrar = int(visitas_abiertas.estado_temporal.eq("Pendiente de registrar resultado").sum())
    counts = [
        (
            "Problemas técnicos abiertos",
            len(op),
            f"{int(op.tipo_alerta.eq('Interrupción de generación').sum())} interrupciones · {int(op.tipo_alerta.eq('Sin comunicación').sum())} sin comunicación",
            "tecnico",
            "#b83d35",
        ),
        (
            "Mantenciones pendientes",
            len(prev),
            "Vencidas o próximas",
            "preventivo",
            "#a36c19",
        ),
        (
            "Visitas confirmadas",
            len(future),
            f"{por_registrar} pendientes de registrar resultado",
            "visitas",
            "#176c58",
        ),
    ]
    rows = []
    for tipo, label in [
        ("Interrupción de generación", "Revisión técnica"),
        ("Sin comunicación", "Verificar conectividad"),
        ("Bajo rendimiento", "Analizar evidencia"),
        ("Mantención vencida", "Coordinar mantención"),
        ("Mantención próxima", "Preparar mantención"),
    ]:
        n = int(a.tipo_alerta.eq(tipo).sum())
        rows.append([home_link(tipo, tipo), n, label])
    return [
        html.Div(
            [
                html.Div(
                    [
                        html.H3("Resumen operativo", className="mb-0"),
                        html.Small(
                            f"Cartera: {len(read('clientes'))} instalaciones registradas",
                            className="muted",
                        ),
                    ],
                    className="home-heading",
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            panel(
                                [
                                    html.Div(label, className="muted small"),
                                    html.Div(
                                        str(n), className="kpi", style={"color": color}
                                    ),
                                    html.Div(sub, className="muted small"),
                                    home_link(
                                        key,
                                        "Ver agenda →"
                                        if key == "visitas"
                                        else "Revisar casos →",
                                    ),
                                ],
                                "home-kpi",
                            ),
                            xs=12,
                            md=4,
                        )
                        for label, n, sub, key, color in counts
                    ],
                    className="g-3 mb-3",
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            panel(
                                [
                                    html.H5("Situaciones que requieren atención"),
                                    html.Small(
                                        "Casos abiertos; una instalación puede tener más de un caso.",
                                        className="muted",
                                    ),
                                    table(
                                        ["Situación", "Casos", "Acción sugerida"], rows
                                    ),
                                ]
                            ),
                            lg=7,
                        ),
                        dbc.Col(
                            panel(
                                [
                                    html.H5("Próximas visitas"),
                                    visit_table(future.head(6), "home"),
                                    html.Small(
                                        f"Mostrando {min(6, len(future))} de {len(future)} visitas confirmadas",
                                        className="muted",
                                    ),
                                ]
                            ),
                            lg=5,
                        ),
                    ],
                    className="g-3",
                ),
            ],
            className="home-page",
        )
    ]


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
                    config={"displayModeBar": False},
                    id={"type": "client-graph", "scope": "diagnostic"},
                    figure=stylefig(fig, max(440, len(p) * 18)),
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


def page_monitor(cid=None, retorno=None, caso=None):
    o = client_options()
    cierre = ultimo_dia_monitoreo()
    elegido = cid if any(x["value"] == cid for x in o) else (o[0]["value"] if o else None)
    return [
        html.Div([home_link("volver-rec|" + str(retorno), "← Volver a recomendaciones"), opener("regresar-caso", caso, "Volver al caso", outline=True)] if caso else [home_link("volver-rec|" + str(retorno), "← Volver a recomendaciones")], className="d-flex gap-3 mb-2") if retorno is not None else html.Div(),
        title(
            "Análisis energético",
            "Consulta el rendimiento de una instalación y la evidencia de sus problemas.",
        ),
        dbc.Tabs(
            [
                dbc.Tab(panel_vivo(elegido), label="Monitoreo en vivo", tab_id="vivo"),
                dbc.Tab(
                    panel(
                        [
                            dbc.Row(
                                [
                                    dbc.Col(
                                        [
                                            html.Label(
                                                "Instalación", className="small muted"
                                            ),
                                            dcc.Dropdown(
                                                id="monitor-client",
                                                options=o,
                                                value=elegido,
                                                clearable=False,
                                                searchable=True,
                                            ),
                                        ],
                                        md=6,
                                    ),
                                    dbc.Col(
                                        [
                                            html.Label(
                                                "Período de análisis",
                                                className="small muted",
                                            ),
                                            dcc.DatePickerRange(
                                                id="monitor-range",
                                                start_date=INICIO,
                                                end_date=cierre,
                                                min_date_allowed=INICIO,
                                                max_date_allowed=cierre,
                                                display_format="DD/MM/YYYY",
                                            ),
                                        ],
                                        md=6,
                                    ),
                                ],
                                className="g-2",
                            ),
                            html.Div(id="monitor-content", className="mt-3"),
                        ]
                    ),
                    label="Análisis de instalación",
                    tab_id="individual",
                ),
                dbc.Tab(
                    exploration_panel(),
                    label="Configurar detección",
                    tab_id="criterios",
                ),
            ],
            id="monitor-tabs",
            active_tab="individual" if cid else "vivo",
        ),
    ]


def monitor_content(cid, start, end, perdida=15, dias=3):
    if not cid:
        return empty("Selecciona un cliente.")
    c = get_client(cid)
    iid = c["id_instalacion"]
    hist = read_filtered("monitoreo", installation=iid)
    if hist.empty:
        return [
            link_cliente(cid, c["nombre_completo"], "monitor"),
            empty("Esta instalación aún no tiene datos energéticos."),
        ]
    hist["fecha"] = pd.to_datetime(hist.fecha).dt.normalize()
    cierre = ultimo_dia_monitoreo()
    start, end = pd.Timestamp(start or INICIO), pd.Timestamp(end or cierre)
    m = hist[hist.fecha.between(start, end)].sort_values("fecha")
    if m.empty:
        return empty("No hay registros en el período seleccionado.")
    v = m[m.energia_observada_kwh.notna() & m.energia_esperada_kwh.notna()]
    expected = v.energia_esperada_kwh.sum()
    observed = v.energia_observada_kwh.sum()
    ratio = 100 * observed / expected if len(v) and expected > 0 else None
    deficit = expected - observed if len(v) else None
    from services.gestion_recomendaciones import detectar

    eps = detectar(hist, perdida, dias)
    closure = eps[eps.fin.eq(pd.Timestamp(cierre))]
    last = hist.sort_values("fecha").iloc[-1]
    if not closure.empty:
        signals = "; ".join(
            f"{r.tipo_alerta}: {r.dias} días consecutivos" for r in closure.itertuples()
        )
        status = dbc.Alert(
            [
                html.Strong("Requiere revisión al cierre del historial. "),
                signals + ". ",
                html.Span("Consulta Recomendaciones para decidir la acción."),
            ],
            color="warning",
        )
    elif last.fecha != pd.Timestamp(cierre) or pd.isna(last.energia_observada_kwh):
        status = dbc.Alert(
            "Información insuficiente para confirmar el estado al cierre del historial.",
            color="secondary",
        )
    else:
        status = dbc.Alert(
            "Sin episodios energéticos vigentes al cierre del historial según el criterio aplicado. Esto no garantiza ausencia de fallas.",
            color="light",
        )
    selected = eps[eps.inicio.le(end) & eps.fin.ge(start) & eps.deteccion.le(end)]
    counts = selected.tipo_alerta.value_counts()
    summary = "; ".join(f"{int(n)} de {t.lower()}" for t, n in counts.items())
    description = (
        f"En el período seleccionado se identifican {len(selected)} episodios: {summary}."
        if len(selected)
        else "No se identifican episodios que cumplan las reglas en el período seleccionado."
    )
    if len(v) == 0:
        description += " No hay mediciones observadas comparables."
    return [
        html.Div(
            [
                link_cliente(cid, c["nombre_completo"], "monitor"),
                html.Div(
                    link_direccion(
                        iid,
                        direccion(
                            c.get("calle"), c.get("numero_sintetico"), c.get("comuna")
                        ),
                        "monitor",
                    )
                ),
            ],
            className="mb-2",
        ),
        status,
        html.Small(
            f"Estado al {cierre:%d/%m/%Y} · criterio vigente: pérdida superior al {perdida:g}% durante {dias} días consecutivos elegibles.",
            className="muted d-block mb-2",
        ),
        dbc.Row(
            [
                kpi("Rendimiento del período", fmt(ratio, 1, " %")),
                kpi("Déficit neto comparable", fmt(deficit, 1, " kWh")),
                kpi("Energía observada", fmt(observed if len(v) else None, 1, " kWh")),
                kpi(
                    "Días sin dato observado",
                    int(m.energia_observada_kwh.isna().sum()),
                    f"De {len(m)} días registrados",
                ),
            ],
            className="g-2 mb-3",
        ),
        html.H5("¿Cómo ha variado el rendimiento?"),
        html.P(description, className="muted"),
        dcc.Graph(config={"displayModeBar": False}, figure=rendimiento_fig(iid, m, perdida, dias)),
        html.Small(
            "Rojo: episodios de bajo rendimiento o interrupción. Gris: episodios sin comunicación. Azul: mantenciones. Un valor de 100% indica producción igual a la esperada.",
            className="muted d-block mb-3",
        ),
        html.H5("Producción diaria: esperada y observada"),
        html.P(
            f"Energía esperada en días comparables: {fmt(expected if len(v) else None, 1, ' kWh')}. Los días sin dato observado no se cuentan como producción cero.",
            className="muted",
        ),
        dcc.Graph(config={"displayModeBar": False}, figure=energy_fig(iid, start, end, data=m, perdida=perdida)),
        html.Small(
            "La banda es una tolerancia operativa, no un intervalo de confianza. Los puntos rojos indican días bajo el umbral, no necesariamente episodios confirmados.",
            className="muted",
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
                    config={"displayModeBar": False},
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
                                searchable=False,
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
                                searchable=False,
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
    from components.calendario import vista_calendario
    return vista_calendario(mode, anchor)


def page_calendar():
    return [
        title(
            "Calendario",
            "Selecciona un día para ver sus jornadas o una visita para preparar la intervención.",
        ),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            dcc.RadioItems(
                                id="calendar-mode",
                                options=options(["Mes", "Semana", "Día"]),
                                value="Día",
                                persistence=True,
                                persistence_type="session",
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
                                persistence=True,
                                persistence_type="session",
                                display_format="DD/MM/YYYY",
                            ),
                            md=4,
                        ),
                        dbc.Col(
                            html.Div([
                                dbc.Button("Hoy", id="calendar-today", color="secondary", outline=True, size="sm"),
                                dbc.Button("Mañana", id="calendar-tomorrow", color="success", outline=True, size="sm"),
                            ], className="d-flex gap-2"),
                            md=3,
                        ),
                    ],
                    className="g-2 mb-3",
                ),
                dcc.Interval(id="agenda-pulso",interval=60000,n_intervals=0),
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
                dcc.Graph(config={"displayModeBar": False}, figure=stylefig(fig, 360)),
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
                dcc.Graph(config={"displayModeBar": False}, figure=stylefig(visits, 330)),
            ]
        ),
    ]


# ---------- Ventanas modales ----------


from components.agenda_jornadas import solicitudes, disponibilidad, accion_jornada
from services.capacidad_jornadas import etiqueta_visita

def page_agenda(section="cal"):
    return [title("Agenda", "Coordina ventanas de atención y capacidad de trabajo."), dcc.Tabs(value="cal" if section == "confirmed" else section, children=[
        dcc.Tab(label="Calendario", value="cal", children=page_calendar()),
        dcc.Tab(label="Solicitudes", value="contacts", children=solicitudes()),
        dcc.Tab(label="Disponibilidad", value="availability", children=disponibilidad()),
    ])]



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
        dcc.Store(id="cierre-monitoreo"),
        dcc.Interval(id="pulso-operativo", interval=60000, n_intervals=0),
        dcc.Store(id="modal-context"),
        dcc.Store(id="home-destination"),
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
                                    html.Div("Gestión técnica", className="topbrand"),
                                    html.Span(
                                        f"{modo_reloj().capitalize()} · {hoy():%d/%m/%Y}",
                                        id="fecha-operativa-etiqueta",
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
    Output("cierre-monitoreo", "data"),
    Output("fecha-operativa-etiqueta", "children"),
    Input("pulso-operativo", "n_intervals"),
    State("cierre-monitoreo", "data"),
)
def actualizar_cierre_operativo(n, anterior):
    estado = {"cierre": str(ultimo_dia_monitoreo()), "fecha": str(hoy())}
    from services.tiempo_agenda import ahora
    etiqueta = f"Real · {ahora():%d/%m/%Y %H:%M} · Chile" if modo_reloj()=="real" else f"Demostración · {hoy():%d/%m/%Y}"
    return (estado if estado != anterior else no_update), etiqueta


@app.callback(Output('page','options'), Input('page','value'))
def menu_activo(page):
    return [{'label':html.Span([html.Span(ICONS[k],className='nav-symbol'),k],className='nav-selected' if k==page else 'nav-unselected'),'value':k} for k in PAGES]


@app.callback(
    Output("page-body", "children"),
    Input("page", "value"),
    Input("revision", "data"),
    Input("home-destination", "data"),
    Input("cierre-monitoreo", "data"),
)
def render_page(page, revision, destination, cierre):
    destination = destination or {}
    if page == "Recomendaciones":
        return page_recommendations(destination.get("filter", "todas"))
    if page == "Análisis energético":
        return page_monitor(destination.get("cid"), destination.get("retorno"), destination.get("caso"))
    if page == "Agenda":
        return page_agenda(
            "confirmed" if destination.get("filter") == "visitas" else "cal"
        )
    return PAGES.get(page, page_home)()


@app.callback(
    Output("rec-content", "children"),
    Output("rec-page", "active_page"),
    Output("rec-page", "max_value"),
    Input("rec-order", "value"),
    Input("rec-status", "value"),
    Input("rec-type", "value"),
    Input("rec-page", "active_page"),
    Input("rec-size", "value"),
    Input("rec-search", "value"),
)
def filter_recommendations(criterion, status, category, page, size, search):
    if ctx.triggered_id != "rec-page":
        page = 1
    return recommendations_content(criterion, status, category, page, size, search)


@app.callback(
    Output("expl-content", "children"),
    Input("expl-loss", "value"),
    Input("expl-days", "value"),
    Input("expl-feedback", "children"),
)
def filter_exploration(loss, days, feedback):
    return exploration_content(loss, days)


@app.callback(
    Output("expl-confirm", "displayed"),
    Input("expl-apply", "n_clicks"),
    prevent_initial_call=True,
)
def confirm_criterion(n):
    return bool(n)


@app.callback(
    Output("expl-feedback", "children"),
    Input("expl-confirm", "submit_n_clicks"),
    State("expl-loss", "value"),
    State("expl-days", "value"),
    prevent_initial_call=True,
)
def save_criterion(n, loss, days):
    if not n:
        return no_update
    try:
        added, removed = aplicar_criterio(loss, days)
        return dbc.Alert(
            f"Criterio guardado. {added} incorporados, {removed} retirados. Consulta Recomendaciones.",
            color="success",
        )
    except Exception as e:
        return dbc.Alert(str(e), color="danger")


@app.callback(
    Output("client-list", "children"),
    Output("client-pagination", "active_page"),
    Output("client-pagination", "max_value"),
    Input("client-search", "value"),
    Input("client-town", "value"),
    Input("client-state", "value"),
    Input("client-order", "value"),
    Input("client-pagination", "active_page"),
    Input("client-size", "value"),
)
def filter_clients(search, town, estado, orden, page, size):
    if ctx.triggered_id != "client-pagination":
        page = 1
    return client_list(search, town, estado, orden, page, size)


@app.callback(
    Output("monitor-content", "children"),
    Input("monitor-client", "value"),
    Input("monitor-range", "start_date"),
    Input("monitor-range", "end_date"),
    Input("expl-feedback", "children"),
    Input("monitor-tabs", "active_tab"),
)
def filter_monitor(cid, start, end, feedback, tab):
    from services.gestion_recomendaciones import criterio_actual

    perdida, dias = criterio_actual()
    return monitor_content(cid, start, end, perdida, dias)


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
    Input("agenda-pulso", "n_intervals"),
)
def filter_calendar(mode, anchor, pulso):
    return calendar_content(mode, anchor)


@app.callback(
    Output("calendar-anchor", "date"),
    Output("calendar-mode", "value"),
    Input("calendar-today", "n_clicks"),
    Input("calendar-tomorrow", "n_clicks"),
    prevent_initial_call=True,
)
def calendar_today(n, tomorrow):
    if ctx.triggered_id == "calendar-tomorrow" and tomorrow:
        return str(hoy()+timedelta(days=1)), "Día"
    return (str(hoy()), "Día") if ctx.triggered_id == "calendar-today" and n else (no_update, no_update)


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
    Output("home-destination", "data"),
    Input({"type": "open-modal", "kind": "map-general", "key": ALL}, "n_clicks"),
    Input({"type": "home-nav", "key": ALL}, "n_clicks"),
    Input({"type": "open-modal", "kind": "analisis-caso", "key": ALL}, "n_clicks"),
    Input({"type": "open-modal", "kind": "regresar-caso", "key": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def open_general_map(clicks, home_clicks, analisis_clicks, return_clicks):
    trigger = ctx.triggered_id
    if not isinstance(trigger, dict):
        return no_update, no_update
    group = ctx.inputs_list[1 if trigger.get("type") == "home-nav" else 2 if trigger.get("kind") == "analisis-caso" else 3 if trigger.get("kind") == "regresar-caso" else 0]
    if not any(x.get("id") == trigger and x.get("value", 0) for x in group):
        return no_update, no_update
    if trigger.get("kind") == "regresar-caso":
        return "Recomendaciones", {"filter": trigger["key"].split("|",2)[1]}
    if trigger.get("kind") == "analisis-caso":
        cid, category, ids = trigger["key"].split("|", 2)
        return "Análisis energético", {"cid": cid, "retorno": category, "caso": trigger["key"]}
    if trigger.get("type") == "home-nav":
        key = trigger["key"]
        if key.startswith("volver-rec|"):
            return "Recomendaciones", {"filter": key.split("|",1)[1]}
        return ("Agenda" if key == "visitas" else "Recomendaciones"), {"filter": key}
    return "Mapa", None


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
        return (context or {}).get("parent"), no_update, ""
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
        if kind in ("map-general", "analisis-caso"):
            return None, no_update, ""
        if kind == "regresar-caso":
            return {"kind":"caso-integrado","key":key}, no_update, ""
        ancestor = context
        while ancestor:
            if ancestor.get('kind') == kind and ancestor.get('key') == key:
                return ancestor, no_update, ""
            ancestor = ancestor.get('parent')
        return {"kind": kind, "key": key, "parent": context}, no_update, ""
    f = {x["name"]: v for x, v in zip(field_ids, field_values)}

    def next_context(k, v):
        return {"kind": k, "key": str(v)}

    try:
        with connection() as con:
            # Serializa escrituras y validación de horarios.
            con.execute("BEGIN IMMEDIATE")
            newcontext = no_update
            message = "Cambios guardados."
            if kind in ("crear-jornada", "crear-remota", "registrar-envio", "resolver-jornada", "guardar-jornada", "guardar-bloqueo", "editar-solicitud", "cancelar-solicitud", "ampliar-visita"):
                newcontext, message = accion_jornada(con, kind, key, f)
            elif kind == "add":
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
                from services.registro_intervenciones import registrar_intervencion
                mid=registrar_intervencion(con,first,parts[1] if len(parts)>1 else None,f)
                newcontext=next_context('detalle-intervencion',mid)
                message=f"Intervención {mid} registrada. El historial y los estados se actualizaron; la recuperación energética requiere evidencia."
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
        if isinstance(newcontext, dict):
            # Los pasos de una gestión reemplazan el paso anterior, no apilan formularios obsoletos.
            parent=(context or {}).get('parent')
            if kind in ('editar-solicitud','cancelar-solicitud') and parent and parent.get('kind')=='respuesta-jornada':
                parent=parent.get('parent')
            newcontext={**newcontext,'parent':parent}
        elif newcontext is None and context:
            newcontext=context.get('parent')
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


@app.callback(
    Output("com-abrir", "href"),
    Output("com-abrir", "style"),
    Output("com-aviso", "children"),
    Input("com-canal", "data"),
    Input({"type":"field", "name":"com-destino"}, "value"),
    Input({"type":"field", "name":"com-asunto"}, "value"),
    Input({"type":"field", "name":"com-mensaje"}, "value"),
)
def preparar_enlace_comunicacion(canal, destino, asunto, texto):
    from services.gestion_comunicaciones import enlace_contacto
    try:
        return enlace_contacto(canal,destino,asunto,texto), {}, "Borrador preparado; todavía no enviado."
    except ValueError as exc:
        return None, {"display":"none"}, str(exc)


# ---------- Plantilla HTML; estilos en assets/style.css ----------
app.index_string = """<!DOCTYPE html><html lang="es"><head>{%metas%}<title>{%title%}</title>{%favicon%}{%css%}
</head><body>{%app_entry%}<footer>{%config%}{%scripts%}{%renderer%}</footer></body></html>"""

if __name__ == "__main__":
    init_db()
    print(f"Solar Manager · {DB.name} · {len(read('clientes'))} clientes")
    # Dash 2 y 3/4: usar run() cuando está disponible.
    app.run(host="127.0.0.1", port=8050, debug=False)
