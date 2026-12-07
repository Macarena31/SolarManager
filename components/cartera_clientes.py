"""Vista administrativa de clientes."""

from dash import dcc, html
import dash_bootstrap_components as dbc
from database import read
from components.comunes import (
    title,
    panel,
    options,
    opcion_cliente,
    opener,
    link_cliente,
    link_direccion,
    table,
    empty,
)
from services.perfiles import direccion
from services.formatos import fmt, txt
from services.clientes import datos_cartera, filtrar_cartera, paginar

from dash import Input
from dash import Output, State
from dash import ctx

ORDENES = [
    ("Nombre A–Z", "nombre"),
    ("Nombre Z–A", "nombre_desc"),
    ("Potencia: menor a mayor", "potencia"),
    ("Potencia: mayor a menor", "potencia_desc"),
    ("Paneles: menor a mayor", "paneles"),
    ("Paneles: mayor a menor", "paneles_desc"),
]


def opciones_busqueda(c, estado="Activo", town=None):
    """El buscador y la tabla deben respetar los mismos filtros de cartera."""
    if estado in ("Activo", "Inactivo"):
        c = c[c.estado_cliente.eq(estado)]
    if town:
        c = c[c.comuna.eq(town)]
    resultado = []
    for r in c.sort_values(["nombre_completo", "id_cliente"]).itertuples():
        etiqueta = f"{r.nombre_completo} · {r.id_cliente} · {r.comuna}"
        if estado == "todos":
            etiqueta += " · Archivado" if r.estado_cliente == "Inactivo" else " · Activo"
        resultado.append(opcion_cliente(etiqueta, r.id_cliente))
    return resultado


def seleccion_valida(opciones, seleccion):
    return seleccion if any(o["value"] == seleccion for o in opciones) else None


def page_clients(seleccion=None):
    c = read("clientes")
    opciones = opciones_busqueda(c)

    # El buscador está en el carril superior; el tamaño de página, entre los filtros.
    # Se conservan IDs, opciones, valores y callbacks.
    return [
        html.Div(
            [
                html.H3("Clientes", className="mb-1"),
                html.P("Cartera y fichas individuales.", className="muted mb-3"),
                html.Div(
                    [
                        html.Div(
                            dcc.Dropdown(
                                id="client-search",
                                className="solar-busqueda-cliente",
                                options=opciones,
                                value=seleccion_valida(opciones, seleccion),
                                placeholder="Escribe nombre, apellido o identificador",
                                searchable=True,
                                clearable=True,
                            ),
                            className="prisma-client-search",
                        ),
                    ],
                    className="prisma-client-strip-controls",
                ),
            ],
            className="prisma-client-strip",
        ),
        panel(
            [
                html.Div(
                    [
                        html.Div(
                            [
                                html.Label("Comuna", htmlFor="client-town"),
                                dcc.Dropdown(
                                    id="client-town",
                                    options=options(sorted(c.comuna.dropna().unique())),
                                    placeholder="Todas las comunas",
                                    searchable=False,
                                    clearable=True,
                                ),
                            ]
                        ),
                        html.Div(
                            [
                                html.Label("Estado del cliente", htmlFor="client-state"),
                                dcc.Dropdown(
                                    id="client-state",
                                    options=[
                                        {"label": "Todos", "value": "todos"},
                                        {"label": "Activos", "value": "Activo"},
                                        {"label": "Archivados", "value": "Inactivo"},
                                    ],
                                    value="Activo",
                                    searchable=False,
                                    clearable=False,
                                ),
                            ]
                        ),
                        html.Div(
                            [
                                html.Label("Ordenar por", htmlFor="client-order"),
                                dcc.Dropdown(
                                    id="client-order",
                                    options=[{"label": l, "value": v} for l, v in ORDENES],
                                    value="nombre",
                                    searchable=False,
                                    clearable=False,
                                ),
                            ]
                        ),
                        html.Div(
                            [
                                html.Label("Por página", htmlFor="client-size"),
                                dcc.Dropdown(
                                    id="client-size",
                                    options=[{"label": str(n), "value": n} for n in (5, 10, 20, 50)],
                                    value=5,
                                    searchable=False,
                                    clearable=False,
                                ),
                            ],
                            className="prisma-client-size",
                        ),
                        opener(
                            "registrar-instalacion",
                            "new",
                            "+ Registrar instalación",
                            "success",
                            className="prisma-client-register",
                        ),
                    ],
                    className="prisma-client-filters",
                ),
                html.Div(id="client-list"),
                dbc.Pagination(
                    id="client-pagination",
                    active_page=1,
                    max_value=1,
                    first_last=True,
                    previous_next=True,
                    className="mt-3 mb-0",
                ),
            ],
            "client-directory",
        ),
    ]


def client_list(search, town, estado, orden, page, size):
    c = datos_cartera()
    filtered = filtrar_cartera(c, search, town, estado, orden)
    rows, page, pages, start = paginar(filtered, page, size)
    colors = {
        "Interrupción de generación": "critical",
        "Sin comunicación": "critical",
        "Bajo rendimiento": "warning",
        "Sin alertas energéticas": "normal",
        "Sin datos observados": "unknown",
    }
    preventivos = {"Al día": "normal", "Próximo a vencer": "warning", "Vencido": "critical"}
    body = []
    for r in rows.itertuples():
        preventivo = getattr(r, "estado_preventivo", None)
        if not isinstance(preventivo, str) or preventivo not in preventivos:
            preventivo = "Sin datos"
        body.append(
            [
                html.Div(
                    [
                        link_cliente(r.id_cliente, r.nombre_completo, "name"),
                        html.Small(f" · {r.id_cliente} · Archivado", className="muted")
                        if r.estado_cliente == "Inactivo"
                        else html.Small(f" · {r.id_cliente}", className="muted"),
                        html.Div(
                            link_direccion(
                                r.id_instalacion,
                                direccion(r.calle, r.numero_sintetico, r.comuna),
                                "cartera",
                            ),
                            className="client-address",
                        ),
                    ]
                ),
                txt(r.cantidad_paneles),
                fmt(r.potencia_mostrada, 2),
                html.Small("Histórico · sin monitoreo activo", className="muted") if r.estado_cliente == "Inactivo" else html.Div(
                    [
                        html.Div(
                            [html.Span(className="client-state-dot"), label],
                            className="client-state " + colors[label],
                        )
                        for label in r.estado_tecnico
                    ]
                ),
                html.Small("Histórico", className="muted") if r.estado_cliente == "Inactivo" else html.Div(
                    [html.Span(className="client-state-dot"), preventivo],
                    className="client-state " + preventivos.get(preventivo, "unknown"),
                ),
            ]
        )
    count = (
        f"Mostrando {start + 1}–{start + len(rows)} de {len(filtered)} clientes · Cartera activa: {int(c.estado_cliente.ne('Inactivo').sum())}"
        if len(rows)
        else f"0 coincidencias · Cartera activa: {int(c.estado_cliente.eq('Activo').sum())}"
    )
    return (
        [
            html.Div(count, className="muted small mb-2"),
            table(
                [
                    "Cliente y dirección referencial",
                    "Paneles",
                    "Potencia DC (kWp)",
                    "Estado energético",
                    "Estado de mantención",
                ],
                body,
            )
            if body
            else empty("No se encontraron clientes."),
            html.Small(
                "Estado energético según alertas activas; su ausencia no garantiza ausencia de fallas. Estado de mantención según vencimiento preventivo.",
                className="muted client-note",
            ),
        ],
        page,
        pages,
    )


# ---------- Vista y callbacks de página ----------

def registrar_callbacks_pagina(app):
    @app.callback(
        Output("client-search", "options"),
        Output("client-search", "value"),
        Input("client-state", "value"),
        Input("client-town", "value"),
        State("client-search", "value"),
    )
    def actualizar_buscador(estado, town, seleccion):
        opciones = opciones_busqueda(read("clientes"), estado, town)
        return opciones, seleccion_valida(opciones, seleccion)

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
