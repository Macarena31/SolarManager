"""Vista de inicio."""

from services.gestion_recomendaciones import casos
from database import connection
import dash_bootstrap_components as dbc
from components.comunes import empty
from components.comunes import home_link
from services.fechas import hoy, fecha_visible
from dash import html
from components.comunes import link_cliente, link_direccion
from services.perfiles import direccion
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
    ag = ag[
        ag.estado.eq("Confirmada") & ag.fecha.astype(str).str[:10].ge(str(hoy()))
    ].copy()
    with connection() as con:
        ag["estado_temporal"] = [estado_visita(con, r) for r in ag.to_dict("records")]
        ag = ag[ag.estado_temporal.ne("Pendiente de registrar resultado")].copy()
        ag["ventana_etiqueta"] = [
            etiqueta_visita(r.id_visita, r.hora, r.fecha, con=con) for r in ag.itertuples()
        ]
    return ag.sort_values(["fecha", "hora"]).merge(
        read("clientes")[["id_cliente", "nombre_completo", "calle", "numero_sintetico", "comuna"]], on="id_cliente", how="left"
    )


def visit_table(visits, context):
    """Agenda compacta: mantiene los enlaces de ficha y la ventana original."""
    if visits.empty:
        return empty("Sin visitas confirmadas próximas.")
    items = []
    meses = ("ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC")
    dias = ("Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom")
    for r in visits.itertuples():
        fecha = pd.Timestamp(r.fecha)
        ventana = str(getattr(r, "ventana_etiqueta", r.hora))
        comuna = txt(r.comuna, "Comuna sin registro")
        domicilio = direccion(r.calle, r.numero_sintetico, comuna)
        calle = domicilio.removesuffix(", " + comuna).removesuffix(" · " + comuna)
        ubicacion = link_direccion(r.id_instalacion, domicilio, f"{context}-{r.id_visita}")
        ubicacion.children = [html.Strong([html.Span("⌖ ", **{"aria-hidden": "true"}), comuna], className="home-visit-town"), html.Span(calle, className="home-visit-street")]
        ubicacion.className += " home-visit-address"
        items.append(html.Li([
            html.Button([
                html.Span(dias[fecha.weekday()] + " · " + meses[fecha.month - 1], className="home-visit-day"),
                html.Strong(fecha.strftime("%d"), className="home-visit-number"),
                html.Span(str(fecha.year), className="home-visit-year"),
            ], id={"type": "home-nav", "key": f"agenda-dia|{fecha.date()}|{r.id_visita}"}, n_clicks=0, type="button", className="home-visit-date", title="Abrir Agenda: " + fecha_visible(fecha), **{"aria-label": "Abrir Agenda: " + fecha_visible(fecha)}),
            html.Div([
                link_cliente(r.id_cliente, txt(r.nombre_completo), f"{context}-{r.id_visita}"),
                html.Div(ventana, className="home-visit-window"),
            ], className="home-visit-details"),
            ubicacion,
        ], className="home-visit-row"))
    return html.Ul(items, className="home-visits-list", **{"aria-label": "Próximas visitas confirmadas"})


def page_home():
    a = casos(gestion="abiertas")
    op = a[a.origen.eq("Monitoreo energético")]
    prev = a[a.origen.eq("Mantenimiento preventivo")]
    future = confirmed_visits()
    from services.prioridad_operativa import contexto_operativo

    visitas_abiertas = contexto_operativo()[0]
    por_registrar = int(
        visitas_abiertas.estado_temporal.eq("Pendiente de registrar resultado").sum()
    )
    interrupciones = int(op.tipo_alerta.eq("Interrupción de generación").sum())
    counts = [
        (
            "Problemas técnicos abiertos",
            len(op),
            f"{interrupciones} {'interrupción' if interrupciones == 1 else 'interrupciones'} · {int(op.tipo_alerta.eq('Sin comunicación').sum())} sin comunicación",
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
        nivel = "danger" if tipo == "Interrupción de generación" else "technical" if tipo in ("Sin comunicación", "Bajo rendimiento") else "warning"
        rows.append([home_link(tipo, tipo), html.Span(str(n), className="home-case-count " + ("home-case-zero" if n == 0 else "home-case-" + nivel)), label])
    return [
        html.Div(
            [
                html.Div(html.H3("Resumen operativo", className="mb-0"), className="home-heading"),
                dbc.Row(
                    [
                        dbc.Col(
                            panel(
                                [
                                    html.Div(label, className="home-kpi-label"),
                                    html.Div(
                                        str(n), className="kpi", style={"color": color}
                                    ),
                                    html.Div(sub, className="muted small home-kpi-description"),
                                    home_link(
                                        key,
                                        "Ver agenda →"
                                        if key == "visitas"
                                        else "Revisar casos →",
                                    ),
                                ],
                                "home-kpi orbita-kpi-" + key,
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
                                    html.H5("Situaciones que requieren atención", className="home-section-title"),
                                    html.Small(
                                        "Casos abiertos; una instalación puede tener más de un caso.",
                                        className="muted home-section-description",
                                    ),
                                    table(
                                        ["Situación", "Casos", "Acción sugerida"], rows
                                    ),
                                ], "home-operational-panel home-cases-panel"
                            ),
                            lg=7,
                        ),
                        dbc.Col(
                            panel(
                                [
                                    html.H5("Próximas visitas", className="home-section-title"),
                                    visit_table(future.head(6), "home"),
                                    html.Small(
                                        f"Mostrando {min(6, len(future))} de {len(future)} visitas confirmadas",
                                        className="muted home-visit-footer",
                                    ),
                                ], "home-operational-panel home-visits-panel"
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
