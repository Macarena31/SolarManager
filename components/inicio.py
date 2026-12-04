"""Vista de inicio."""

from services.gestion_recomendaciones import casos
from database import connection
import dash_bootstrap_components as dbc
from components.comunes import empty
from components.comunes import home_link
from services.fechas import hoy
from dash import html
from components.comunes import link_cliente
from components.comunes import panel
import pandas as pd
from database import read
from components.comunes import table
from services.formatos import txt


# ---------- Vista y callbacks de página ----------

def confirmed_visits():
    from services.tiempo_agenda import estado_visita
    from services.capacidad_jornadas import etiqueta_visita
    ag = read("agenda")
    ag = ag[ag.estado.eq("Confirmada") & ag.fecha.astype(str).str[:10].ge(str(hoy()))].copy()
    with connection() as con:
        ag["estado_temporal"] = [estado_visita(con,r) for r in ag.to_dict('records')]
    ag = ag[ag.estado_temporal.ne('Pendiente de registrar resultado')].copy()
    ag['ventana_etiqueta']=[etiqueta_visita(r.id_visita,r.hora) for r in ag.itertuples()]
    return ag.sort_values(["fecha", "hora"]).merge(read("clientes")[["id_cliente", "nombre_completo"]],on="id_cliente",how="left")

def visit_table(visits, context):
    return (
        table(
            ["Fecha", "Ventana / hora anterior", "Cliente"],
            [
                [
                    pd.Timestamp(r.fecha).strftime("%d/%m/%Y"),
                    getattr(r,"ventana_etiqueta",r.hora),
                    link_cliente(
                        r.id_cliente, txt(r.nombre_completo), f"{context}-{r.id_visita}"
                    ),
                ]
                for r in visits.itertuples()
            ],
        )
        if not visits.empty
        else empty("Sin visitas confirmadas próximas.")
    )

def page_home():
    a = casos(gestion="abiertas")
    op = a[a.origen.eq("Monitoreo energético")]
    prev = a[a.origen.eq("Mantenimiento preventivo")]
    future = confirmed_visits()
    from services.prioridad_operativa import contexto_operativo
    visitas_abiertas, _, _ = contexto_operativo()
    por_registrar = int(visitas_abiertas.estado_temporal.eq("Pendiente de registrar resultado").sum())
    counts = [
        (
            "Problemas técnicos abiertos",
            len(op),
            f"{int(op.tipo_alerta.eq('Interrupción de generación').sum())} interrupciones · {int(op.tipo_alerta.eq('Sin comunicación').sum())} sin comunicación",
            "tecnico",
            "#b83d35",
        ),
        (
            "Mantenciones pendientes",
            len(prev),
            "Vencidas o próximas",
            "preventivo",
            "#a36c19",
        ),
        (
            "Visitas confirmadas",
            len(future),
            f"{por_registrar} pendientes de registrar resultado",
            "visitas",
            "#176c58",
        ),
    ]
    rows = []
    for tipo, label in [
        ("Interrupción de generación", "Revisión técnica"),
        ("Sin comunicación", "Verificar conectividad"),
        ("Bajo rendimiento", "Analizar evidencia"),
        ("Mantención vencida", "Coordinar mantención"),
        ("Mantención próxima", "Preparar mantención"),
    ]:
        n = int(a.tipo_alerta.eq(tipo).sum())
        rows.append([home_link(tipo, tipo), n, label])
    return [
        html.Div(
            [
                html.Div(
                    [
                        html.H3("Resumen operativo", className="mb-0"),
                        html.Small(
                            f"Cartera: {int(read('clientes').estado_cliente.ne('Inactivo').sum())} instalaciones activas",
                            className="muted",
                        ),
                    ],
                    className="home-heading",
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            panel(
                                [
                                    html.Div(label, className="muted small"),
                                    html.Div(
                                        str(n), className="kpi", style={"color": color}
                                    ),
                                    html.Div(sub, className="muted small"),
                                    home_link(
                                        key,
                                        "Ver agenda →"
                                        if key == "visitas"
                                        else "Revisar casos →",
                                    ),
                                ],
                                "home-kpi",
                            ),
                            xs=12,
                            md=4,
                        )
                        for label, n, sub, key, color in counts
                    ],
                    className="g-3 mb-3",
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            panel(
                                [
                                    html.H5("Situaciones que requieren atención"),
                                    html.Small(
                                        "Casos abiertos; una instalación puede tener más de un caso.",
                                        className="muted",
                                    ),
                                    table(
                                        ["Situación", "Casos", "Acción sugerida"], rows
                                    ),
                                ]
                            ),
                            lg=7,
                        ),
                        dbc.Col(
                            panel(
                                [
                                    html.H5("Próximas visitas"),
                                    visit_table(future.head(6), "home"),
                                    html.Small(
                                        f"Mostrando {min(6, len(future))} de {len(future)} visitas confirmadas",
                                        className="muted",
                                    ),
                                ]
                            ),
                            lg=5,
                        ),
                    ],
                    className="g-3",
                ),
            ],
            className="home-page",
        )
    ]
