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
    fig.update_yaxes(title="Energía (kWh)")
    fig.update_xaxes(title="Fecha")
    return stylefig(fig, 370)
