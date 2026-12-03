"""Solar Manager: components/graficos.py (refactorizacion sin cambios de reglas)."""

import pandas as pd
import plotly.graph_objects as go
from config import GREEN
from database import read_filtered


def stylefig(fig, height=340):
    return fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=20, r=20, t=25, b=25),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", y=-0.15),
    )


def energy_fig(iid=None, start=None, end=None, *, data=None):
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
    fig.add_trace(
        go.Scatter(
            x=m["fecha"],
            y=m["energia_observada_kwh"],
            name="Observada",
            line=dict(color=GREEN, width=1.8),
            connectgaps=False,
        )
    )
    # El umbral operativo no es un intervalo de confianza.
    eligible = m["energia_esperada_kwh"].ge(1)
    fig.add_trace(
        go.Scatter(
            x=m["fecha"],
            y=(0.85 * m["energia_esperada_kwh"]).where(eligible),
            name="Umbral operativo (85 %)",
            line=dict(color="#b56538", dash="dot"),
            connectgaps=False,
        )
    )
    low = (
        eligible
        & m["energia_observada_kwh"].notna()
        & m["energia_observada_kwh"].lt(0.85 * m["energia_esperada_kwh"])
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
