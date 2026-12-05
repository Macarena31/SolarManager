"""Vista de analisis energetico."""

from config import INICIO
from dash import Input
from dash import Output
from components.comunes import client_options
import dash_bootstrap_components as dbc
from dash import dcc
from services.perfiles import direccion
from components.comunes import empty
from components.graficos import energy_fig
from components.recomendaciones import exploration_panel
from services.formatos import fmt
from database import get_client
from components.comunes import home_link
from dash import html
from components.comunes import kpi
from components.comunes import link_cliente
from components.comunes import link_direccion
from components.comunes import opener
from components.comunes import panel
from components.vista_monitoreo_vivo import panel_vivo
import pandas as pd
from database import read_filtered
from components.graficos import rendimiento_fig
from components.comunes import title
from services.monitoreo_vivo import ultimo_dia_monitoreo
from services.fechas import fecha_visible


# ---------- Vista y callbacks de página ----------

def page_monitor(cid=None, retorno=None, caso=None, abrir_vivo=False, tab_actual=None):
    o = client_options()
    cierre = ultimo_dia_monitoreo()
    elegido = cid if any(x["value"] == cid for x in o) else (o[0]["value"] if o else None)
    tab_inicial = tab_actual if tab_actual in ("vivo", "individual", "criterios") else ("vivo" if abrir_vivo or not cid else "individual")
    return [
        html.Div([home_link("volver-rec|" + str(retorno), "← Volver a recomendaciones"), opener("regresar-caso", caso, "Volver al caso", outline=True)] if caso else [home_link("volver-rec|" + str(retorno), "← Volver a recomendaciones")], className="d-flex gap-3 mb-2") if retorno is not None else html.Div(),
        title(
            "Análisis energético",
            "Consulta el rendimiento de una instalación y la evidencia de sus problemas.",
        ),
        html.Div(
            [html.Label("Instalación · monitoreo y análisis", className="small muted"),
             dcc.Dropdown(id="monitor-client", options=o, value=elegido,
                          clearable=False, searchable=True, className="solar-busqueda-cliente")],
            id="monitor-selector-comun", className="mb-3",
        ),
        dbc.Tabs(
            [
                dbc.Tab(panel_vivo(), label="Monitoreo en vivo", tab_id="vivo"),
                dbc.Tab(
                    panel(
                        [
                            dbc.Row(
                                [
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
            active_tab=tab_inicial,
        ),
    ]

def monitor_content(cid, start, end, perdida=15, dias=3):
    if not cid:
        return empty("Selecciona un cliente.")
    c = get_client(cid)
    iid = c["id_instalacion"]
    hist = read_filtered("monitoreo", installation=iid)
    if hist.empty:
        eventos = read_filtered("bitacora", client=cid, installation=iid)
        altas = eventos.loc[eventos["titulo"].eq("Alta en Solar Manager"), "fecha"]
        if not altas.empty:
            fecha_alta = altas.min()
            mensaje = [
                html.Strong("Aún no hay jornadas completas de generación."),
                html.Div("El análisis diario estará disponible cuando se consoliden jornadas completas. La falta de historial no implica ausencia de fallas."),
                html.Small(f"Fecha de incorporación: {fecha_visible(fecha_alta)}.", className="d-block mt-2"),
            ]
            if c.get("estado_cliente") != "Inactivo":
                mensaje.append(html.Div("Consulta Monitoreo en vivo para revisar las muestras disponibles."))
            else:
                mensaje.append(html.Div("La instalación está inactiva."))
        else:
            mensaje = [html.Strong("Sin historial energético diario."),
                       html.Div("No hay jornadas consolidadas para esta instalación. Revisa el estado del monitoreo.")]
        return [link_cliente(cid, c["nombre_completo"], "monitor"),
                dbc.Alert(mensaje, color="light", className="mt-3")]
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


def registrar_callbacks_pagina(app):
    @app.callback(Output("monitor-vista", "data"), Input("monitor-client", "value"), Input("monitor-tabs", "active_tab"))
    def conservar_vista_monitor(cid, tab):
        from dash import no_update
        return {"cid": cid, "tab": tab} if cid else no_update

    @app.callback(
        Output("monitor-selector-comun", "style"),
        Input("monitor-tabs", "active_tab"),
    )
    def mostrar_selector_comun(tab):
        return {"display": "none"} if tab == "criterios" else {}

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
