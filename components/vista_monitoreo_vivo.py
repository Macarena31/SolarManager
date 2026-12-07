"""Vista intradiaria: lectura de SQLite, sin producir datos en callbacks."""

from datetime import datetime, timezone
from dash import dcc, html, Input, Output, State
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
import pandas as pd
from components.comunes import panel, kpi, empty, opener
from components.graficos import stylefig
from database import get_client, connection
from services.monitoreo_vivo import serie, resumen
from services.generacion_energetica import reloj, ZONA, PASO
from services.gestion_recomendaciones import criterio_actual
from services.alertas import alert_view
from services.fechas import fecha_visible


def panel_vivo():
    return panel(
        [
            html.Div(
                [
                    html.Strong("Telemetría sintética · cada 15 segundos"),
                    html.Span(
                        "Recepción emulada; no corresponde a inversores conectados ni a meteorología real."
                    ),
                ],
                className="prisma-vivo-aviso",
            ),
            dcc.Interval(id="vivo-pulso", interval=PASO * 1000, n_intervals=0),
            html.Div(id="vivo-contenido"),
            html.Details(
                [
                    html.Summary("Metodología y condiciones de evaluación"),
                    html.P(
                        "Ventana móvil de 60 minutos · hasta 240 muestras emuladas. Referencia instantánea: irradiancia ≥100 W/m² y potencia esperada ≥0,1 kW (supuestos de visualización). El detector de recomendaciones utiliza exclusivamente días completos."
                    ),
                ],
                className="prisma-vivo-metodo",
            ),
        ],
        extra="prisma-vivo",
    )


def ventana_reciente(data, ahora):
    """Última hora de reloj, no las últimas 240 filas sin límite temporal."""
    fin = int(ahora.timestamp()) // PASO * PASO
    inicio = fin - 3600
    muestras = data.loc[data.instante_utc.gt(inicio) & data.instante_utc.le(fin)].copy()
    return muestras.sort_values("instante_utc"), inicio, fin


def contenido(cid):
    if not cid:
        return empty("Selecciona una instalación.")
    iid = get_client(cid)["id_instalacion"]
    data, last = serie(iid)
    if data.empty:
        return empty(
            "No hay telemetría para esta instalación. Comprueba que esté activa y tenga los parámetros técnicos completos."
        )
    r = data.iloc[-1]
    stamp = int(r.instante_utc)
    now = reloj()
    stale = now.timestamp() - stamp > 3 * PASO
    dt = lambda x: (
        fecha_visible(datetime.fromtimestamp(int(x), ZONA).date())
        + datetime.fromtimestamp(int(x), ZONA).strftime(" · %H:%M:%S")
    )
    decimal = lambda x: x.replace(".", ",")
    fmt = lambda x, u: "Sin dato" if pd.isna(x) else decimal(f"{x:.2f} {u}")
    online = r.estado_comunicacion == "En línea" and not stale
    status = "Emulador sin actualización reciente" if stale else r.estado_inversor
    total, conectadas, offline, ciclo = resumen()
    ratio = (
        r.potencia_observada_kw / r.potencia_esperada_kw * 100
        if online
        and r.potencia_esperada_kw >= 0.001
        and pd.notna(r.potencia_observada_kw)
        else None
    )
    perdida, _ = criterio_actual()
    umbral = 100 - perdida
    evaluable = (
        online
        and not stale
        and pd.notna(r.potencia_observada_kw)
        and r.irradiancia_w_m2 >= 100
        and r.potencia_esperada_kw >= 0.1
    )
    if stale:
        titulo, detalle, color = (
            "Telemetría no reciente",
            "No se puede evaluar el estado actual.",
            "secondary",
        )
    elif not online:
        titulo, detalle, color = (
            "Sin comunicación",
            "No hay potencia observada disponible. No equivale a producción cero.",
            "danger",
        )
    elif not evaluable:
        titulo, detalle, color = (
            "Generación no evaluable",
            "Irradiancia o potencia esperada insuficiente para interpretar el rendimiento.",
            "secondary",
        )
    elif r.potencia_observada_kw <= 0.001:
        titulo, detalle, color = (
            "Interrupción observada",
            "Potencia nula con irradiancia suficiente. Revisar persistencia y antecedentes.",
            "danger",
        )
    elif ratio < umbral:
        titulo, detalle, color = (
            "Bajo rendimiento observado",
            decimal(f"Potencia {100 - ratio:.1f}% inferior a la esperada.")
            + " Revisar antecedentes; una muestra no confirma una anomalía persistente.",
            "warning",
        )
    else:
        titulo, detalle, color = (
            "Rendimiento dentro de referencia",
            "La muestra no presenta una caída superior al umbral de referencia.",
            "success",
        )
    a = alert_view(cid)
    a = a[a.estado.eq("Activa") & ~a.gestion.isin(["Atendida", "Descartada"])]
    antecedentes = html.Div(
        [
            html.Strong("Antecedentes activos: "),
            ", ".join(a.tipo_alerta.unique())
            if not a.empty
            else "Sin recomendaciones abiertas.",
        ]
    )
    recientes_data, inicio_ventana, fin_ventana = ventana_reciente(data, now)
    rango = [datetime.fromtimestamp(t, ZONA) for t in (inicio_ventana, fin_ventana)]
    cobertura = f"{len(recientes_data)} de {3600 // PASO} instantes de recepción registrados en los últimos 60 minutos."
    if len(recientes_data) < 3600 // PASO:
        cobertura += " Los intervalos sin muestras no se reconstruyen; pueden corresponder a una pausa del emulador o a un alta reciente."
    times = pd.to_datetime(
        recientes_data.instante_utc, unit="s", utc=True
    ).dt.tz_convert(ZONA)
    # Separar huecos de recepción en lugar de conectar tramos discontinuos.
    plot = recientes_data.assign(hora=times).set_index("hora")
    gaps = plot.index.to_series().diff().gt(pd.Timedelta(seconds=PASO))
    if gaps.any():
        breaks = plot.index[gaps.to_numpy()] - pd.Timedelta(seconds=PASO)
        plot = plot.reindex(plot.index.union(breaks)).sort_index()
    fig = go.Figure()
    for col, label, trace_color, dash in [
        ("potencia_esperada_kw", "Esperada", "#8296A5", "dash"),
        ("potencia_observada_kw", "Observada", "#16845b", "solid"),
    ]:
        fig.add_scatter(
            x=plot.index,
            y=plot[col],
            name=label,
            mode="lines+markers",
            line=dict(color=trace_color, dash=dash, width=2),
            marker=dict(size=3),
            connectgaps=False,
        )
    fig.update_layout(
        yaxis_title="Potencia (kW)",
        xaxis_title="Hora de Chile",
        height=340,
        xaxis_range=rango,
    )
    from services.recuperacion_simulada import ultimos_efectos, evidencia_recuperacion

    with connection() as con:
        cambios = ultimos_efectos(iid, con)
        recientes = []
        vistos = set()
        for cambio in cambios:
            if cambio["tipo"] in vistos:
                continue
            vistos.add(cambio["tipo"])
            estado, dias = evidencia_recuperacion(
                con, iid, cambio["efecto_utc"], cambio["tipo"], momento=now
            )
            recientes.append((cambio, estado, dias))

    def marcar_cambios(figura):
        instantes = sorted(
            {
                x["efecto_utc"]
                for x in cambios
                if inicio_ventana <= x["efecto_utc"] <= fin_ventana
            }
        )
        for ts in instantes:
            figura.add_shape(
                type="line",
                x0=datetime.fromtimestamp(ts, ZONA),
                x1=datetime.fromtimestamp(ts, ZONA),
                y0=0,
                y1=1,
                yref="paper",
                line=dict(color="#426BBA", dash="dot", width=2),
            )

    marcar_cambios(fig)
    fig = stylefig(fig)
    observada = pd.to_numeric(plot.potencia_observada_kw, errors="coerce")

    esperada = pd.to_numeric(plot.potencia_esperada_kw, errors="coerce")

    irradiancia = pd.to_numeric(plot.irradiancia_w_m2, errors="coerce")

    rendimiento = (
        observada.div(esperada.where((esperada >= 0.1) & (irradiancia >= 100))) * 100
    )
    fig_r = go.Figure(
        go.Scatter(
            x=plot.index,
            y=rendimiento,
            mode="lines+markers",
            marker=dict(size=3),
            line=dict(color="#16845b", width=2),
            name="Rendimiento",
            connectgaps=False,
        )
    )
    fig_r.add_hline(
        y=umbral,
        line_dash="dash",
        line_color="#d99321",
        annotation_text=f"Referencia {umbral:g}%",
    )
    fig_r.update_layout(
        yaxis_title="Rendimiento (%)",
        xaxis_title="Hora de Chile",
        height=280,
        xaxis_range=rango,
    )
    if recientes_data.empty:
        for figura in (fig, fig_r):
            figura.add_annotation(
                text="Sin muestras en los últimos 60 minutos",
                x=0.5,
                y=0.5,
                xref="paper",
                yref="paper",
                showarrow=False,
            )
    marcar_cambios(fig_r)
    fig_r = stylefig(fig_r)
    # Presentación exclusiva del monitoreo en vivo: no altera las muestras.
    for figura in (fig, fig_r):
        figura.update_layout(
            height=300,
            margin=dict(l=54, r=18, t=20, b=70),
            separators=",.",
            legend=dict(orientation="h", y=-0.27, yanchor="top"),
            font=dict(size=14),
        )
        figura.update_xaxes(
            tickformat="%H:%M",
            hoverformat="%d/%m/%Y %H:%M:%S",
            nticks=5,
            title_text="Hora de Chile · "
            + (
                rango[0].strftime("%d/%m/%Y")
                if rango[0].date() == rango[1].date()
                else rango[0].strftime("%d/%m") + "–" + rango[1].strftime("%d/%m/%Y")
            ),
        )
        figura.update_yaxes(automargin=True)
        figura.update_traces(
            hovertemplate="%{x|%d/%m/%Y %H:%M:%S}<br>%{y:.2f}<extra>%{fullData.name}</extra>"
        )
    potencia = plot[["potencia_esperada_kw", "potencia_observada_kw"]].stack().dropna()
    if not potencia.empty and potencia.eq(0).all():
        fig.update_yaxes(range=[0, 1])
    if not recientes_data.empty and not rendimiento.notna().any():
        fig_r.update_yaxes(range=[0, max(100, umbral + 5)])
        fig_r.add_annotation(
            text="Sin muestras evaluables en esta ventana",
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            showarrow=False,
            font=dict(size=14),
        )

    def indicador(label, value, sub="", cl=""):
        return dbc.Col(
            html.Div(
                [
                    html.Div(label, className="prisma-vivo-kpi-label"),
                    html.Div(value, className="kpi " + cl),
                    html.Div(sub, className="prisma-vivo-secundario"),
                ],
                className="prisma-vivo-card prisma-vivo-kpi",
            ),
            xs=12,
            sm=6,
            lg=3,
        )

    def tarjeta(titulo, cuerpo):
        return html.Div(
            [
                html.H6(titulo, className="prisma-vivo-card-title"),
                html.Div(cuerpo, className="prisma-vivo-card-body"),
            ],
            className="prisma-vivo-card",
        )

    def dato(etiqueta, valor):
        return html.Div(
            [html.Span(etiqueta, className="prisma-vivo-secundario"), html.Span(valor)],
            className="prisma-vivo-dato",
        )

    ciclo_reciente = ciclo and now.timestamp() - ciclo <= 3 * PASO
    cartera = html.Div(
        [
            html.Span(f"Cartera emulada: {total} instalaciones"),
            html.Div(
                [
                    html.Span(f"{conectadas} en línea", className="prisma-vivo-ok"),
                    html.Span(
                        f"{offline} sin comunicación", className="prisma-vivo-remota"
                    ),
                ],
                className="prisma-vivo-cartera-estados",
            )
            if ciclo_reciente
            else html.Span("Sin ciclo reciente", className="prisma-vivo-secundario"),
        ],
        className="prisma-vivo-cartera",
    )
    tono_generacion = (
        "neutro"
        if stale or not online
        else {
            "secondary": "neutro",
            "danger": "error",
            "warning": "alerta",
            "success": "ok",
        }[color]
    )
    estado_generacion = (
        "Generación no evaluable" if not online and not stale else titulo
    )
    estado_comunicacion = (
        "Sin actualización reciente"
        if stale
        else ("En línea" if online else "Sin comunicación")
    )
    tono_comunicacion = "neutro" if stale else ("ok" if online else "remota")
    comunicacion = [
        html.Div(
            estado_comunicacion,
            className="prisma-vivo-estado prisma-vivo-" + tono_comunicacion,
        ),
        dato("Último ciclo del emulador", dt(stamp)),
        dato(
            "Última transmisión del inversor",
            dt(last) if last else "Sin recepción desde el inicio del emulador",
        ),
        dato(
            "Registros del emulador · 60 min", f"{len(recientes_data)}/{3600 // PASO}"
        ),
        html.Div(
            html.Div(
                style={
                    "width": f"{min(100, len(recientes_data) / (3600 // PASO) * 100):g}%"
                }
            ),
            className="prisma-vivo-recepcion",
        ),
        html.Div(
            "Los registros no equivalen necesariamente a transmisiones válidas del inversor.",
            className="prisma-vivo-secundario",
        ),
        html.Div(cobertura, className="prisma-vivo-secundario")
        if len(recientes_data) < 3600 // PASO
        else None,
    ]
    generacion = [
        html.Div(
            estado_generacion,
            className="prisma-vivo-estado prisma-vivo-" + tono_generacion,
        ),
        html.Div(detalle, className="prisma-vivo-secundario"),
        antecedentes,
        opener(
            "pauta-tecnica",
            f"{cid}|vivo|",
            "Ver pauta técnica",
            color="success",
            outline=True,
            className="prisma-vivo-pauta",
        ),
    ]

    def grafico(titulo, figura):
        return tarjeta(
            titulo,
            [
                dcc.Graph(
                    config={"displayModeBar": False, "responsive": True},
                    figure=figura,
                    className="prisma-vivo-plot",
                )
            ],
        )

    return [
        cartera,
        html.Div(
            [
                tarjeta("Estado de generación", generacion),
                tarjeta("Estado de comunicación", comunicacion),
            ],
            className="prisma-vivo-grid",
        ),
        dbc.Row(
            [
                indicador(
                    "Potencia observada",
                    fmt(r.potencia_observada_kw, "kW") if online else "Sin dato",
                    decimal(
                        f"{r.potencia_observada_kw - r.potencia_esperada_kw:+.2f} kW vs. esperada"
                    )
                    if evaluable
                    else "",
                ),
                indicador(
                    "Potencia esperada",
                    fmt(r.potencia_esperada_kw, "kW") if not stale else "Sin dato",
                    "Según condiciones simuladas",
                ),
                indicador(
                    "Rendimiento instantáneo",
                    fmt(ratio, "%") if evaluable else "No evaluable",
                    decimal(f"{ratio - umbral:+.1f} puntos vs. referencia {umbral:g}%")
                    if evaluable
                    else "Sin base suficiente",
                    "text-danger" if evaluable and ratio < umbral else "",
                ),
                indicador(
                    "Irradiancia simulada",
                    fmt(r.irradiancia_w_m2, "W/m²") if not stale else "Sin dato",
                    "Radiación solar disponible",
                ),
            ],
            className="g-2 prisma-vivo-kpis",
        ),
        html.Div(
            [
                grafico("Potencia observada y esperada", fig),
                grafico("Rendimiento relativo instantáneo", fig_r),
            ],
            className="prisma-vivo-grid prisma-vivo-graficos",
        ),
        dbc.Alert(
            [
                html.Strong("Seguimiento de intervenciones emuladas"),
                html.Ul(
                    [
                        html.Li(
                            [
                                html.Strong(c["tipo"] + ": "),
                                estado,
                                html.Small(
                                    f" · {c['mid']} · {dt(c['efecto_utc'])} · {dias} días completos consecutivos",
                                    className="d-block muted",
                                ),
                            ]
                        )
                        for c, estado, dias in recientes
                    ]
                ),
                html.Small(
                    "Línea azul punteada: instante del cambio sintético, si está dentro del gráfico. Se requieren cinco minutos de muestras válidas para mejora reciente y tres días completos para seguimiento diario. No certifica una reparación real."
                ),
            ],
            color="info",
            className="prisma-vivo-seguimiento",
        )
        if recientes
        else None,
    ]


def registrar_callbacks(app):
    @app.callback(
        Output("vivo-contenido", "children"),
        Input("monitor-client", "value"),
        Input("vivo-pulso", "n_intervals"),
    )
    def actualizar_vista(cid, n):
        return contenido(cid)
