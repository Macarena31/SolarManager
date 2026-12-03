"""Pantalla de decisión y exploración de umbrales."""

from dash import dcc, html
import dash_bootstrap_components as dbc
import plotly.express as px
import pandas as pd
from config import FIN
from database import read
from components.comunes import (
    title,
    panel,
    table,
    empty,
    link_cliente,
    link_direccion,
    opener,
    badge,
    options,
)
from components.graficos import stylefig
from services.perfiles import direccion
from services.formatos import fmt
from services.gestion_recomendaciones import casos, detectar


def page_recommendations():
    return [
        title(
            "Recomendaciones",
            "Revisa la evidencia, decide qué hacer y registra tu decisión. Aprobar no agenda una visita.",
        ),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                dbc.Label("Orden de atención"),
                                dcc.Dropdown(
                                    id="rec-order",
                                    options=[
                                        {
                                            "label": "Urgencia técnica",
                                            "value": "tecnico",
                                        },
                                        {
                                            "label": "Déficit energético registrado",
                                            "value": "energia",
                                        },
                                        {
                                            "label": "Vencimiento preventivo",
                                            "value": "preventivo",
                                        },
                                    ],
                                    value="tecnico",
                                    clearable=False,
                                ),
                            ],
                            md=6,
                        ),
                        dbc.Col(
                            [
                                dbc.Label("Estado de revisión"),
                                dcc.Dropdown(
                                    id="rec-status",
                                    options=[
                                        {
                                            "label": "Casos abiertos",
                                            "value": "abiertas",
                                        },
                                        {
                                            "label": "Todos los casos activos",
                                            "value": "todas",
                                        },
                                    ]
                                    + options(
                                        [
                                            "Pendiente",
                                            "En revisión",
                                            "Aprobada",
                                            "En seguimiento",
                                            "Descartada",
                                            "Atendida",
                                        ]
                                    ),
                                    value="abiertas",
                                    clearable=False,
                                ),
                            ],
                            md=6,
                        ),
                    ],
                    className="g-3 mb-3",
                ),
                html.Div(id="rec-content"),
            ]
        ),
    ]


def recommendations_content(criterion, status):
    a = casos(criterion, status)
    if a.empty:
        return empty("No hay casos para este filtro.")
    counts = a.groupby("tipo_alerta").size().reset_index(name="casos")
    fig = px.bar(
        counts,
        x="casos",
        y="tipo_alerta",
        orientation="h",
        labels={"casos": "Casos", "tipo_alerta": ""},
        color_discrete_sequence=["#16845b"],
    )
    fig.update_xaxes(dtick=1)
    return [
        html.P(
            f"{len(a)} casos · {a.id_instalacion.nunique()} instalaciones. Una instalación puede tener varios casos.",
            className="muted",
        ),
        dcc.Graph(figure=stylefig(fig, 230), config={"displayModeBar": False}),
        html.Small(
            "Déficit: suma de diferencias positivas observadas en los últimos 7 días registrados. No equivale a energía recuperable; sin datos no significa cero.",
            className="muted",
        ),
        table(
            [
                "Cliente / ubicación",
                "Evidencia",
                "Prioridad",
                "Déficit (7 días)",
                "Acción sugerida",
                "Decisión",
            ],
            [
                [
                    html.Div(
                        [
                            link_cliente(
                                r.id_cliente, r.nombre_completo, "rec-" + r.id_alerta
                            ),
                            html.Div(
                                link_direccion(
                                    r.id_instalacion,
                                    direccion(r.calle, r.numero_sintetico, r.comuna),
                                    "rec-" + r.id_alerta,
                                )
                            ),
                        ]
                    ),
                    html.Div(
                        [
                            html.Strong(r.tipo_alerta),
                            html.Div(r.descripcion, className="small"),
                            html.Small(f"Detectada: {r.fecha_deteccion}"),
                        ]
                    ),
                    badge(r.prioridad),
                    html.Div(
                        [
                            fmt(r.deficit_7d, 1, " kWh"),
                            html.Div(
                                f"{r.dias_validos}/7 días con datos",
                                className="small muted",
                            ),
                        ]
                    ),
                    r.recomendacion,
                    html.Div(
                        [
                            html.Div(r.gestion),
                            opener(
                                "alert", r.id_alerta, "Revisar / decidir", outline=True
                            ),
                        ]
                    ),
                ]
                for r in a.itertuples()
            ],
        ),
    ]


def exploration_panel():
    return panel(
        [
            html.H5("Explorar criterios de detección"),
            html.P(
                "Compara el detector original (15 %, 3 días) con otros criterios sobre el mismo historial. Esta exploración no modifica las alertas oficiales ni la agenda.",
                className="muted",
            ),
            dbc.Row(
                [
                    dbc.Col(
                        [
                            dbc.Label("Pérdida tolerada (%)"),
                            dcc.Slider(
                                id="expl-loss",
                                min=5,
                                max=40,
                                step=5,
                                value=15,
                                marks={5: "5%", 15: "15%", 25: "25%", 40: "40%"},
                            ),
                        ],
                        md=6,
                    ),
                    dbc.Col(
                        [
                            dbc.Label("Días consecutivos"),
                            dcc.RadioItems(
                                id="expl-days",
                                options=[
                                    {"label": str(i), "value": i} for i in [2, 3, 5, 7]
                                ],
                                value=3,
                                inline=True,
                                labelStyle={"marginRight": "16px"},
                            ),
                        ],
                        md=6,
                    ),
                ],
                className="g-3",
            ),
            html.Div(id="expl-content", className="mt-3"),
        ],
        "mt-3",
    )


def exploration_content(loss, days):
    m = read("monitoreo")
    base = detectar(m, 15, 3)
    alt = detectar(m, loss, days)
    rows = []
    for label, df in [("Referencia", base), ("Criterio elegido", alt)]:
        for tipo in [
            "Bajo rendimiento",
            "Interrupción de generación",
            "Sin comunicación",
        ]:
            subset = df[df.tipo_alerta.eq(tipo)]
            rows.append({"Criterio": label, "Tipo": tipo, "Episodios": len(subset)})
    fig = px.bar(
        pd.DataFrame(rows),
        x="Episodios",
        y="Tipo",
        color="Criterio",
        barmode="group",
        orientation="h",
        color_discrete_sequence=["#84958f", "#16845b"],
    )
    current = alt[alt.fin.eq(pd.Timestamp(FIN))].merge(
        read("clientes")[["id_instalacion", "id_cliente", "nombre_completo"]],
        on="id_instalacion",
        how="left",
    )
    return [
        dcc.Graph(figure=stylefig(fig, 260), config={"displayModeBar": False}),
        html.P(
            f"{len(current)} episodios llegan al cierre del historial con el criterio elegido; referencia: {int(base.fin.eq(pd.Timestamp(FIN)).sum())}. Cambiar el umbral no demuestra por sí solo mayor exactitud."
        ),
        table(
            ["Cliente", "Señal", "Inicio", "Detectada", "Días"],
            [
                [
                    link_cliente(r.id_cliente, r.nombre_completo, "expl-" + str(i)),
                    r.tipo_alerta,
                    str(r.inicio.date()),
                    str(r.deteccion.date()),
                    r.dias,
                ]
                for i, r in enumerate(current.itertuples())
            ],
        )
        if len(current)
        else empty("Sin episodios al cierre del historial."),
    ]
