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


def perfil_fields(c=None, campos=None):
    c = c or {}
    return dbc.Row(
        [dbc.Col(field("perfil-" + k, ETIQUETAS[k], c.get(k),
                       options=options(OPCIONES[k]) if k in OPCIONES else None,
                       **({"searchable": False} if k in OPCIONES else {})), md=6)
         for k in (EDITABLES if campos is None else campos)], className="g-2",
    )


def formulario_alta(anterior=None):
    from services.clientes import (catalogo_equipos, ORIENTACIONES, ficha_para_alta,
                                   clave_direccion, referencia_coordenadas_manual, MOTIVOS_REEMPLAZO)
    c = ficha_para_alta(anterior) if anterior else {}
    ubicacion = clave_direccion(c.get("comuna"), c.get("calle"), c.get("numero_sintetico"))
    meta = ""
    if anterior and c.get("lat") is not None and c.get("lon") is not None and c.get("calle"):
        meta = referencia_coordenadas_manual(ubicacion, c["lat"], c["lon"])
    from services.fechas import fecha_visible
    paneles, inversores = catalogo_equipos()
    comunas = sorted(read("instalaciones").comuna.dropna().unique())
    def select_modelos(modelos, marca, modelo, potencia, unidad):
        return [{"label": f"{v[marca]} · {v[modelo]} · {v[potencia]:g} {unidad}", "value": k}
                for k, v in modelos.items()]
    def fila(*campos):
        return dbc.Row([dbc.Col(c, md=6) for c in campos], className="g-2")
    cliente = [fila(field("name", "Nombre completo", c.get("nombre_completo")), field("email", "Correo", c.get("correo")),
                    field("phone", "Teléfono", c.get("telefono"))),
               perfil_fields(c, campos=["canal_preferido", "disponibilidad_cliente"])]
    propiedad = [fila(field("comuna", "Comuna", c.get("comuna"), options=options(comunas), searchable=False)),
                 dbc.Row([
                     dbc.Col(field("perfil-calle", ETIQUETAS["calle"], c.get("calle")), md=5),
                     dbc.Col(field("perfil-numero_sintetico", ETIQUETAS["numero_sintetico"], c.get("numero_sintetico")), md=5),
                     dbc.Col(dbc.Button("Buscar dirección", id="alta-buscar-direccion", n_clicks=0,
                                       color="link", size="sm", className="text-success p-0 text-decoration-underline"),
                             md=2, className="d-flex align-items-end pb-3"),
                 ], className="g-2"),
                 html.Div([
                     dcc.Loading(html.Div(id="alta-estado-busqueda", className="small mt-2")),
                     html.Div(dcc.Dropdown(id="alta-resultados-direccion", options=[], value=None,
                                           searchable=False, clearable=False,
                                           placeholder="Selecciona una coincidencia"),
                              id="alta-resultados-contenedor", style={"display":"none"}),
                     html.Div(id="alta-seleccion-error", className="small text-warning"),
                     dcc.Store(id="alta-direcciones-datos", data={"direccion": ubicacion, "resultados": []}),
                     html.Div(field("alta-fuente-ubicacion", "Fuente", meta), style={"display":"none"}),
                     html.Small("Búsqueda externa de calle, número y comuna · Photon / OpenStreetMap. Usa solo direcciones autorizadas o de referencia.", className="muted d-block mt-2"),
                 ], className="mb-3"),
                 fila(field("lat", "Latitud", c.get("lat"), typ="number", step="any"),
                      field("lon", "Longitud", c.get("lon"), typ="number", step="any")),
                 html.Div([
                     html.Div(id="alta-verificacion-ubicacion"),
                     dbc.Button("Conservar coordenadas", id="alta-conservar-coordenadas", n_clicks=0,
                                color="link", size="sm", className="text-success p-0 text-decoration-underline",
                                style={"display": "none"}),
                 ], className="small mb-2"),
                 html.Small("Puedes editar las coordenadas manualmente. Son necesarias para el mapa y el emulador.", className="muted d-block mb-3"),
                 perfil_fields(c, campos=["tipo_propiedad", "pisos", "cubierta"]),
                 fila(field("perfil-ubicacion_paneles", "Ubicación de paneles", c.get("ubicacion_paneles") or "Sobre techumbre",
                            options=options(["Sobre techumbre", "Sobre suelo"]), searchable=False)),
                 perfil_fields(c, campos=["dificultad_acceso", "equipamiento", "observaciones_acceso"])]
    equipo = [field("alta-panel", "Modelo de panel", c.get("id_modelo_panel"), options=select_modelos(paneles, "marca_panel", "modelo_panel", "potencia_wp", "Wp"), searchable=False),
              fila(field("panels", "Cantidad de paneles", c.get("cantidad_paneles", 12), "number", min=1, step=1),
                   field("alta-inversor", "Modelo de inversor", c.get("id_modelo_inversor"), options=select_modelos(inversores, "marca_inversor", "modelo_inversor", "potencia_ac_kw", "kW"), searchable=False)),
              html.Div(id="alta-resumen-potencia", className="panel mb-3"),
              fila(field("alta-orientacion", "Orientación", c.get("orientacion"), options=options(ORIENTACIONES), searchable=False),
                   field("alta-inclinacion", "Inclinación (°)", c.get("inclinacion_grados"), typ="number", min=0, max=90, step="any")),
              html.Small("Catálogo del escenario sintético. No verifica diseño de strings ni compatibilidad eléctrica.", className="muted")]
    avisos = []
    if anterior:
        from services.clientes import impedimentos_archivo
        with connection() as con:
            avisos = impedimentos_archivo(con, anterior)
            alertas_abiertas = con.execute("SELECT count(*) FROM alertas WHERE id_cliente=? AND estado='Activa'", (anterior,)).fetchone()[0]
    activacion = [field("install-date", "Fecha de nueva configuración" if anterior else "Fecha de instalación", str(hoy()), "date", max=str(hoy()), disabled=bool(anterior)),
                  html.P(fecha_visible(hoy()), id="alta-fecha-visible", className="small muted"),
                  html.Div(id="alta-resumen-duracion", className="panel mb-3"),
                  html.P("Estado inicial: Activo · Monitoreo simulado habilitado.", className="fw-semibold"),
                  html.P("El emulador comenzará desde su incorporación. No se inventarán mediciones ni mantenciones anteriores. La primera jornada parcial no se evalúa como día completo.", className="muted"),
                  *([field("alta-motivo", "Motivo de nuevo registro", options=options(MOTIVOS_REEMPLAZO), searchable=False),
                     html.P("La ficha anterior quedará archivada. Las mediciones, mantenciones y gestiones históricas no se copiarán. En una ampliación o reemplazo se conserva el ciclo preventivo; en otro domicilio se inicia un nuevo ciclo.", className="muted"),
                     html.P(f"Alertas activas en ficha anterior: {alertas_abiertas}. El archivo no equivale a una reparación.", className="muted"),
                     *[html.P(a, className="text-warning") for a in avisos],
                     field("alta-confirmar", "Confirmar archivo de la ficha anterior", "No", options=options(["No", "Sí"]), searchable=False)] if anterior else []),
                  action("add", anterior or "new", "Registrar y archivar ficha anterior" if anterior else "Guardar cliente e instalación", "success", disabled=bool(avisos))]
    tabs = [("cliente", "Cliente", cliente), ("propiedad", "Propiedad", propiedad),
            ("equipo", "Equipamiento", equipo), ("activacion", "Activación", activacion)]
    # Mantener todos los campos montados para preservar valores y State(ALL).
    return [html.P("Completa las cuatro pestañas antes de guardar.", className="muted"),
            html.P(f"Ficha de origen: {anterior} · {c.get('id_instalacion')} · {c.get('nombre_completo')}. Se asignarán nuevos identificadores al guardar.", className="fw-semibold") if anterior else None,
            dbc.Tabs([dbc.Tab(label=label, tab_id=key) for key, label, _ in tabs],
                     id="alta-tabs", active_tab="cliente"),
            *[html.Div(body, id="alta-paso-"+key, className="pt-3",
                       style={} if key=="cliente" else {"display":"none"}) for key, _, body in tabs]]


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
    archivada = r.get("estado_cliente") == "Inactivo"
    if archivada:
        actions = html.P("Ficha archivada · Solo consulta. No participa en el monitoreo ni en nuevas gestiones.", className="muted")
    else:
        actions.children += [opener("add", cid, "Registrar nueva configuración", "success", outline=True),
                             opener("archivar-ficha", cid, "Archivar ficha", outline=True)]
    with connection() as con:
        origen = get_client(cid, con)
        sucesora = con.execute("SELECT id_cliente FROM clientes WHERE ficha_anterior=?", (cid,)).fetchone()
        n_bit = con.execute(
            "SELECT count(*) FROM bitacora WHERE id_cliente=?", (cid,)
        ).fetchone()[0]
        n_alertas = con.execute("SELECT count(*) FROM alertas WHERE id_cliente=?", (cid,)).fetchone()[0] if archivada else r["n_alertas"]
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
                ("alertas", f"Alertas ({n_alertas})"),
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
                html.Span("Archivada", className="muted") if archivada else badge(r["nivel"]),
            ],
            className="d-flex justify-content-between mb-3",
        ),
        actions,
        html.Div([
            html.P(["Ficha anterior: ", link_cliente(origen["ficha_anterior"], origen["ficha_anterior"], "origen-ficha")]) if origen.get("ficha_anterior") else None,
            html.P(["Ficha sucesora: ", link_cliente(sucesora[0], sucesora[0], "sucesora-ficha")]) if sucesora else None,
            html.P(f"Archivo: {origen.get('fecha_archivo') or 'Sin fecha'} · {origen.get('motivo_archivo') or 'Registro inactivo'}", className="muted") if archivada else None,
        ]),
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
                (ETIQUETAS[k], "Archivado" if k == "estado_cliente" and r.get(k) == "Inactivo" else txt(r.get(k)))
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
        if get_client(cid).get("estado_cliente") == "Inactivo":
            return table(["Tipo", "Prioridad", "Estado al cierre", "Gestión histórica"], [[x.tipo_alerta, x.prioridad, x.estado, x.gestion] for x in a.itertuples()]) if len(a) else empty("Sin antecedentes de alertas.")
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
    if kind == "registrar-instalacion":
        with connection() as con:
            clientes = con.execute("SELECT id_cliente,nombre_completo,id_instalacion,comuna FROM clientes WHERE COALESCE(estado_cliente,'Activo')<>'Inactivo' ORDER BY nombre_completo").fetchall()
        return "Registrar instalación", [
            opener("add", "new", "Nuevo cliente", "success"),
            html.Hr(), html.H6("Cliente existente"),
            field("alta-origen", "Buscar ficha activa", options=[{"label": f"{c['nombre_completo']} · {c['id_cliente']} · {c['id_instalacion']} · {c['comuna']}", "value": c["id_cliente"]} for c in clientes], searchable=True),
            action("cargar-ficha", "origen", "Cargar datos de la ficha", "success", outline=True),
            html.P("Utiliza esta opción para ampliación, reemplazo o cambio de domicilio. Se archivará la ficha anterior solo al confirmar el nuevo registro.", className="muted mt-3")]
    if kind == "add":
        return "Registrar instalación" if first == "new" else "Registrar nueva configuración", formulario_alta(None if first == "new" else first)
    if kind == "archivar-ficha":
        from services.clientes import impedimentos_archivo
        with connection() as con:
            c = get_client(first, con)
            avisos = impedimentos_archivo(con, first)
            n = con.execute("SELECT count(*) FROM alertas WHERE id_cliente=? AND estado='Activa'", (first,)).fetchone()[0]
        return "Archivar ficha", [html.H5(c["nombre_completo"]),
            html.P(f"{first} · {c['id_instalacion']} · {n} alertas activas. El archivo no acredita su reparación."),
            html.P("El historial seguirá disponible. Se detendrá el monitoreo y no se ofrecerán nuevas visitas."),
            *[html.P(a, className="text-warning") for a in avisos],
            field("archivo-motivo", "Motivo del archivo", typ="textarea", rows=2),
            field("archivo-confirmar", "Confirmar archivo", "No", options=options(["No", "Sí"]), searchable=False),
            action("archivar-ficha", first, "Confirmar archivo", "danger", disabled=bool(avisos))]
    if kind == "edit":
        c = get_client(first)
        return "Editar ficha del cliente", [
            field("name", "Nombre completo", c["nombre_completo"]),
            field("email", "Correo", c["correo"]),
            field("phone", "Teléfono", c["telefono"]),
            perfil_fields(c, campos=["canal_preferido", "disponibilidad_cliente"]),
            html.Small("Solo datos personales y preferencias de contacto. Para cambios de propiedad o equipamiento, registra una nueva configuración.", className="muted d-block mb-3"),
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
        Output("alta-resultados-direccion", "options"),
        Output("alta-resultados-direccion", "value"),
        Output("alta-resultados-contenedor", "style"),
        Output("alta-direcciones-datos", "data"),
        Output("alta-estado-busqueda", "children"),
        Output({"type": "field", "name": "perfil-calle"}, "value"),
        Output({"type": "field", "name": "perfil-numero_sintetico"}, "value"),
        Output({"type": "field", "name": "lat"}, "value"),
        Output({"type": "field", "name": "lon"}, "value"),
        Output({"type": "field", "name": "alta-fuente-ubicacion"}, "value"),
        Output("alta-seleccion-error", "children"),
        Input("alta-buscar-direccion", "n_clicks"),
        Input("alta-conservar-coordenadas", "n_clicks"),
        Input("alta-resultados-direccion", "value"),
        Input({"type": "field", "name": "comuna"}, "value"),
        Input({"type": "field", "name": "perfil-calle"}, "value"),
        Input({"type": "field", "name": "perfil-numero_sintetico"}, "value"),
        State("alta-direcciones-datos", "data"),
        State({"type": "field", "name": "lat"}, "value"),
        State({"type": "field", "name": "lon"}, "value"),
        State("modal-context", "data"),
        State({"type": "field", "name": "alta-fuente-ubicacion"}, "value"),
        prevent_initial_call=True,
    )
    def gestionar_ubicacion_alta(clicks, conservar, valor, comuna, calle, numero, data, lat, lon, context, meta):
        import json
        from services.clientes import (buscar_direcciones, clave_direccion, transicion_direccion,
                                      referencia_coordenadas_manual, referencia_anterior)

        if not context or context.get("kind") != "add":
            return (no_update,) * 11
        actual = clave_direccion(comuna, calle, numero)
        disparos = ctx.triggered_prop_ids
        if "alta-conservar-coordenadas.n_clicks" in disparos and conservar:
            try:
                referencia = referencia_coordenadas_manual(actual, lat, lon)
            except ValueError as exc:
                return (no_update,) * 10 + (str(exc),)
            return (no_update,) * 9 + (referencia, "")
        if "alta-buscar-direccion.n_clicks" in disparos and clicks:
            evento = "buscar"
        elif "alta-resultados-direccion.value" in disparos:
            evento = "seleccionar"
        else:
            evento = "editar"
        accion, nuevo, r = transicion_direccion(data, actual, evento, valor)
        if accion == "ignorar":
            return (no_update,) * 11
        if accion == "seleccionar":
            return (no_update, no_update, no_update, nuevo, no_update,
                    r["calle"], r["numero"], r["lat"], r["lon"],
                    json.dumps(r, ensure_ascii=False), "")

        # Invalidar coincidencias, pero conservar coordenadas y su procedencia
        # hasta que se seleccione otro punto o el usuario confirme la ubicación.
        referencia = referencia_anterior(meta, data, actual, lat, lon)
        oculto = {"display": "none"}
        if accion == "limpiar":
            tenia_ubicacion = bool((data or {}).get("resultados")) or lat is not None or lon is not None
            mensaje = html.Span("Dirección modificada. Puedes buscar nuevamente si lo necesitas.", className="muted") if tenia_ubicacion else ""
            return ([], None, oculto, nuevo, mensaje, no_update, no_update,
                    no_update, no_update, referencia, "")
        try:
            resultados = buscar_direcciones(comuna, calle, numero)
        except ValueError as exc:
            mensaje = html.Span(str(exc), className="text-warning")
            return ([], None, oculto, nuevo, mensaje, no_update, no_update,
                    no_update, no_update, referencia, "")
        if not resultados:
            mensaje = html.Span("Sin coincidencias de dirección en la comuna. Revisa la escritura o ingresa las coordenadas manualmente.", className="text-warning")
            return ([], None, oculto, nuevo, mensaje, no_update, no_update,
                    no_update, no_update, referencia, "")
        opts = []
        for i, r in enumerate(resultados):
            detalle = f"{r['calle']} {r['numero']}" if r["exacta"] else f"{r['calle']} (ubicación aproximada de calle; número sin verificar)"
            opts.append({"label": f"{detalle} · {r['localidad']}, Chile", "value": str(i)})
        nuevo["resultados"] = resultados
        return (opts, None, {}, nuevo, html.Span("Selecciona la dirección correcta de la lista.", className="muted"),
                no_update, no_update, no_update, no_update, referencia, "")

    @app.callback(
        Output("alta-verificacion-ubicacion", "children"),
        Output("alta-conservar-coordenadas", "style"),
        Input({"type":"field", "name":"lat"}, "value"),
        Input({"type":"field", "name":"lon"}, "value"),
        Input({"type":"field", "name":"comuna"}, "value"),
        Input({"type":"field", "name":"perfil-calle"}, "value"),
        Input({"type":"field", "name":"perfil-numero_sintetico"}, "value"),
        Input({"type":"field", "name":"alta-fuente-ubicacion"}, "value"),
    )
    def revisar_ubicacion(lat, lon, comuna, calle, numero, meta):
        from services.clientes import fuente_direccion, seleccion_corresponde_direccion
        from services.formatos import as_num
        a, b = as_num(lat), as_num(lon)
        if a is None or b is None or not (-90 <= a <= 90 and -180 <= b <= 180):
            return "", {"display": "none"}
        f = {'lat':lat, 'lon':lon, 'comuna':comuna, 'perfil-calle':calle,
             'perfil-numero_sintetico':numero, 'alta-fuente-ubicacion':meta}
        fuente = fuente_direccion(f)
        if 'aproximación' in fuente:
            texto, clase = 'Ubicación aproximada de calle. El número no está verificado; revisa el punto antes de guardar.', 'text-warning'
        elif fuente != 'Registro manual':
            texto, clase = 'Número coincidente en la cartografía. Comprueba el punto antes de guardar.', 'text-success'
        elif meta and not seleccion_corresponde_direccion(f):
            texto, clase = 'Dirección modificada. Verifica el punto y conserva las coordenadas si corresponde.', 'text-warning'
        elif meta:
            texto, clase = 'Coordenadas de registro manual. Verifica el punto antes de guardar.', 'muted'
        else:
            texto, clase = 'Coordenadas ingresadas manualmente.', 'muted'
        url = f'https://www.openstreetmap.org/?mlat={a:.8f}&mlon={b:.8f}#map=18/{a:.8f}/{b:.8f}'
        pendiente = bool(meta) and not seleccion_corresponde_direccion(f)
        return [html.Span(texto, className=clase), ' · ',
                html.A('Ver ubicación en mapa', href=url, target='_blank', rel='noopener noreferrer', className='fw-semibold')], ({} if pendiente else {'display': 'none'})

    @app.callback(
        [Output("alta-paso-"+k, "style") for k in ("cliente", "propiedad", "equipo", "activacion")],
        Input("alta-tabs", "active_tab"),
    )
    def mostrar_paso_alta(tab):
        return [{} if k==tab else {"display":"none"} for k in ("cliente", "propiedad", "equipo", "activacion")]

    @app.callback(
        Output("alta-resumen-potencia", "children"),
        Input({"type":"field", "name":"alta-panel"}, "value"),
        Input({"type":"field", "name":"panels"}, "value"),
        Input({"type":"field", "name":"alta-inversor"}, "value"),
    )
    def resumen_potencia_alta(modelo_panel, cantidad, modelo_inversor):
        from services.clientes import catalogo_equipos
        from services.formatos import as_num
        paneles, inversores = catalogo_equipos()
        p, i, n = paneles.get(modelo_panel), inversores.get(modelo_inversor), as_num(cantidad)
        if p is None or n is None or n<1 or n!=int(n):
            return html.Small("Selecciona panel y cantidad para calcular la potencia DC.", className="muted")
        dc = n*p["potencia_wp"]/1000
        return [html.Small(f"Potencia unitaria: {p['potencia_wp']} Wp", className="muted"),
                html.H5(fmt(dc, 3, " kWp DC"), className="text-success mt-1"),
                html.Div(f"Potencia AC: {fmt(i['potencia_ac_kw'], 2, ' kW')} · Relación DC/AC: {fmt(dc/i['potencia_ac_kw'], 2)}") if i else html.Small("Selecciona inversor para calcular la relación DC/AC.", className="muted")]

    @app.callback(
        Output("alta-resumen-duracion", "children"),
        Input({"type": "field", "name": "panels"}, "value"),
        Input({"type": "field", "name": "perfil-dificultad_acceso"}, "value"),
    )
    def resumen_duracion_alta(cantidad, dificultad):
        from services.perfiles import duracion
        from services.formatos import as_num

        n = as_num(cantidad)
        minutos = duracion(n, dificultad) if n is not None and n >= 1 and n == int(n) else None
        if minutos is None:
            return html.Small("Completa la cantidad de paneles y la dificultad de acceso para estimar la duración preventiva.", className="muted")
        return [html.Small("Duración preventiva estimada", className="muted"),
                html.H5(f"{minutos} minutos", className="text-success mt-1"),
                html.Small("Tiempo estimado de intervención según cantidad de paneles y dificultad de acceso. No incluye traslados ni margen de jornada.", className="muted")]

    @app.callback(Output("alta-fecha-visible", "children"), Input({"type":"field", "name":"install-date"}, "value"))
    def fecha_alta(valor):
        from services.fechas import fecha_visible
        return fecha_visible(valor)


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
            if kind == "cargar-ficha":
                cid = f.get("alta-origen")
                if not cid:
                    raise ValueError("Selecciona una ficha activa.")
                from services.clientes import ficha_para_alta
                ficha_para_alta(cid)
                return {"kind":"add", "key":cid, "parent":context}, no_update, ""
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
                    from services.clientes import reemplazar_ficha
                    cid = add_client(con, f) if first == "new" else reemplazar_ficha(con, first, f)
                    newcontext = next_context("client", cid)
                    message = f"Cliente {cid} creado correctamente." if first == "new" else f"Nueva ficha {cid} registrada; {first} archivada. Historial conservado."
                elif kind == "edit":
                    from services.clientes import editar_personal
                    editar_personal(con, first, f)
                    newcontext = next_context("client", first)
                elif kind == "archivar-ficha":
                    from services.clientes import archivar_ficha
                    if f.get("archivo-confirmar") != "Sí":
                        raise ValueError("Confirma el archivo de la ficha.")
                    archivar_ficha(con, first, f.get("archivo-motivo"))
                    newcontext = next_context("client", first)
                    message = "Ficha archivada. Historial conservado."
                elif kind == "note":
                    c = get_client(first, con)
                    if c.get("estado_cliente") == "Inactivo":
                        raise ValueError("La ficha está archivada.")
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
