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
