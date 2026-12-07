"""Vista de analisis energetico."""

from config import INICIO
from dash import Input
from dash import Output
from components.comunes import client_options, selector_rango_fechas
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
        html.Div(
            [html.Label("Instalación", className="prisma-monitor-label", htmlFor="monitor-client"),
             dcc.Dropdown(id="monitor-client", options=o, value=elegido,
                          clearable=False, searchable=True, className="solar-busqueda-cliente")],
            id="monitor-selector-comun", className="prisma-monitor-selector",
        ),
        dbc.Tabs(
            [
                dbc.Tab(panel_vivo(), label="Monitoreo en vivo", tab_id="vivo"),
                dbc.Tab(
                    panel(
                        [
                            html.Div(
                                [html.Label("Período de análisis", className="prisma-individual-periodo-label"),
                                 selector_rango_fechas(
                                     id="monitor-range", start_date=INICIO,
                                     end_date=cierre, min_date_allowed=INICIO,
                                     max_date_allowed=cierre,
                                 )],
                                className="prisma-individual-periodo",
                            ),
                            html.Div(id="monitor-content", className="prisma-individual-contenido"),
                        ], extra="prisma-individual"
                    ),
                    label="Análisis de instalación",
                    tab_id="individual",
                ),
                dbc.Tab(
                    exploration_panel(),
                    label="Evaluación del detector",
                    tab_id="criterios",
                ),
            ],
            id="monitor-tabs",
            active_tab=tab_inicial,
        ),
    ]

def _individual_identidad(cid, c):
    return html.Div(
        [link_cliente(cid, c["nombre_completo"], "monitor"),
         html.Div(link_direccion(c["id_instalacion"], direccion(
             c.get("calle"), c.get("numero_sintetico"), c.get("comuna")
         ), "monitor"), className="prisma-individual-direccion")],
        className="prisma-individual-identidad",
    )


def _individual_kpi(label, value, sub=""):
    return html.Div([html.Div(label, className="prisma-individual-kpi-label"),
                     html.Div(str(value), className="kpi"),
                     html.Div(sub, className="solar-nota-auxiliar") if sub else None],
                    className="prisma-individual-kpi")


def _individual_figura(fig, *, altura):
    """Formato local: no cambia datos, formas ni reglas de detección."""
    fig.update_layout(
        height=altura, autosize=True, separators=",.",
        font=dict(family="Segoe UI, Arial, sans-serif", size=14),
        margin=dict(l=55, r=20, t=15, b=65),
        legend=dict(orientation="h", x=0, y=-.19, yanchor="top", font=dict(size=14), traceorder="normal"),
    )
    # Fechas numéricas inequívocas en español, también al ampliar el gráfico.
    fig.update_xaxes(tickformat="%d/%m/%Y", hoverformat="%d/%m/%Y", automargin=True)
    fig.update_yaxes(automargin=True)
    orden = {"Esperada": 0, "Observada": 1, "Día bajo el umbral": 3,
             "Sin dato observado (marca en esperada)": 4}
    for trace in fig.data:
        if trace.hovertemplate is not None or trace.hoveron == "fills":
            continue
        trace.legendrank = orden.get(trace.name, 2)
        if trace.name == "Sin dato observado (marca en esperada)":
            trace.name = "Sin dato observado"
            trace.hovertemplate = "%{x|%d/%m/%Y}<br>Sin medición observada<br>Energía esperada: %{y:.2f} kWh<extra></extra>"
        else:
            trace.hovertemplate = "%{x|%d/%m/%Y}<br>%{fullData.name}: %{y:.2f} kWh<extra></extra>"
    return dcc.Graph(figure=fig, config={"displayModeBar": False},
                     className="prisma-individual-plot", responsive=True, style={"height": f"{altura}px"})


def monitor_content(cid, start, end, perdida=15, dias=3):
    if not cid:
        return html.Div(empty("Selecciona un cliente."), className="prisma-individual-seccion")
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
        return [_individual_identidad(cid, c),
                html.Div(mensaje, className="prisma-individual-estado prisma-individual-seccion")]
    hist["fecha"] = pd.to_datetime(hist.fecha).dt.normalize()
    # SQLite puede devolver una columna sin mediciones como object/None.
    # Normalizar a NaN conserva la ausencia de datos y evita comparaciones inválidas.
    for columna in ("energia_esperada_kwh", "energia_observada_kwh"):
        hist[columna] = pd.to_numeric(hist[columna], errors="coerce")
    cierre = ultimo_dia_monitoreo()
    start, end = pd.Timestamp(start or INICIO), pd.Timestamp(end or cierre)
    m = hist[hist.fecha.between(start, end)].sort_values("fecha")
    if m.empty:
        return [_individual_identidad(cid, c),
                html.Div(empty("No hay registros en el período seleccionado."), className="prisma-individual-seccion")]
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
        status = [html.Strong("Requiere revisión al cierre del historial."),
                  html.Div(signals + ". Consulta Recomendaciones para decidir la acción.")]
        status_class = "prisma-individual-revision"
    elif last.fecha != pd.Timestamp(cierre) or pd.isna(last.energia_observada_kwh):
        status = [html.Strong("Información insuficiente"),
                  html.Div("No se puede confirmar el estado al cierre del historial.")]
        status_class = "prisma-individual-insuficiente"
    else:
        status = [html.Strong("Sin episodios energéticos vigentes"),
                  html.Div("Al cierre del historial según el criterio aplicado. Esto no garantiza ausencia de fallas.")]
        status_class = "prisma-individual-neutro"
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
        _individual_identidad(cid, c),
        html.Div([
            *status,
            html.Div(
                f"Estado al {fecha_visible(cierre)} · criterio vigente: pérdida superior al {perdida:g}% durante {dias} días consecutivos elegibles.",
                className="solar-nota-auxiliar",
            ),
        ], className=f"prisma-individual-estado prisma-individual-seccion {status_class}"),
        html.Div([
            _individual_kpi("Rendimiento del período", fmt(ratio, 1, " %")),
            _individual_kpi("Déficit neto comparable", fmt(deficit, 1, " kWh")),
            _individual_kpi("Energía observada", fmt(observed if len(v) else None, 1, " kWh")),
            _individual_kpi("Días sin dato observado", int(m.energia_observada_kwh.isna().sum()),
                            f"De {len(m)} días registrados"),
        ], className="prisma-individual-kpis prisma-individual-seccion"),
        html.Div([
            html.H5("Rendimiento relativo diario", className="prisma-individual-grafico-titulo"),
            html.Div("¿Qué tan bien produce la instalación respecto de lo esperado? Cada punto corresponde a un día.", className="solar-nota-auxiliar"),
            html.P(description, className="prisma-individual-descripcion"),
            _individual_figura(rendimiento_fig(iid, m, perdida, dias, episodios=selected), altura=335),
            html.Div([
                html.Span([html.Span(className="prisma-individual-muestra muestra-episodio"), "Bajo rendimiento o interrupción"]),
                html.Span([html.Span(className="prisma-individual-muestra muestra-sin-comunicacion"), "Sin comunicación"]),
                html.Span([html.Span(className="prisma-individual-muestra muestra-mantencion"), "Mantenciones"]),
            ], className="prisma-individual-leyenda"),
            html.Div("100 % significa energía observada igual a la esperada. Pasa el cursor por las franjas sombreadas o las líneas azules punteadas para consultar episodios y mantenciones. El último día afectado no implica recuperación.", className="solar-nota-auxiliar"),
        ], className="prisma-individual-grafico prisma-individual-seccion"),
        html.Div([
            html.H5("Producción energética diaria", className="prisma-individual-grafico-titulo"),
            html.Div("¿Cuánta energía produjo la instalación y cuánta se esperaba? Cada punto representa la energía de un día, en kWh.", className="solar-nota-auxiliar"),
            html.Div([
                html.Span("Energía esperada en días comparables: "),
                html.Strong(fmt(expected if len(v) else None, 1, " kWh")),
            ], className="prisma-individual-descripcion"),
            _individual_figura(energy_fig(iid, start, end, data=m, perdida=perdida), altura=385),
            html.Div("Los días sin dato observado no se cuentan como producción cero. La banda es una tolerancia operativa, no un intervalo de confianza. Los puntos rojos indican días bajo el umbral, no necesariamente episodios confirmados.",
                     className="solar-nota-auxiliar"),
        ], className="prisma-individual-grafico prisma-individual-seccion"),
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
        Input("monitor-tabs", "active_tab"),
    )
    def filter_monitor(cid, start, end, tab):
        from services.gestion_recomendaciones import criterio_actual

        perdida, dias = criterio_actual()
        return monitor_content(cid, start, end, perdida, dias)
