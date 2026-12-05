"""Solar Manager: components/graficos.py (refactorizacion sin cambios de reglas)."""

import pandas as pd
import plotly.graph_objects as go
from config import GREEN
from database import read_filtered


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


def rendimiento_fig(iid, m, perdida, dias):
    from services.gestion_recomendaciones import detectar

    m = m.copy().sort_values("fecha")
    if m.empty:
        return stylefig(
            go.Figure().add_annotation(text="Sin monitoreo", showarrow=False)
        )
    m["fecha"] = pd.to_datetime(m.fecha)
    e = m.energia_esperada_kwh
    o = m.energia_observada_kwh
    r = 100 * o / e.where(e.ge(1))
    fig = go.Figure(
        go.Scatter(
            x=m.fecha,
            y=r,
            name="Rendimiento diario",
            line=dict(color=GREEN),
            connectgaps=False,
        )
    )
    fig.add_hline(
        y=100 - perdida,
        line_dash="dot",
        line_color="#b56538",
        annotation_text=f"Umbral {100 - perdida:g}%",
    )
    hist = read_filtered("monitoreo", installation=iid)
    for ep in detectar(hist, perdida, dias).itertuples():
        if ep.fin < m.fecha.min() or ep.inicio > m.fecha.max():
            continue
        fig.add_vrect(
            x0=max(ep.inicio, m.fecha.min()),
            x1=min(ep.fin + pd.Timedelta(days=1), m.fecha.max() + pd.Timedelta(days=1)),
            fillcolor="#87948e" if ep.tipo_alerta == "Sin comunicación" else "#c43c3c",
            opacity=0.13,
            line_width=0,
        )
    for x in read_filtered("mantenimientos", installation=iid).itertuples():
        d = pd.Timestamp(x.fecha)
        if m.fecha.min() <= d <= m.fecha.max():
            fig.add_shape(
                type="line",
                x0=d,
                x1=d,
                y0=0,
                y1=1,
                yref="paper",
                line=dict(color="#337fba", dash="dash"),
            )
    fig.update_yaxes(title="Rendimiento (%)", rangemode="tozero")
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
