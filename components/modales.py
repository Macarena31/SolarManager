"""Solar Manager: components/modales.py (refactorizacion sin cambios de reglas)."""

from datetime import timedelta
from dash import dcc, html
import dash_bootstrap_components as dbc
from config import HORARIOS
from database import read, read_filtered, get_client, connection
from services.alertas import alert_view
from services.gestion_recomendaciones import recomendacion, GESTIONES
from services.clientes import cartera
from services.agenda import day_agenda, minutes
from services.fechas import hoy, to_date
from services.formatos import fmt, txt
from components.comunes import (
    action,
    badge,
    client_options,
    empty,
    field,
    opener,
    options,
    panel,
    table,
)
from components.comunes import link_cliente, link_direccion
from components.mapas import mapa_individual
from components.graficos import energy_fig
from components.calendario import day_rows
from services.perfiles import ETIQUETAS, EDITABLES, OPCIONES, direccion


def perfil_fields(c=None):
    c = c or {}
    return dbc.Row(
        [
            dbc.Col(
                field(
                    "perfil-" + k,
                    ETIQUETAS[k],
                    c.get(k),
                    options=options(OPCIONES[k]) if k in OPCIONES else None,
                    **({"searchable": False} if k in OPCIONES else {}),
                ),
                md=6,
            )
            for k in EDITABLES
        ],
        className="g-2",
    )


def nav_back(cid):
    return opener(
        "client", f"{cid}|back-modal", "← Volver a la ficha", "secondary", outline=True
    )


def client_modal(cid):
    c = cartera(cid, include_loss=False)
    if c.empty:
        raise ValueError("Cliente no encontrado.")
    r = c.iloc[0]
    actions = html.Div(
        [
            opener("edit", cid, "Editar ficha", outline=True),
            opener("note", cid, "＋ Agregar nota", "success"),
            opener("maintenance", cid, "Registrar mantención", "success", outline=True),
            opener(
                "schedule",
                f"{cid}|{hoy()}|09:00|90|ficha",
                "Agendar visita",
                outline=True,
            ),
            opener(
                "contact", f"{cid}|WhatsApp||ficha", "WhatsApp", "success", outline=True
            ),
            opener("contact", f"{cid}|Correo||ficha", "Correo", outline=True),
        ],
        className="d-flex flex-wrap gap-2 mb-3",
    )
    with connection() as con:
        n_bit = con.execute(
            "SELECT count(*) FROM bitacora WHERE id_cliente=?", (cid,)
        ).fetchone()[0]
    tabs = dbc.Tabs(
        [
            dbc.Tab(label=label, tab_id=key)
            for key, label in [
                ("propiedad", "Cliente y propiedad"),
                ("tecnica", "Ficha técnica"),
                ("monitoreo", "Monitoreo"),
                ("mantenciones", "Mantenciones"),
                ("contactos", "Contactos"),
                ("bitacora", f"Bitácora ({n_bit})"),
                ("alertas", f"Alertas ({r['n_alertas']})"),
                ("visitas", "Visitas"),
            ]
        ],
        id={"type": "client-tabs", "cid": cid},
        active_tab="propiedad",
    )
    return [
        html.Div(
            [
                html.Span(f"{cid} · {txt(r.get('comuna'))}", className="muted"),
                badge(r["nivel"]),
            ],
            className="d-flex justify-content-between mb-3",
        ),
        actions,
        tabs,
        dcc.Loading(
            html.Div(
                client_tab(cid, "propiedad", r=r),
                id={"type": "client-tab-content", "cid": cid},
            )
        ),
    ]


def client_tab(cid, tab, r=None):
    if tab in ("propiedad", "tecnica"):
        if r is None:
            c = cartera(cid, include_loss=False)
            if c.empty:
                raise ValueError("Cliente no encontrado.")
            r = c.iloc[0]
        iid = r["id_instalacion"]

        def info(label, value):
            return dbc.Col(
                html.Div(
                    [html.Small(label, className="muted d-block"), html.Strong(value)]
                ),
                xs=6,
                md=4,
                className="mb-3",
            )

        if tab == "propiedad":
            perfil = [
                (ETIQUETAS[k], txt(r.get(k)))
                for k in ETIQUETAS
                if k not in ("calle", "numero_sintetico")
            ]
            return [
                html.H5(
                    link_direccion(
                        iid,
                        direccion(
                            r.get("calle"), r.get("numero_sintetico"), r.get("comuna")
                        ),
                        "ficha",
                    ),
                    className="mt-3",
                ),
                html.Small(
                    "Dirección referencial · fuente calle: "
                    + txt(r.get("fuente_calle"))
                    + " · perfil: "
                    + txt(r.get("perfil_origen")),
                    className="muted",
                ),
                dbc.Row([info(k, v) for k, v in perfil], className="mt-3"),
                html.Small(
                    "Duración orientativa; equipamiento sujeto a evaluación de seguridad.",
                    className="muted",
                ),
            ]
        attrs = [
            ("Cliente", cid),
            ("Instalación", iid),
            ("Comuna", txt(r.get("comuna"))),
            ("Paneles", txt(r.get("cantidad_paneles"))),
            ("Modelo de panel", txt(r.get("modelo_panel"))),
            ("Inversor", txt(r.get("modelo_inversor"))),
            ("Potencia DC", fmt(r.get("potencia_dc_kwp"), 2, " kWp")),
            ("Potencia AC", fmt(r.get("potencia_ac_kw"), 2, " kW")),
            ("Potencia instalada", fmt(r.get("potencia_instalacion_kw"), 2, " kW")),
            ("Orientación", txt(r.get("orientacion"))),
            ("Inclinación", fmt(r.get("inclinacion_grados"), 0, "°")),
            ("Antigüedad", fmt(r.get("antiguedad_meses"), 1, " meses")),
            ("Fecha instalación", txt(r.get("fecha_instalacion"))),
            ("Última mantención", txt(r.get("ultima_mantencion"))),
            ("Próxima preventiva", txt(r.get("proxima_preventiva"))),
            ("Estado preventivo", txt(r.get("estado_preventivo"))),
            ("Correo", txt(r.get("correo"))),
            ("Teléfono", txt(r.get("telefono"))),
        ]
        return [
            dbc.Row([info(k, v) for k, v in attrs], className="mt-3"),
            html.Small(
                "Datos de demostración. No identifican a los habitantes reales.",
                className="muted",
            ),
        ]
    if tab == "monitoreo":
        return [
            dcc.Graph(config={"displayModeBar": False}, figure=energy_fig(get_client(cid)["id_instalacion"])),
            html.Small(
                "Producción observada sintética; una interrupción de la línea indica datos faltantes.",
                className="muted",
            ),
        ]
    if tab == "mantenciones":
        m = read_filtered("mantenimientos", client=cid).sort_values(
            "fecha", ascending=False
        )
        from services.registro_intervenciones import migrar_registro
        with connection() as con:
            migrar_registro(con)
            detallados={r[0] for r in con.execute("SELECT mid FROM detalle_intervenciones WHERE cid=?",(cid,))}
        return (
            table(
                ["Fecha", "Tipo", "Diagnóstico", "Trabajos", "Detalle"],
                [
                    [
                        x.fecha,
                        x.tipo_mantenimiento,
                        txt(x.diagnostico),
                        txt(x.trabajos_realizados),
                        opener("detalle-intervencion",x.id_mantenimiento,"Ver registro",outline=True) if x.id_mantenimiento in detallados else "—",
                    ]
                    for x in m.itertuples()
                ],
            )
            if len(m)
            else empty()
        )
    if tab == "contactos":
        co = read_filtered("contactos", client=cid).sort_values(
            "fecha", ascending=False
        )
        return (
            table(
                ["Fecha", "Canal", "Motivo", "Respuesta"],
                [
                    [x.fecha, x.canal, txt(x.motivo), txt(x.respuesta)]
                    for x in co.itertuples()
                ],
            )
            if len(co)
            else empty()
        )
    if tab == "bitacora":
        b = read_filtered("bitacora", client=cid).sort_values(
            ["fecha", "id_evento"], ascending=False
        )
        history = (
            html.Div(
                [
                    html.Div(
                        [
                            html.Small(
                                f"{txt(x.fecha)} · {x.categoria}", className="muted"
                            ),
                            html.H6(x.titulo, className="mt-1 mb-1"),
                            html.P(txt(x.detalle, ""), className="mb-1"),
                            html.Small(txt(x.id_origen, ""), className="muted"),
                        ],
                        className="timeline-event",
                    )
                    for x in b.itertuples()
                ],
                className="timeline",
            )
            if len(b)
            else empty()
        )
        return history
    if tab == "visitas":
        ag = read_filtered("agenda", client=cid).sort_values(
            ["fecha", "hora"], ascending=False
        )
        visits = (
            table(
                ["Fecha", "Ventana / hora anterior", "Estado", "Motivo"],
                [[x.fecha, etiqueta_visita(x.id_visita, x.hora), x.estado, x.motivo] for x in ag.itertuples()],
            )
            if len(ag)
            else empty()
        )
        return visits
    if tab == "alertas":
        a = alert_view(cid)
        a = a[a.estado.eq("Activa")]
        alerts = (
            table(
                ["Tipo", "Prioridad", "Gestión"],
                [
                    [
                        x.tipo_alerta,
                        badge(x.prioridad),
                        opener(
                            "alert", f"{x.id_alerta}|ficha", x.gestion, outline=True
                        ),
                    ]
                    for x in a.itertuples()
                ],
            )
            if len(a)
            else empty("Sin alertas activas.")
        )
        return alerts
    return empty()


from components.agenda_jornadas import modal_jornada
from services.capacidad_jornadas import etiqueta_visita

from dash import ALL
from dash import Input
from dash import MATCH
from dash import Output
from dash import State
from components.agenda_jornadas import accion_jornada
from services.perfiles import actualizar
from services.clientes import add_client
from services.agenda import book
from dash import ctx
from database import event
from services.gestion_recomendaciones import guardar_decision
from dash import no_update
from services.gestion_comunicaciones import register_contact
import sqlite3
from services.agenda import visit_change

def render_modal_content(context):
    if context and context.get('kind') == 'caso-integrado':
        from components.recomendaciones import vista_caso_integrado
        return vista_caso_integrado(context['key'])
    if context and context.get('kind') == 'pauta-tecnica':
        from components.vista_pauta_tecnica import vista_pauta
        return vista_pauta(context['key'])
    if context:
        resultado = modal_jornada(context)
        if resultado is not None:
            return resultado
    if not context:
        return "", []
    kind = context["kind"]
    key = context["key"]
    parts = key.split("|")
    first = parts[0]
    if kind == "map-location":
        return "Ubicación de la instalación", mapa_individual(first)
    if kind == "client":
        return get_client(first)["nombre_completo"], client_modal(first)
    if kind == "add":
        return "Gestión de clientes · Nueva instalación", [
            html.P(
                "Registra una instalación adicional. No se inventarán mediciones históricas para un nuevo cliente.",
                className="muted",
            ),
            dbc.Row(
                [
                    dbc.Col(field("name", "Nombre completo"), md=6),
                    dbc.Col(field("comuna", "Comuna"), md=6),
                    dbc.Col(field("email", "Correo"), md=6),
                    dbc.Col(field("phone", "Teléfono"), md=6),
                    dbc.Col(
                        field(
                            "panels", "Cantidad de paneles", 12, "number", min=1, step=1
                        ),
                        md=4,
                    ),
                    dbc.Col(
                        field(
                            "power",
                            "Potencia instalada (kW)",
                            5,
                            "number",
                            min=0.1,
                            step=0.1,
                        ),
                        md=4,
                    ),
                    dbc.Col(
                        field(
                            "install-date", "Fecha de instalación", str(hoy()), "date"
                        ),
                        md=4,
                    ),
                    dbc.Col(
                        field("lat", "Latitud (opcional)", None, "number", step="any"),
                        md=6,
                    ),
                    dbc.Col(
                        field("lon", "Longitud (opcional)", None, "number", step="any"),
                        md=6,
                    ),
                ],
                className="g-2",
            ),
            html.H5("Perfil operativo (opcional)", className="mt-3"),
            perfil_fields(),
            action("add", "new", "Guardar cliente", "success"),
        ]
    if kind == "edit":
        c = get_client(first)
        return "Editar ficha del cliente", [
            field("name", "Nombre completo", c["nombre_completo"]),
            field("email", "Correo", c["correo"]),
            field("phone", "Teléfono", c["telefono"]),
            perfil_fields(c),
            html.Div(
                [nav_back(first), action("edit", first, "Guardar cambios", "success")],
                className="d-flex gap-2",
            ),
        ]
    if kind == "note":
        return "Agregar nota técnica", [
            html.P(
                link_cliente(first, get_client(first)["nombre_completo"], "modal-name")
            ),
            field("note-title", "Título", "Observación técnica"),
            field("note", "Nota", typ="textarea", rows=5),
            html.Div(
                [nav_back(first), action("note", first, "Guardar nota", "success")],
                className="d-flex gap-2",
            ),
        ]
    if kind == "maintenance":
        from components.formulario_intervencion import formulario
        return formulario(first, parts[1] if len(parts)>1 else None)
    if kind == 'detalle-intervencion':
        from components.formulario_intervencion import detalle_registrado
        return detalle_registrado(first)
    if kind in ("alert", "evidencia-alerta"):
        a = alert_view()
        r = a[a.id_alerta.eq(first)].iloc[0]
        cid = r.id_cliente
        contenido = [
            html.H5(r.tipo_alerta),
            html.P(
                [
                    link_cliente(cid, r.nombre_completo, "modal-alert"),
                    f" · {r.fecha_deteccion}",
                ]
            ),
            badge(r.prioridad),
            html.P(txt(r.descripcion), className="mt-2"),
            dbc.Alert(recomendacion(r.tipo_alerta), color="light"),
            dcc.Graph(config={"displayModeBar": False}, 
                figure=energy_fig(r.id_instalacion, start=r.fecha_inicio, end=None)
            )
            if r.origen == "Monitoreo energético"
            else html.Div(),
            html.P(
                f"Detección: {r.estado}. La gestión manual no altera la señal energética histórica.",
                className="muted",
            ),
        ]
        if kind == 'evidencia-alerta':
            return 'Evidencia técnica', contenido
        return 'Revisar recomendación', contenido + [
            field(
                "alert-status",
                "Decisión del técnico",
                r.gestion,
                options=options(GESTIONES),
                searchable=False,
            ),
            field("note", "Nota de seguimiento", txt(r.nota, ""), "textarea", rows=3),
            html.Div(
                [
                    action("alert", first, "Guardar decisión", "success"),
                    opener(
                        "contact",
                        f"{cid}|WhatsApp|{first}|alerta",
                        "WhatsApp",
                        "success",
                        outline=True,
                    ),
                    opener(
                        "contact",
                        f"{cid}|Correo|{first}|alerta",
                        "Correo",
                        outline=True,
                    ),
                    nav_back(cid),
                ],
                className="d-flex flex-wrap gap-2",
            ),
        ]
    if kind == "contact":
        cid = first
        channel = parts[1] if len(parts) > 1 else "WhatsApp"
        aid = parts[2] if len(parts) > 2 and parts[2] else None
        c = get_client(cid)
        message = f"Hola, {c['nombre_completo']}. Somos Solar Manager. Queremos coordinar una visita técnica a su instalación. ¿Podría confirmar su disponibilidad para el {hoy() + timedelta(days=1):%d/%m/%Y} a las 09:00? Gracias."
        return f"Contacto por {channel}", [
            dbc.Alert(
                "Modo demostración: los contactos son ficticios. Puedes copiar el mensaje, pero no se enviará ni se recibirá una respuesta real.",
                color="info",
            ),
            html.P(
                [
                    link_cliente(cid, c["nombre_completo"], "modal-contact"),
                    f" · {txt(c['correo'] if channel == 'Correo' else c['telefono'])}",
                ]
            ),
            dbc.Row(
                [
                    dbc.Col(
                        field(
                            "contact-date",
                            "Fecha propuesta",
                            str(hoy() + timedelta(days=1)),
                            "date",
                        ),
                        md=6,
                    ),
                    dbc.Col(
                        field("contact-time", "Hora propuesta", "09:00", "time"), md=6
                    ),
                ],
                className="g-2",
            ),
            html.Div(
                [
                    html.Label("Mensaje de ejemplo", className="fw-semibold"),
                    dcc.Clipboard(
                        target_id="draft-text",
                        title="Copiar mensaje",
                        style={"float": "right", "cursor": "pointer"},
                    ),
                    html.Pre(message, id="draft-text", className="draft"),
                ]
            ),
            field(
                "contact-response",
                "Respuesta registrada",
                "Sin respuesta",
                options=options(
                    ["Sin respuesta", "Aceptada", "Rechazada", "Postergada"]
                ),
                searchable=False,
            ),
            field("note", "Observación", typ="textarea", rows=2),
            html.Small(
                "Si registras Aceptada se confirma una visita de 90 minutos, solo si el bloque está libre.",
                className="muted d-block mb-2",
            ),
            html.Div(
                [
                    nav_back(cid),
                    action("contact", key, "Registrar respuesta", "success"),
                ],
                className="d-flex gap-2",
            ),
        ]
    if kind == "day":
        d = to_date(first)
        a = day_agenda(d)
        occupied = a[a.estado.isin(["Confirmada", "Agendada", "Realizada"])]
        blocks = []
        for h in HORARIOS:
            free = True
            s = minutes(h)
            for r in occupied.itertuples():
                t = minutes(r.hora)
                free = free and not (s < t + int(r.duracion_min) and s + 90 > t)
            if d < hoy() or d.weekday() >= 5:
                free = False
            blocks.append(
                dbc.Col(
                    panel(
                        [
                            html.Strong(h),
                            html.Div(
                                "Disponible" if free else "No disponible",
                                className="small muted",
                            ),
                            opener(
                                "schedule",
                                f"day|{d}|{h}|90",
                                "Agendar",
                                "success",
                                disabled=not free,
                            ),
                        ],
                        "slot",
                    ),
                    xs=6,
                    md=3,
                )
            )
        return f"Agenda · {d:%d/%m/%Y}", [
            dbc.Row(blocks, className="g-2 mb-3"),
            html.Div(
                [
                    html.H5("Visitas del día"),
                    opener(
                        "schedule",
                        f"day|{d}|09:00|90|manual",
                        "＋ Agendar otro horario",
                        "success",
                        disabled=d < hoy() or d.weekday() >= 5,
                    ),
                ],
                className="d-flex justify-content-between mb-2",
            ),
            day_rows(d),
        ]
    if kind == "schedule":
        cid = None if first == "day" else first
        d = parts[1] if len(parts) > 1 else str(hoy())
        h = parts[2] if len(parts) > 2 else "09:00"
        duration = int(parts[3]) if len(parts) > 3 else 90
        return "Agendar visita", [
            field(
                "schedule-client",
                "Cliente",
                cid or (client_options()[0]["value"] if client_options() else None),
                options=client_options(),
                searchable=True,
            ),
            dbc.Row(
                [
                    dbc.Col(field("schedule-date", "Fecha", d, "date"), md=4),
                    dbc.Col(field("schedule-time", "Hora", h, "time"), md=4),
                    dbc.Col(
                        field(
                            "schedule-duration",
                            "Duración (min)",
                            duration,
                            "number",
                            min=30,
                            step=15,
                        ),
                        md=4,
                    ),
                ],
                className="g-2",
            ),
            field("schedule-motive", "Motivo", "Visita técnica"),
            field(
                "schedule-confirm",
                "¿El cliente confirmó la visita?",
                "No",
                options=options(["No", "Sí"]),
                searchable=False,
            ),
            field("note", "Nota", typ="textarea", rows=2),
            html.Small(
                "No se ocupará el bloque si el cliente aún no ha confirmado. Se comprueba el solapamiento con otras visitas.",
                className="muted d-block mb-2",
            ),
            html.Div(
                [
                    opener("day", f"{d}|back-modal", "← Ver día", outline=True),
                    action("schedule", key, "Confirmar y agendar", "success"),
                ],
                className="d-flex gap-2",
            ),
        ]
    if kind in ["reschedule", "cancel"]:
        a = read("agenda")
        r = a[a.id_visita.eq(first)].iloc[0]
        d = str(r.fecha)[:10]
        common = [
            html.P(
                [
                    link_cliente(
                        r.id_cliente,
                        get_client(r.id_cliente)["nombre_completo"],
                        "modal-visit",
                    ),
                    f" · {d} · {r.hora} · {r.duracion_min} min",
                ]
            )
        ]
        if kind == "reschedule":
            common += [
                field("schedule-date", "Nueva fecha", d, "date"),
                field("schedule-time", "Nueva hora", r.hora, "time"),
            ]
        else:
            common += [
                dbc.Alert(
                    "La visita quedará en el historial como cancelada. El horario quedará libre.",
                    color="warning",
                )
            ]
        common += [
            html.Div(
                [
                    opener("day", f"{d}|back-modal", "← Ver día", outline=True),
                    action(
                        kind,
                        first,
                        "Guardar nueva fecha y hora"
                        if kind == "reschedule"
                        else "Confirmar cancelación",
                        "success" if kind == "reschedule" else "danger",
                    ),
                ],
                className="d-flex gap-2",
            )
        ]
        return (
            "Reagendar visita" if kind == "reschedule" else "Cancelar visita"
        ), common
    raise ValueError("Ventana desconocida.")


# ---------- Vista y callbacks de página ----------

def registrar_callbacks_pagina(app):
    @app.callback(
        Output("draft-text", "children"),
        Input({"type": "field", "name": "contact-date"}, "value"),
        Input({"type": "field", "name": "contact-time"}, "value"),
        State("modal-context", "data"),
    )
    def update_draft(d, h, context):
        if not context or context["kind"] != "contact":
            return no_update
        c = get_client(context["key"].split("|")[0])
        day = to_date(d)
        return (
            f"Hola, {c['nombre_completo']}. Somos Solar Manager. Queremos coordinar una visita técnica a su instalación. ¿Podría confirmar su disponibilidad para el {day:%d/%m/%Y} a las {h}? Gracias."
            if day and h
            else "Selecciona fecha y hora para preparar el mensaje."
        )

    @app.callback(
        Output({"type": "client-tab-content", "cid": MATCH}, "children"),
        Input({"type": "client-tabs", "cid": MATCH}, "active_tab"),
        State({"type": "client-tabs", "cid": MATCH}, "id"),
        prevent_initial_call=True,
    )
    def show_client_tab(tab, identity):
        if not tab:
            return no_update
        return client_tab(identity["cid"], tab)

    @app.callback(
        Output("detail-modal", "is_open"),
        Output("modal-title", "children"),
        Output("modal-body", "children"),
        Input("modal-context", "data"),
        Input("revision", "data"),
    )
    def show_modal(context, revision):
        if not context:
            return False, "", []
        try:
            t, b = render_modal_content(context)
            return True, t, b
        except (ValueError, KeyError, IndexError) as exc:
            return True, "Aviso", dbc.Alert(str(exc), color="warning")

    @app.callback(
        Output("modal-context", "data"),
        Output("revision", "data"),
        Output("modal-feedback", "children"),
        Input({"type": "open-modal", "kind": ALL, "key": ALL}, "n_clicks"),
        Input({"type": "action", "kind": ALL, "key": ALL}, "n_clicks"),
        Input("close-modal", "n_clicks"),
        Input({"type": "client-graph", "scope": ALL}, "clickData"),
        State({"type": "field", "name": ALL}, "id"),
        State({"type": "field", "name": ALL}, "value"),
        State("modal-context", "data"),
        State("revision", "data"),
        prevent_initial_call=True,
    )
    def modal_actions(
        open_clicks,
        action_clicks,
        close_clicks,
        graph_clicks,
        field_ids,
        field_values,
        context,
        rev,
    ):
        trigger = ctx.triggered_id
        if trigger == "close-modal":
            return (context or {}).get("parent"), no_update, ""
        if not isinstance(trigger, dict):
            return no_update, no_update, no_update
        if trigger.get("type") == "client-graph":
            data = next(
                (x.get("value") for x in ctx.inputs_list[3] if x.get("id") == trigger), None
            )
            if not data or not data.get("points"):
                return no_update, no_update, no_update
            custom = data["points"][0].get("customdata")
            if not custom:
                return no_update, no_update, no_update
            return {"kind": "client", "key": str(custom[0])}, no_update, ""
        # Una actualización del layout también cambia el conjunto de IDs dinámicos.
        # Solo se procesa un clic verdadero del botón correspondiente.
        group = ctx.inputs_list[0 if trigger.get("type") == "open-modal" else 1]
        if not any(x.get("id") == trigger and x.get("value", 0) for x in group):
            return no_update, no_update, no_update
        kind = trigger.get("kind")
        key = str(trigger.get("key"))
        parts = key.split("|")
        first = parts[0]
        if trigger.get("type") == "open-modal":
            if kind in ("map-general", "analisis-caso"):
                return None, no_update, ""
            if kind == "regresar-caso":
                return {"kind":"caso-integrado","key":key}, no_update, ""
            ancestor = context
            while ancestor:
                if ancestor.get('kind') == kind and ancestor.get('key') == key:
                    return ancestor, no_update, ""
                ancestor = ancestor.get('parent')
            return {"kind": kind, "key": key, "parent": context}, no_update, ""
        f = {x["name"]: v for x, v in zip(field_ids, field_values)}

        def next_context(k, v):
            return {"kind": k, "key": str(v)}

        try:
            if kind=='enviar-gmail':
                from services.gmail_operativo import enviar
                enviar(int(key),f.get('com-destino'))
                return context,(rev or 0)+1,dbc.Alert('Correo enviado por Gmail. La solicitud queda pendiente de respuesta.',color='success')
            with connection() as con:
                # Serializa escrituras y validación de horarios.
                con.execute("BEGIN IMMEDIATE")
                newcontext = no_update
                message = "Cambios guardados."
                if kind in ("crear-jornada", "crear-remota", "registrar-envio", "resolver-jornada", "guardar-jornada", "guardar-bloqueo", "editar-solicitud", "cancelar-solicitud", "ampliar-visita"):
                    newcontext, message = accion_jornada(con, kind, key, f)
                elif kind == "add":
                    cid = add_client(con, f)
                    newcontext = next_context("client", cid)
                    message = f"Cliente {cid} creado correctamente."
                elif kind == "edit":
                    c = get_client(first, con)
                    name = str(f.get("name") or "").strip()
                    if not name:
                        raise ValueError("Indica un nombre.")
                    con.execute(
                        "UPDATE clientes SET nombre_completo=?,correo=?,telefono=? WHERE id_cliente=?",
                        (name, f.get("email") or "", f.get("phone") or "", first),
                    )
                    actualizar(con, first, f)
                    event(
                        con,
                        first,
                        c["id_instalacion"],
                        hoy(),
                        "Cliente",
                        "Ficha del cliente actualizada",
                        "Registro modificado por el técnico.",
                    )
                    newcontext = next_context("client", first)
                elif kind == "note":
                    c = get_client(first, con)
                    note = str(f.get("note") or "").strip()
                    if not note:
                        raise ValueError("Escribe una nota.")
                    event(
                        con,
                        first,
                        c["id_instalacion"],
                        hoy(),
                        "Nota técnica",
                        str(f.get("note-title") or "Observación técnica"),
                        note,
                    )
                    newcontext = next_context("client", first)
                    message = "Nota agregada a la bitácora."
                elif kind == "maintenance":
                    from services.registro_intervenciones import registrar_intervencion
                    mid=registrar_intervencion(con,first,parts[1] if len(parts)>1 else None,f)
                    newcontext=next_context('detalle-intervencion',mid)
                    message=f"Intervención {mid} registrada. El historial y los estados se actualizaron; la recuperación energética requiere evidencia."
                elif kind == "alert":
                    cid = guardar_decision(con, first, f.get("alert-status"), f.get("note"))
                    message = "Decisión registrada; se conserva el estado de detección y no se crea una visita automáticamente."
                    newcontext = next_context("client", cid)
                elif kind == "contact":
                    coid, vid = register_contact(
                        con,
                        first,
                        parts[1],
                        f.get("contact-response"),
                        f.get("contact-date"),
                        f.get("contact-time"),
                        f.get("note"),
                        parts[2] if len(parts) > 2 and parts[2] else None,
                    )
                    message = f"Contacto simulado {coid} registrado." + (
                        f" Visita {vid} confirmada." if vid else ""
                    )
                    newcontext = next_context("client", first)
                elif kind == "schedule":
                    if f.get("schedule-confirm") != "Sí":
                        raise ValueError("Registra primero la confirmación del cliente.")
                    vid = book(
                        con,
                        f.get("schedule-client"),
                        f.get("schedule-date"),
                        f.get("schedule-time"),
                        f.get("schedule-duration"),
                        f.get("schedule-motive") or "Visita técnica",
                        note=f.get("note") or "Confirmación registrada por el técnico.",
                    )
                    message = f"Visita {vid} confirmada."
                    newcontext = next_context("day", f.get("schedule-date"))
                elif kind in ["cancel", "reschedule"]:
                    r = con.execute(
                        "SELECT fecha FROM agenda WHERE id_visita=?", (first,)
                    ).fetchone()
                    if not r:
                        raise ValueError("Visita no encontrada.")
                    visit_change(
                        con, first, kind, f.get("schedule-date"), f.get("schedule-time")
                    )
                    newcontext = next_context(
                        "day",
                        f.get("schedule-date")
                        if kind == "reschedule"
                        else str(r["fecha"])[:10],
                    )
                    message = (
                        "Visita reprogramada."
                        if kind == "reschedule"
                        else "Visita cancelada. Bloque liberado."
                    )
                else:
                    raise ValueError("Acción desconocida.")
            if isinstance(newcontext, dict):
                # Los pasos de una gestión reemplazan el paso anterior, no apilan formularios obsoletos.
                parent=(context or {}).get('parent')
                if kind in ('editar-solicitud','cancelar-solicitud') and parent and parent.get('kind')=='respuesta-jornada':
                    parent=parent.get('parent')
                newcontext={**newcontext,'parent':parent}
            elif newcontext is None and context:
                newcontext=context.get('parent')
            return (
                newcontext,
                (rev or 0) + 1,
                dbc.Alert(message, color="success", className="mb-3"),
            )
        except (ValueError, TypeError, sqlite3.Error) as exc:
            return (
                no_update,
                no_update,
                dbc.Alert(str(exc), color="warning", className="mb-3"),
            )

    @app.callback(
        Output("com-abrir", "href"),
        Output("com-abrir", "style"),
        Output("com-aviso", "children"),
        Input("com-canal", "data"),
        Input({"type":"field", "name":"com-destino"}, "value"),
        Input({"type":"field", "name":"com-asunto"}, "value"),
        Input({"type":"field", "name":"com-mensaje"}, "value"),
    )
    def preparar_enlace_comunicacion(canal, destino, asunto, texto):
        from services.gestion_comunicaciones import enlace_contacto
        try:
            return enlace_contacto(canal,destino,asunto,texto), {}, "Borrador preparado; todavía no enviado."
        except ValueError as exc:
            return None, {"display":"none"}, str(exc)
