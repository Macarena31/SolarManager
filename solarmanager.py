# -*- coding: utf-8 -*-
"""Solar Manager | avance funcional (datos sintéticos).
Ejecutar desde el repositorio: python solarmanager.py
CSV de origen: ingenieria_datos/datos_sinteticos/
SQLite local: solarmanager_integrado.db (se inicializa una sola vez).
"""

import sqlite3
import sys

from config import DB
from database import read, init_db
from services.fechas import hoy
from services.fechas import modo_reloj
from services.alertas import active_alerts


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

from dash import Dash, Input, Output, State, ALL, dcc, html, ctx, no_update
import dash_bootstrap_components as dbc

from components.vista_monitoreo_vivo import registrar_callbacks
from services.monitoreo_vivo import ultimo_dia_monitoreo
from components.recomendaciones import page_recommendations
from components.cartera_clientes import page_clients
from recursos_locales import VENDOR, local_or_remote
from flask import send_from_directory

app = Dash(
    __name__,
    external_stylesheets=[local_or_remote("bootstrap.min.css", dbc.themes.BOOTSTRAP)],
    suppress_callback_exceptions=True,
    title="Solar Manager",
)


registrar_callbacks(app)
from components.bandeja_flotante import widget_notificaciones, registrar_centro_notificaciones
registrar_centro_notificaciones(app)
from components.vista_pauta_tecnica import registrar_rutas_pauta
registrar_rutas_pauta(app)


@app.server.route("/solar-static/<path:filename>")
def solar_static(filename):
    return send_from_directory(VENDOR, filename, max_age=86400)




from components.inicio import page_home
from components.analisis_energetico import page_monitor
from components.analisis_energetico import registrar_callbacks_pagina as registrar_analisis_energetico
from components.mapas import page_map
from components.mapas import registrar_callbacks_pagina as registrar_mapas
from components.calendario import registrar_callbacks_pagina as registrar_calendario
from components.agenda_jornadas import page_agenda
from components.recomendaciones import registrar_callbacks_pagina as registrar_recomendaciones
from components.cartera_clientes import registrar_callbacks_pagina as registrar_cartera_clientes
from components.modales import registrar_callbacks_pagina as registrar_modales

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

registrar_analisis_energetico(app)
registrar_mapas(app)
registrar_calendario(app)
registrar_recomendaciones(app)
registrar_cartera_clientes(app)
registrar_modales(app)

app.layout = html.Div(
    [
        widget_notificaciones(),
        dcc.Store(id="revision", data=0),
        dcc.Store(id="cierre-monitoreo"),
        dcc.Store(id="gmail-version"),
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
                                    html.Div([
                                        html.Div([
                                            html.Span("Gmail · comprobando", id="gmail-estado", className="gmail-estado gmail-conectando", role="status"),
                                            html.Button(
                                                "↻",
                                                id="gmail-reconectar",
                                                n_clicks=0,
                                                type="button",
                                                title="Reconectar Gmail ahora",
                                                className="gmail-reconectar",
                                                style={"display": "none"},
                                                **{"aria-label": "Reconectar Gmail ahora"},
                                            ),
                                        ], className="gmail-estado-grupo"),
                                        html.Span(
                                            f"{modo_reloj().capitalize()} · {hoy():%d/%m/%Y}",
                                            id="fecha-operativa-etiqueta",
                                            className="demo-tag",
                                        ),
                                    ], className="topbar-estados"),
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


@app.callback(
    Output("gmail-estado", "children"),
    Output("gmail-estado", "className"),
    Output("gmail-estado", "title"),
    Output("gmail-version", "data"),
    Output("gmail-reconectar", "style"),
    Input("notif-pulso", "n_intervals"),
    Input("gmail-reconectar", "n_clicks"),
    State("gmail-version", "data"),
)
def actualizar_gmail(n, clicks, version_anterior):
    from services.gmail_operativo import estado_conexion, version_respuestas, reconectar_ahora
    if ctx.triggered_id == "gmail-reconectar" and clicks:
        reconectar_ahora()
    estado, detalle = estado_conexion()
    texto = {
        "conectado": "Gmail conectado",
        "conectando": "Gmail · conectando",
        "sin-configurar": "Gmail sin configurar",
        "error": "Gmail sin conexión",
    }.get(estado, "Gmail sin conexión")
    try:
        version = version_respuestas()
    except sqlite3.Error:
        version = version_anterior  # Reintentar en el siguiente pulso.
    return (
        texto,
        "gmail-estado gmail-" + estado,
        detalle,
        version if version != version_anterior else no_update,
        {} if estado == "error" else {"display": "none"},
    )


@app.callback(Output('page','options'), Input('page','value'))
def menu_activo(page):
    return [{'label':html.Span([html.Span(ICONS[k],className='nav-symbol'),k],className='nav-selected' if k==page else 'nav-unselected'),'value':k} for k in PAGES]


@app.callback(
    Output("page-body", "children"),
    Input("page", "value"),
    Input("revision", "data"),
    Input("home-destination", "data"),
    Input("cierre-monitoreo", "data"),
    Input("gmail-version", "data"),
    State("modal-context", "data"),
)
def render_page(page, revision, destination, cierre, gmail_version, modal_context=None):
    # Una respuesta automática refresca Inicio, sin reconstruir formularios ni
    # reiniciar filtros en otra sección. Agenda ya tiene su propio pulso.
    if page != "Inicio" and set(ctx.triggered_prop_ids) == {"gmail-version.data"}:
        return no_update
    destination = destination or {}
    if page == "Clientes":
        # Tras guardar una ficha, el contexto del modal apunta a la ficha vigente.
        contexto = modal_context or {}
        seleccion = (
            contexto.get("key")
            if "revision.data" in ctx.triggered_prop_ids and contexto.get("kind") == "client"
            else None
        )
        return page_clients(seleccion)
    if page == "Recomendaciones":
        return page_recommendations(destination.get("filter", "todas"))
    if page == "Análisis energético":
        return page_monitor(destination.get("cid"), destination.get("retorno"), destination.get("caso"), destination.get("vivo", False))
    if page == "Agenda":
        return page_agenda(
            "confirmed" if destination.get("filter") == "visitas" else "cal"
        )
    return PAGES.get(page, page_home)()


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
        if key.startswith("vivo-notif|"):
            return "Análisis energético", {"cid": key.split("|", 2)[1], "vivo": True}
        if key.startswith("volver-rec|"):
            return "Recomendaciones", {"filter": key.split("|",1)[1]}
        return ("Agenda" if key == "visitas" else "Recomendaciones"), {"filter": key}
    return "Mapa", None


# ---------- Plantilla HTML; estilos en assets/style.css ----------
app.index_string = """<!DOCTYPE html><html lang="es"><head>{%metas%}<title>{%title%}</title>{%favicon%}{%css%}
</head><body>{%app_entry%}<footer>{%config%}{%scripts%}{%renderer%}</footer></body></html>"""

if __name__ == "__main__":
    init_db()
    from services.gmail_operativo import iniciar_gmail_guardado
    iniciar_gmail_guardado()
    print(f"Solar Manager · {DB.name} · {len(read('clientes'))} clientes")
    # Dash 2 y 3/4: usar run() cuando está disponible.
    app.run(host="127.0.0.1", port=8050, debug=False)
