"""Solar Manager: components/graficos.py (refactorizacion sin cambios de reglas)."""

import pandas as pd
import plotly.graph_objects as go
from config import GREEN
from database import read_filtered, connection
from html import escape
from services.fechas import fecha_visible


def stylefig(fig, height=340):
    return fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=20, r=20, t=25, b=95),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", y=-0.28, yanchor="top"),
    )


def energy_fig(iid=None, start=None, end=None, *, data=None, perdida=None):
    from services.gestion_recomendaciones import criterio_actual

    perdida = criterio_actual()[0] if perdida is None else float(perdida)
    limite = 1 - perdida / 100
    m = read_filtered("monitoreo", installation=iid) if data is None else data.copy()
    m["fecha"] = pd.to_datetime(m["fecha"])
    if start:
        m = m[m["fecha"] >= pd.Timestamp(start)]
    if end:
        m = m[m["fecha"] <= pd.Timestamp(end)]
    if m.empty:
        return stylefig(
            go.Figure().add_annotation(
                text="Sin monitoreo para esta instalación", showarrow=False
            )
        )
    m = m.sort_values("fecha")
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=m["fecha"],
            y=m["energia_esperada_kwh"],
            name="Esperada",
            line=dict(color="#d69b2e", width=1.6),
        )
    )
    # El umbral operativo no es un intervalo de confianza.
    eligible = m["energia_esperada_kwh"].ge(1)
    fig.add_trace(
        go.Scatter(
            x=m["fecha"],
            y=(limite * m["energia_esperada_kwh"]).where(eligible),
            name=f"Umbral operativo ({100 - perdida:g} %)",
            fill="tonexty",
            fillcolor="rgba(22,132,91,0.10)",
            line=dict(color="#b56538", dash="dot"),
            connectgaps=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=m["fecha"],
            y=m["energia_observada_kwh"],
            name="Observada",
            line=dict(color=GREEN, width=1.8),
            connectgaps=False,
        )
    )
    low = (
        eligible
        & m["energia_observada_kwh"].notna()
        & m["energia_observada_kwh"].lt(limite * m["energia_esperada_kwh"])
    )
    fig.add_trace(
        go.Scatter(
            x=m.loc[low, "fecha"],
            y=m.loc[low, "energia_observada_kwh"],
            mode="markers",
            name="Día bajo el umbral",
            marker=dict(color="#c43c3c", size=6),
        )
    )
    missing = m["energia_observada_kwh"].isna()
    fig.add_trace(
        go.Scatter(
            x=m.loc[missing, "fecha"],
            y=m.loc[missing, "energia_esperada_kwh"],
            mode="markers",
            name="Sin dato observado (marca en esperada)",
            marker=dict(symbol="x", color="#7a8b85", size=9),
        )
    )
    fig.update_yaxes(title="Energía (kWh)")
    fig.update_xaxes(title="Fecha")
    return stylefig(fig, 370)


def rendimiento_fig(iid, m, perdida, dias, *, episodios=None):
    from services.gestion_recomendaciones import detectar

    m = m.copy().sort_values("fecha")
    if m.empty:
        return stylefig(
            go.Figure().add_annotation(text="Sin monitoreo", showarrow=False)
        )
    m["fecha"] = pd.to_datetime(m.fecha)
    e = pd.to_numeric(m.energia_esperada_kwh, errors="coerce")
    o = pd.to_numeric(m.energia_observada_kwh, errors="coerce")
    r = 100 * o / e.where(e.ge(1))
    fig = go.Figure(
        go.Scatter(
            x=m.fecha,
            y=r,
            name="Rendimiento diario",
            line=dict(color=GREEN),
            connectgaps=False,
            hovertemplate="%{x|%d/%m/%Y}<br>Rendimiento: %{y:.2f} %<extra></extra>",
        )
    )
    fig.add_hline(
        y=100 - perdida,
        line_dash="dot",
        line_color="#b56538",
        annotation_text=f"Umbral {100 - perdida:g}%",
    )
    # El eje auxiliar representa la altura del gráfico, no valores de energía.
    # Las superficies de consulta no intervienen en la escala del rendimiento.
    fig.update_layout(yaxis2=dict(overlaying="y", anchor="x", range=[0, 1],
                                  visible=False, fixedrange=True, showgrid=False))
    if episodios is None:
        hist = read_filtered("monitoreo", installation=iid)
        for columna in ("energia_esperada_kwh", "energia_observada_kwh"):
            hist[columna] = pd.to_numeric(hist[columna], errors="coerce")
        episodios = detectar(hist, perdida, dias)
    for ep in episodios.itertuples():
        if ep.fin < m.fecha.min() or ep.inicio > m.fecha.max():
            continue
        x0 = max(ep.inicio, m.fecha.min())
        x1 = min(ep.fin + pd.Timedelta(days=1), m.fecha.max() + pd.Timedelta(days=1))
        color = "#87948e" if ep.tipo_alerta == "Sin comunicación" else "#c43c3c"
        texto = (f"<b>{escape(ep.tipo_alerta)}</b><br>Inicio: {fecha_visible(ep.inicio)}"
                 f"<br>Detección: {fecha_visible(ep.deteccion)}"
                 f"<br>Último día afectado: {fecha_visible(ep.fin)}"
                 f"<br>Duración registrada: {ep.dias} días")
        fig.add_vrect(x0=x0, x1=x1, fillcolor=color, opacity=0.13, line_width=0,
                      layer="below")
        # La franja visible es la forma; una superficie transparente permite
        # consultar todo su interior, sin añadir símbolos visibles.
        fig.add_scatter(x=[x0, x1, x1, x0, x0], y=[0, 0, 1, 1, 0], yaxis="y2",
                        mode="lines", line=dict(width=0, color=color), fill="toself",
                        fillcolor="rgba(0,0,0,0)", hoveron="fills", text=texto,
                        hoverinfo="text", name=ep.tipo_alerta, showlegend=False,
                        hoverlabel=dict(bgcolor=color, bordercolor=color,
                                        font=dict(color="white")))
    mantenciones = read_filtered("mantenimientos", installation=iid)
    resultados = {}
    if not mantenciones.empty:
        # Los registros anteriores al formulario de intervención no siempre
        # cuentan con un resultado detallado. No se crea ni migra ninguna tabla.
        with connection() as con:
            if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='detalle_intervenciones'").fetchone():
                resultados = dict(con.execute("SELECT d.mid, d.resultado FROM detalle_intervenciones d JOIN mantenimientos m ON m.id_mantenimiento=d.mid WHERE m.id_instalacion=?", (iid,)))
    def dato(valor, defecto="Sin registro"):
        return escape(str(valor)) if pd.notna(valor) and str(valor).strip() else defecto

    mantenciones = mantenciones.assign(fecha=pd.to_datetime(mantenciones.fecha, errors="coerce").dt.normalize())
    for d, grupo in mantenciones.groupby("fecha"):
        if not m.fecha.min() <= d <= m.fecha.max():
            continue
        partes = [f"<b>Mantención · {fecha_visible(d)}</b>"]
        for x in grupo.itertuples():
            resultado = resultados.get(x.id_mantenimiento)
            partes.append(f"{dato(x.tipo_mantenimiento)} · {dato(x.id_mantenimiento)}")
            if resultado:
                partes.append(f"Resultado: {dato(resultado)}")
            else:
                partes.append(f"Estado registrado: {dato(x.estado)}")
        texto = "<br>".join(partes)
        fig.add_shape(type="line", x0=d, x1=d, y0=0, y1=1, yref="paper",
                      line=dict(color="#337fba", dash="dash"))
        # Superficie de consulta sobre toda la línea: todos los puntos
        # son invisibles y comparten una única etiqueta azul.
        niveles = [i / 200 for i in range(201)]
        fig.add_scatter(x=[d]*len(niveles), y=niveles, yaxis="y2", mode="markers",
                        marker=dict(size=8, color="rgba(51,127,186,0)", symbol="circle"),
                        text=[texto]*len(niveles), hovertemplate="%{text}<extra></extra>",
                        name="Mantenciones", showlegend=False,
                        hoverlabel=dict(bgcolor="#337fba", bordercolor="#337fba",
                                        font=dict(color="white")))
    # Especificar el eje primario evita modificar la escala auxiliar.
    fig.update_layout(yaxis=dict(title="Rendimiento (%)", rangemode="tozero"), hovermode="closest", showlegend=False)
    fig.update_xaxes(title="Fecha")
    return stylefig(fig, 300)


def evidencia_energia_fig(iid, start=None):
    """Misma evidencia energética, con presentación compacta para el modal."""
    fig = energy_fig(iid, start=start)
    orden = {"Esperada": 1, "Observada": 0,
             "Día bajo el umbral": 3, "Sin dato observado (marca en esperada)": 4}
    for trace in fig.data:
        trace.legendrank = orden.get(trace.name, 2)
    fig.update_layout(height=None, autosize=True,
                      font=dict(family="Segoe UI, Arial, sans-serif", color="#536663", size=12),
                      margin=dict(l=48, r=18, t=12, b=72),
                      legend=dict(orientation="h", y=-0.20, yanchor="top", x=0, traceorder="normal"))
    fig.update_xaxes(tickformat="%d/%m", title=None, automargin=True)
    fig.update_yaxes(automargin=True)
    return fig


def disponibilidad_evidencia_fig(iid, start=None, *, data=None):
    """Muestra presencia de medición diaria, no magnitudes de generación.

    Las fechas sin fila no se convierten en mediciones ni en días de alerta.
    Se conserva la ventana del gráfico de evidencia original.
    """
    m = read_filtered("monitoreo", installation=iid) if data is None else data.copy()
    m["fecha"] = pd.to_datetime(m["fecha"])
    if start:
        m = m[m["fecha"] >= pd.Timestamp(start)]
    m = m.sort_values("fecha")
    fig = go.Figure()
    if m.empty:
        fig.add_annotation(text="Sin registros de monitoreo en el período", showarrow=False,
                           x=0.5, y=0.5, xref="paper", yref="paper")
    else:
        missing = m["energia_observada_kwh"].isna()
        for mask, name, color, symbol in (
            (missing, "Sin medición observada", "#7a8b85", "x"),
            (~missing, "Con medición observada", "#287475", "circle"),
        ):
            dates = m.loc[mask, "fecha"]
            if not dates.empty:
                fig.add_trace(go.Scatter(x=dates, y=[0]*len(dates), mode="markers",
                    name=name, marker=dict(symbol=symbol, color=color, size=12),
                    hovertemplate="%{x|%d/%m/%Y}<br>" + name + "<extra></extra>"))
        fig.update_xaxes(range=[m.fecha.min()-pd.Timedelta(hours=12),
                                m.fecha.max()+pd.Timedelta(hours=12)])
    fig.update_layout(template="plotly_white", height=155,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Segoe UI, Arial, sans-serif", color="#536663", size=12),
        margin=dict(l=12, r=12, t=8, b=52),
        legend=dict(orientation="h", x=0, y=-0.35, yanchor="top"))
    fig.update_yaxes(visible=False, range=[-1,1], fixedrange=True)
    fig.update_xaxes(type="date", tickformat="%d/%m", showgrid=True, automargin=True)
    return fig
