"""Mapas Folium y navegación contextual sin escrituras en SQLite."""

import html as escape
import json


def safe_html(value):
    # Folium inserta el contenido en un literal de plantilla JavaScript.
    return (
        escape.escape(str(value))
        .replace("`", "&#96;")
        .replace("$", "&#36;")
        .replace("\\", "&#92;")
    )


import folium
from dash import html
from config import COLORS
from recursos_locales import configurar_mapa
from services.clientes import cartera
from services.perfiles import direccion
from components.comunes import link_cliente, empty, opener

from dash import Input
from dash import Output
from components.comunes import badge
import dash_bootstrap_components as dbc
from dash import dcc
from components.comunes import link_direccion
from components.comunes import options
from components.comunes import panel
import plotly.express as px
from database import read
from components.graficos import stylefig
from components.comunes import table
from components.comunes import title


def mapa_frame(c, scope, selected=False):
    c = c.dropna(subset=["lat", "lon"])
    if c.empty:
        return empty("No hay coordenadas disponibles para esta instalación.")
    m = configurar_mapa(
        folium.Map(
            location=[c.lat.mean(), c.lon.mean()],
            zoom_start=17 if selected else 10,
            tiles="OpenStreetMap",
        )
    )
    buttons = []
    for r in c.itertuples():
        cid = str(r.id_cliente)
        name = safe_html(r.nombre_completo)
        # El atributo HTML se escapa; el identificador viaja como JSON, no como código libre.
        js = safe_html(
            "window.parent.postMessage("
            + json.dumps({"type": "solar-map-client", "cid": cid})
            + ", window.parent.location.origin); return false;"
        )
        address = safe_html(direccion(r.calle, r.numero_sintetico, r.comuna))
        if not selected:
            address_js = safe_html(
                "window.parent.postMessage("
                + json.dumps(
                    {"type": "solar-map-location", "iid": str(r.id_instalacion)}
                )
                + ", window.parent.location.origin); return false;"
            )
            address = f'<a href="#" style="color:#146b4b" onclick="{address_js}">{address}</a>'
            buttons.append(
                html.Button(
                    "Ver ubicación",
                    id={
                        "type": "open-modal",
                        "kind": "map-location",
                        "key": f"{r.id_instalacion}|map-bridge-{scope}",
                    },
                    n_clicks=0,
                    type="button",
                    **{"data-map-location": str(r.id_instalacion)},
                    style={"display": "none"},
                    tabIndex=-1,
                )
            )
        detail = (
            f'<a href="#" style="color:#146b4b;font-weight:bold" onclick="{js}">{name}</a><br>'
            f"Instalación: {safe_html(r.id_instalacion)}<br>"
            f"Comuna: {safe_html(r.comuna)}<br>"
            f"Prioridad: {safe_html(r.nivel)}<br>"
            f"Dirección: {address}"
        )
        marker = folium.CircleMarker(
            [r.lat, r.lon],
            radius=9 if selected else 7,
            color=COLORS.get(r.nivel, "#64748b"),
            fill=True,
            fill_opacity=0.85,
            tooltip=name,
            popup=folium.Popup(detail, max_width=300, show=selected),
        ).add_to(m)
        buttons.append(
            html.Button(
                "Abrir ficha",
                id={
                    "type": "open-modal",
                    "kind": "client",
                    "key": f"{cid}|map-bridge-{scope}",
                },
                n_clicks=0,
                type="button",
                **{"data-map-client": cid},
                style={"display": "none"},
                tabIndex=-1,
            )
        )
    if len(c) > 1 and not selected:
        m.fit_bounds(c[["lat", "lon"]].values.tolist())
    return html.Div(
        [
            html.Iframe(
                srcDoc=m.get_root().render(),
                style={
                    "width": "100%",
                    "height": "420px" if selected else "520px",
                    "border": "0",
                    "borderRadius": "10px",
                },
                title="Mapa de instalaciones",
            ),
            *buttons,
        ],
        className="solar-map-frame",
    )


def mapa_individual(iid):
    from database import read_filtered

    clients = read_filtered("clientes", installation=iid)
    if clients.empty:
        raise ValueError("Instalación no encontrada.")
    c = cartera(clients.iloc[0].id_cliente, include_loss=False)
    c = c[c.id_instalacion.eq(iid)]
    if c.empty:
        raise ValueError("Instalación no encontrada.")
    r = c.iloc[0]
    return [
        html.H5(link_cliente(r.id_cliente, r.nombre_completo, "map-detail")),
        html.P(direccion(r.calle, r.numero_sintetico, r.comuna)),
        mapa_frame(c, "individual", selected=True),
        html.Div(
            opener("map-general", iid, "Ver en mapa general", outline=True),
            className="my-2",
        ),
        html.Small(
            "Cartografía © OpenStreetMap contributors. Ubicación referencial; numeración sintética.",
            className="muted",
        ),
    ]


# ---------- Vista y callbacks de página ----------

def map_content(town=None, level=None):
    c = cartera()
    c = c[c.estado_cliente.ne("Inactivo")]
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


def registrar_callbacks_pagina(app):
    @app.callback(
        Output("map-content", "children"),
        Input("map-town", "value"),
        Input("map-level", "value"),
    )
    def filter_map(town, level):
        return map_content(town, level)
