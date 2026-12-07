"""Mapas Folium y navegación contextual sin escrituras en SQLite."""

import html as escape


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

from dash import Input, State, ctx
from dash import Output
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


# El iframe no hereda CSS de Dash. Reutiliza las variables de navegacion.css
# para el enlace geográfico, sin alterar el mapa ni los colores de prioridad.
_POPUP_NAV = """<style>
.leaflet-popup-content a.solar-popup-client {
    color: #397E83; font-weight: 600; cursor: pointer; text-decoration: none;
}
.leaflet-popup-content a.solar-popup-address {
    color: var(--solar-popup-address, #89611D);
    font-weight: 400; cursor: pointer; text-decoration: none;
}
.leaflet-popup-content a.solar-popup-client:hover { color: #28656A; text-decoration: underline; }
.leaflet-popup-content a.solar-popup-address:hover {
    color: var(--solar-popup-address-hover, #674712); text-decoration: underline;
}
.leaflet-popup-content a.solar-popup-client:focus-visible,
.leaflet-popup-content a.solar-popup-address:focus-visible {
    outline: 2px solid currentColor; outline-offset: 2px;
}
</style>
<script>
(function () {
    function syncColors() {
        try {
            const css = window.parent.getComputedStyle(window.parent.document.documentElement);
            const root = document.documentElement;
            for (const [source, target] of [
                ['--solar-address-light', '--solar-popup-address'],
                ['--solar-address-hover-light', '--solar-popup-address-hover']
            ]) {
                const value = css.getPropertyValue(source).trim();
                if (value) root.style.setProperty(target, value);
            }
        } catch (_) { /* Fallback local para el popup blanco. */ }
    }
    syncColors();
    window.addEventListener('load', syncColors);
    document.addEventListener('click', function (event) {
        const link = event.target.closest('a[data-solar-map-client], a[data-solar-map-location]');
        if (!link) return;
        event.preventDefault();
        event.stopPropagation();
        const client = link.hasAttribute('data-solar-map-client');
        const message = client
            ? {type: 'solar-map-client', cid: link.dataset.solarMapClient}
            : {type: 'solar-map-location', iid: link.dataset.solarMapLocation};
        window.parent.postMessage(message, window.location.origin === 'null'
            ? window.parent.location.origin : window.location.origin);
    }, true);
})();
</script>"""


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
    m.get_root().html.add_child(folium.Element(_POPUP_NAV))
    buttons = []
    for r in c.itertuples():
        cid = str(r.id_cliente)
        name = safe_html(r.nombre_completo)
        # Los enlaces del popup delegan el clic a un único listener del iframe.
        # Los identificadores son atributos HTML escapados, nunca código JavaScript.
        address = safe_html(direccion(r.calle, r.numero_sintetico, r.comuna))
        if not selected:
            address = (
                f'<a href="#" class="solar-popup-address" '
                f'data-solar-map-location="{safe_html(r.id_instalacion)}">{address}</a>'
            )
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
            f'<a href="#" class="solar-popup-client" data-solar-map-client="{safe_html(cid)}">{name}</a><br>'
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

def _filtered_map(town=None, level=None):
    c = cartera()
    c = c[c.estado_cliente.ne("Inactivo")]
    if town:
        c = c[c.comuna.eq(town)]
    if level:
        c = c[c.nivel.eq(level)]
    c = c.dropna(subset=["lat", "lon"])
    return c


def map_content(town=None, level=None, *, filtered=None):
    c = _filtered_map(town, level) if filtered is None else filtered
    if c.empty:
        return empty("No hay coordenadas para este filtro.")
    return [
        mapa_frame(c, "general"),
        html.Small(
            "Cartografía © OpenStreetMap contributors. Ubicaciones de referencia, no clientes reales.",
            className="muted",
        ),
    ]


def map_coordinates(c):
    # Misma figura y custom_data: el callback de fichas sigue intacto.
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
    return dcc.Graph(
        config={"displayModeBar": False},
        id={"type": "client-graph", "scope": "map"},
        figure=stylefig(fig),
    )


def _map_records(c):
    # Solo los datos que ya se muestran en la tabla; conserva el orden de cartera().
    return [dict(iid=str(r.id_instalacion), cid=str(r.id_cliente),
                 name=str(r.nombre_completo),
                 address=str(direccion(r.calle, r.numero_sintetico, r.comuna)),
                 priority=str(r.nivel)) for r in c.itertuples()]


def _map_slice(records, page, size):
    size = 10 if str(size) == "10" else 5
    count = len(records)
    pages = max(1, (count + size - 1) // size)
    page = max(1, min(int(page or 1), pages))
    start = (page - 1) * size
    return records[start:start + size], page, pages, start


def _map_priority(level):
    tone = {"Alta": "high", "Media": "medium", "Baja": "low"}.get(level, "none")
    return html.Span([
        html.Span(className="prisma-map-priority-dot",
                  style={"backgroundColor": COLORS.get(level, "#64748b")},
                  **{"aria-hidden": "true"}),
        level,
    ], className="prisma-map-priority " + tone)


def _map_table(records, page, size):
    rows, page, pages, start = _map_slice(records, page, size)
    count = len(records)
    summary = (f"Mostrando {start + 1}–{start + len(rows)} de {count} instalaciones · Página {page} de {pages}"
               if count else "0 instalaciones con coordenadas para los filtros seleccionados")
    body = table(
        ["Instalación", "Cliente", "Dirección referencial", "Prioridad"],
        [[r["iid"], link_cliente(r["cid"], r["name"], "map-table"),
          link_direccion(r["iid"], r["address"], "map-table"),
          _map_priority(r["priority"])] for r in rows],
    ) if rows else empty("No hay instalaciones para mostrar.")
    return body, summary, page, pages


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
                        dbc.Col(
                            html.Button(
                                [html.Span(className="prisma-map-coord-icon", **{"aria-hidden": "true"}),
                                 html.Span("Coordenadas")],
                                id="map-coordinate-toggle",
                                type="button",
                                n_clicks=0,
                                title="Mostrar u ocultar el gráfico de coordenadas de las instalaciones (vista alternativa al mapa base)",
                                className="prisma-map-coordinate-toggle",
                                **{"aria-expanded": "false", "aria-controls": "map-coordinate-panel"},
                            ),
                            width="auto",
                        ),
                    ],
                    className="g-2 mb-3 prisma-map-toolbar",
                ),
                html.Div(id="map-content"),
                dbc.Collapse(
                    html.Section([
                        html.H5("Vista alternativa de coordenadas", className="prisma-map-coord-title"),
                        html.P("Selecciona un punto para abrir la ficha del cliente.", className="muted prisma-map-coord-hint"),
                        html.Div(id="map-coordinate-graph"),
                    ], className="prisma-map-coord-card"),
                    id="map-coordinate-panel",
                    is_open=False,
                ),
                dcc.Store(id="map-table-records", storage_type="memory"),
                html.Section([
                    html.Div([
                        html.Div([
                            html.H5("Instalaciones en el mapa", className="prisma-map-list-title"),
                            html.Div(id="map-table-count", className="muted prisma-map-count"),
                        ]),
                        html.Div([
                            html.Label("Por página", htmlFor="map-table-size"),
                            dcc.Dropdown(id="map-table-size", options=[
                                {"label": "5", "value": 5}, {"label": "10", "value": 10}],
                                value=5, clearable=False, searchable=False),
                        ], className="prisma-map-size"),
                    ], className="prisma-map-list-head"),
                    html.Div(id="map-table-list"),
                    dbc.Pagination(id="map-table-page", active_page=1, max_value=1,
                                   first_last=True, previous_next=True, className="mt-3 mb-0"),
                ], id="map-results"),
            ]
        ),
    ]


def registrar_callbacks_pagina(app):
    app.clientside_callback(
        """function(clicks, isOpen) {
            if (!clicks) return [window.dash_clientside.no_update, window.dash_clientside.no_update];
            const next = !isOpen;
            if (next) {
                // Espera la transición de Collapse y permite a Plotly ajustar su ancho.
                window.setTimeout(function() {
                    const panel = document.getElementById('map-coordinate-panel');
                    const button = document.getElementById('map-coordinate-toggle');
                    if (!panel || !button || button.getAttribute('aria-expanded') !== 'true') return;
                    window.dispatchEvent(new Event('resize'));
                    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
                    panel.scrollIntoView({behavior: reduce ? 'auto' : 'smooth', block: 'start'});
                }, 400);
            }
            return [next, next ? 'true' : 'false'];
        }""",
        Output("map-coordinate-panel", "is_open"),
        Output("map-coordinate-toggle", "aria-expanded"),
        Input("map-coordinate-toggle", "n_clicks"),
        State("map-coordinate-panel", "is_open"),
        prevent_initial_call=True,
    )

    @app.callback(
        Output("map-content", "children"),
        Output("map-table-records", "data"),
        Output("map-coordinate-graph", "children"),
        Input("map-town", "value"),
        Input("map-level", "value"),
    )
    def filter_map(town, level):
        c = _filtered_map(town, level)
        return map_content(filtered=c), _map_records(c), map_coordinates(c)

    @app.callback(
        Output("map-table-list", "children"),
        Output("map-table-count", "children"),
        Output("map-table-page", "active_page"),
        Output("map-table-page", "max_value"),
        Input("map-table-records", "data"),
        Input("map-table-size", "value"),
        Input("map-table-page", "active_page"),
    )
    def paginate_map(records, size, page):
        if ctx.triggered_id != "map-table-page":
            page = 1
        return _map_table(records or [], page, size)

