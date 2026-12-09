# -*- coding: utf-8 -*-
"""Solar Manager | avance funcional (datos sintéticos).
Ejecutar desde el repositorio: python solarmanager.py
CSV de origen: ingenieria_datos/datos_sinteticos/
SQLite local: solarmanager_integrado.db (se inicializa una sola vez).
"""

import sqlite3
import sys
from pathlib import Path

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
from recursos_locales import VENDOR, local_or_remote, DATE_FNS_ES_URL
from flask import send_from_directory

app = Dash(
    __name__,
    external_stylesheets=[local_or_remote("bootstrap.min.css", dbc.themes.BOOTSTRAP)],
    external_scripts=[local_or_remote("date-fns-es.min.js", DATE_FNS_ES_URL)],
    suppress_callback_exceptions=True,
    title="Solar Manager",
)


registrar_callbacks(app)
from components.bandeja_flotante import (
    widget_notificaciones,
    registrar_centro_notificaciones,
)

registrar_centro_notificaciones(app)
from components.vista_pauta_tecnica import registrar_rutas_pauta

registrar_rutas_pauta(app)


@app.server.route("/solar-static/<path:filename>")
def solar_static(filename):
    return send_from_directory(VENDOR, filename, max_age=86400)


from components.inicio import page_home
from components.analisis_energetico import page_monitor
from components.analisis_energetico import (
    registrar_callbacks_pagina as registrar_analisis_energetico,
)
from components.mapas import page_map
from components.mapas import registrar_callbacks_pagina as registrar_mapas
from components.calendario import registrar_callbacks_pagina as registrar_calendario
from components.agenda_jornadas import (
    page_agenda,
    registrar_callbacks_pagina as registrar_solicitudes,
)
from components.recomendaciones import (
    registrar_callbacks_pagina as registrar_recomendaciones,
)
from components.cartera_clientes import (
    registrar_callbacks_pagina as registrar_cartera_clientes,
)
from components.modales import registrar_callbacks_pagina as registrar_modales
from components.mi_trabajo import (
    acceso_mi_trabajo,
    panel_mi_trabajo,
    registrar_mi_trabajo,
)

PAGES = {
    "Inicio": page_home,
    "Clientes": page_clients,
    "Análisis energético": page_monitor,
    "Recomendaciones": page_recommendations,
    "Agenda": page_agenda,
    "Mapa": page_map,
}
ICONS = {
    "Inicio": "home",
    "Clientes": "users",
    "Análisis energético": "chart",
    "Recomendaciones": "clipboard",
    "Agenda": "calendar",
    "Mapa": "map",
}

registrar_analisis_energetico(app)
registrar_mapas(app)
registrar_calendario(app)
registrar_solicitudes(app)
registrar_recomendaciones(app)
registrar_cartera_clientes(app)
registrar_modales(app)
registrar_mi_trabajo(app)

# Centro de ayuda opcional: su carpeta es independiente del funcionamiento operativo.
_TUTORIAL_DIR = Path(__file__).resolve().parent / "assets" / "tutorial"
_TUTORIAL_ENABLED = all(
    (_TUTORIAL_DIR / name).is_file()
    for name in (
        "10-tour-colors.css",
        "20-tour-layout.css",
        "10-tour-config.js",
        "30-tour-engine.js",
    )
)

app.layout = html.Div(
    [
        dcc.Store(id="revision", data=0),
        dcc.Store(id="cierre-monitoreo"),
        dcc.Store(id="gmail-version"),
        dcc.Interval(id="pulso-operativo", interval=60000, n_intervals=0),
        dcc.Store(id="modal-context"),
        dcc.Store(id="monitor-vista"),
        dcc.Store(id="home-destination"),
        dbc.Row(
            [
                dbc.Col(
                    html.Div(
                        [
                            html.Button(
                                [
                                    html.Span(
                                        className="orbita-toggle-icon",
                                        **{"aria-hidden": "true"},
                                    ),
                                    html.Span(
                                        "Plegar menú",
                                        className="orbita-nav-text",
                                        id="orbita-menu-label",
                                    ),
                                ],
                                id="orbita-menu-toggle",
                                type="button",
                                title="Plegar o desplegar menú",
                                **{
                                    "aria-label": "Plegar o desplegar menú",
                                    "aria-expanded": "false",
                                    "aria-controls": "page",
                                },
                            ),
                            dcc.RadioItems(
                                id="page",
                                options=[
                                    {
                                        "label": html.Span(
                                            [
                                                html.Span(
                                                    className=f"nav-symbol orbita-icon-{ICONS[k]}"
                                                ),
                                                html.Span(
                                                    k, className="orbita-nav-text"
                                                ),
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
                            acceso_mi_trabajo(),
                            html.Div(
                                [
                                    *(
                                        [
                                            html.Button(
                                                [
                                                    html.Span(
                                                        "?",
                                                        className="prisma-help-icon",
                                                        **{"aria-hidden": "true"},
                                                    ),
                                                    html.Span(
                                                        "Centro de ayuda",
                                                        className="orbita-nav-text",
                                                    ),
                                                ],
                                                id="prisma-help-toggle",
                                                type="button",
                                                title="Centro de ayuda",
                                                **{
                                                    "aria-label": "Centro de ayuda",
                                                    "aria-haspopup": "dialog",
                                                },
                                            )
                                        ]
                                        if _TUTORIAL_ENABLED
                                        else []
                                    ),
                                    html.Button(
                                        [
                                            html.Span(
                                                className="solar-mode-icon",
                                                **{"aria-hidden": "true"},
                                            ),
                                            html.Span(
                                                "Modo oscuro",
                                                id="solar-mode-label",
                                                className="orbita-nav-text",
                                            ),
                                        ],
                                        id="solar-mode-toggle",
                                        type="button",
                                        title="Activar modo oscuro",
                                        **{
                                            "aria-label": "Activar modo oscuro",
                                            "aria-pressed": "false",
                                        },
                                    ),
                                    html.Small(
                                        "Proyecto académico · UV",
                                        className="solar-scenario",
                                    ),
                                ],
                                className="sidebar-foot",
                            ),
                        ],
                        className="sidebar",
                    ),
                    xs=12,
                    md=3,
                    lg=2,
                    className="orbita-sidebar-col",
                ),
                dbc.Col(
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Div(
                                        [
                                            html.Span(
                                                className="solar-logo",
                                                **{"aria-hidden": "true"},
                                            ),
                                            html.Div(
                                                [
                                                    html.Div(
                                                        "Solar Manager",
                                                        className="solar-brand-name",
                                                    ),
                                                    html.Div(
                                                        "Gestión fotovoltaica",
                                                        className="solar-brand-sub",
                                                    ),
                                                    html.Div(
                                                        id="solar-cartera",
                                                        className="solar-cartera",
                                                    ),
                                                ]
                                            ),
                                        ],
                                        className="orbita-top-left",
                                    ),
                                    html.Div(
                                        [
                                            html.Div(
                                                [
                                                    html.Span(
                                                        [
                                                            html.Span(
                                                                "Gmail",
                                                                className="gmail-marca",
                                                            ),
                                                            html.Span(
                                                                "comprobando",
                                                                className="gmail-texto-estado",
                                                            ),
                                                        ],
                                                        id="gmail-estado",
                                                        className="gmail-estado gmail-conectando",
                                                        role="status",
                                                    ),
                                                    html.Button(
                                                        "↻",
                                                        id="gmail-reconectar",
                                                        n_clicks=0,
                                                        type="button",
                                                        title="Reconectar Gmail ahora",
                                                        className="gmail-reconectar",
                                                        style={"display": "none"},
                                                        **{
                                                            "aria-label": "Reconectar Gmail ahora"
                                                        },
                                                    ),
                                                ],
                                                className="gmail-estado-grupo",
                                            ),
                                            html.Div(
                                                id="fecha-operativa-etiqueta",
                                                className="solar-clock",
                                            ),
                                            widget_notificaciones(),
                                        ],
                                        className="topbar-estados",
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
                    className="orbita-main-col",
                ),
            ],
            className="g-0",
        ),
        panel_mi_trabajo(),
        dbc.Modal(
            [
                dbc.ModalHeader(
                    [
                        dbc.ModalTitle(id="modal-title"),
                        html.Button(
                            "×",
                            id="close-modal-all",
                            n_clicks=0,
                            type="button",
                            className="solar-modal-x",
                            title="Cerrar todos los detalles",
                            **{"aria-label": "Cerrar todos los modales"},
                        ),
                    ],
                    close_button=False,
                ),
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
    Output("solar-cartera", "children"),
    Input("pulso-operativo", "n_intervals"),
    State("cierre-monitoreo", "data"),
)
def actualizar_cierre_operativo(n, anterior):
    estado = {"cierre": str(ultimo_dia_monitoreo()), "fecha": str(hoy())}
    from services.tiempo_agenda import ahora

    momento = ahora()
    dias = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
    meses = (
        "enero",
        "febrero",
        "marzo",
        "abril",
        "mayo",
        "junio",
        "julio",
        "agosto",
        "septiembre",
        "octubre",
        "noviembre",
        "diciembre",
    )
    fecha = f"{dias[momento.weekday()]}, {momento.day} de {meses[momento.month - 1]} de {momento.year}"
    real = modo_reloj() == "real"
    etiqueta = [
        html.Div(
            momento.strftime("%H:%M") if real else "Demo", className="solar-clock-time"
        ),
        html.Div(fecha, className="solar-clock-date"),
        html.Small("Chile" if real else "Fecha simulada", className="solar-clock-zone"),
    ]
    cartera = f"{int(read('clientes').estado_cliente.ne('Inactivo').sum())} instalaciones activas"
    return (estado if estado != anterior else no_update), etiqueta, cartera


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
    from services.gmail_operativo import (
        estado_conexion,
        version_respuestas,
        reconectar_ahora,
    )

    if ctx.triggered_id == "gmail-reconectar" and clicks:
        reconectar_ahora()
    estado, detalle = estado_conexion()
    texto = {
        "conectado": "conectado",
        "conectando": "conectando…",
        "sin-configurar": "sin configurar",
        "error": "sin conexión",
    }.get(estado, "sin conexión")
    try:
        version = version_respuestas()
    except sqlite3.Error:
        version = version_anterior  # Reintentar en el siguiente pulso.
    return (
        [
            html.Span("Gmail", className="gmail-marca"),
            html.Span(texto, className="gmail-texto-estado"),
        ],
        "gmail-estado gmail-" + estado,
        detalle,
        version if version != version_anterior else no_update,
        {} if estado == "error" else {"display": "none"},
    )


@app.callback(Output("page", "options"), Input("page", "value"))
def menu_activo(page):
    return [
        {
            "label": html.Span(
                [
                    html.Span(className=f"nav-symbol orbita-icon-{ICONS[k]}"),
                    html.Span(k, className="orbita-nav-text"),
                ],
                className="nav-selected" if k == page else "nav-unselected",
            ),
            "value": k,
        }
        for k in PAGES
    ]


@app.callback(
    Output("page-body", "children"),
    Input("page", "value"),
    Input("revision", "data"),
    Input("home-destination", "data"),
    Input("cierre-monitoreo", "data"),
    Input("gmail-version", "data"),
    State("modal-context", "data"),
    State("monitor-vista", "data"),
    State("agenda-nav-context", "data", allow_optional=True),
)
def render_page(
    page,
    revision,
    destination,
    cierre,
    gmail_version,
    modal_context=None,
    monitor_vista=None,
    agenda_nav=None,
):
    # Una respuesta automática refresca Inicio, sin reconstruir formularios ni
    # reiniciar filtros en otra sección. Agenda actualiza sus listados por separado.
    if page != "Inicio" and set(ctx.triggered_prop_ids) == {"gmail-version.data"}:
        return no_update
    destination = destination or {}
    if page == "Clientes":
        # Tras guardar una ficha, el contexto del modal apunta a la ficha vigente.
        contexto = modal_context or {}
        seleccion = (
            contexto.get("key")
            if "revision.data" in ctx.triggered_prop_ids
            and contexto.get("kind") == "client"
            else None
        )
        return page_clients(seleccion)
    if page == "Recomendaciones":
        return page_recommendations(
            destination.get("filter", "todas"),
            destination.get("rec_status", "cola-pendientes"),
            destination.get("rec_active_only", False),
        )
    if page == "Análisis energético":
        # Una revisión de datos no debe devolver el selector al primer cliente.
        # La navegación explícita (Inicio, avisos, caso) conserva su prioridad.
        cambios = set(ctx.triggered_prop_ids)
        vista = monitor_vista or {}
        if (
            cambios
            and cambios
            <= {"revision.data", "cierre-monitoreo.data", "gmail-version.data"}
            and vista.get("cid")
        ):
            return page_monitor(
                vista["cid"],
                destination.get("retorno"),
                destination.get("caso"),
                destination.get("vivo", False),
                tab_actual=vista.get("tab"),
            )
        return page_monitor(
            destination.get("cid"),
            destination.get("retorno"),
            destination.get("caso"),
            destination.get("vivo", False),
        )
    if page == "Agenda":
        cambios = set(ctx.triggered_prop_ids)
        if (
            agenda_nav
            and cambios
            and cambios
            <= {"revision.data", "cierre-monitoreo.data", "gmail-version.data"}
        ):
            return page_agenda(
                agenda_nav["section"],
                agenda_nav["fecha"],
                agenda_nav["clave"],
                agenda_nav["modo"],
            )
        # Un acceso directo no debe reutilizar un destino anterior de Inicio.
        destino = destination if "home-destination.data" in cambios else {}
        return page_agenda(
            fecha_inicial=destino.get("agenda_fecha"),
            clave_navegacion=destino.get("agenda_clave"),
            modo_inicial=destino.get("agenda_modo", "Mes"),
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
    group = ctx.inputs_list[
        1
        if trigger.get("type") == "home-nav"
        else 2
        if trigger.get("kind") == "analisis-caso"
        else 3
        if trigger.get("kind") == "regresar-caso"
        else 0
    ]
    if not any(x.get("id") == trigger and x.get("value", 0) for x in group):
        return no_update, no_update
    if trigger.get("kind") == "regresar-caso":
        from services.prioridad_operativa import destino_recomendaciones

        return "Recomendaciones", destino_recomendaciones(
            trigger["key"].split("|", 2)[1]
        )
    if trigger.get("kind") == "analisis-caso":
        cid, category, ids = trigger["key"].split("|", 2)
        if category == "vivo-ficha":
            return "Análisis energético", {"cid": cid, "vivo": True}
        return "Análisis energético", {
            "cid": cid,
            "retorno": category,
            "caso": trigger["key"],
        }
    if trigger.get("type") == "home-nav":
        key = trigger["key"]
        if key.startswith("agenda-dia|"):
            from uuid import uuid4
            from services.fechas import to_date

            fecha = to_date(key.split("|", 2)[1])
            if fecha is None:
                return no_update, no_update
            return "Agenda", {
                "agenda_fecha": str(fecha),
                "agenda_clave": str(uuid4()),
                "agenda_modo": "Día",
            }
        if key.startswith("vivo-notif|"):
            return "Análisis energético", {"cid": key.split("|", 2)[1], "vivo": True}
        if key.startswith("volver-rec|"):
            from services.prioridad_operativa import destino_recomendaciones

            return "Recomendaciones", destino_recomendaciones(key.split("|", 1)[1])
        if key.startswith("rec|"):
            _, categoria, estado = key.split("|", 2)
            return "Recomendaciones", {
                "filter": categoria,
                "rec_status": estado,
                "rec_active_only": True,
            }
        if key == "visitas":
            from uuid import uuid4
            from services.fechas import hoy

            return "Agenda", {
                "agenda_fecha": str(hoy()),
                "agenda_clave": str(uuid4()),
                "agenda_modo": "Mes",
            }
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
    app.run(
        host="127.0.0.1",
        port=8050,
        debug=False,
        dev_tools_ui=True,
        dev_tools_props_check=True,
        dev_tools_hot_reload=False,
        use_reloader=False,
        use_debugger=False,
    )
