"""Solar Manager: components/modales.py (refactorizacion sin cambios de reglas)."""
from services.nomenclatura_jornadas import preferencia_visible, opciones_preferencias, evento_visible, valor_personal_visible

from datetime import timedelta
from dash import dcc, html
import dash_bootstrap_components as dbc
from config import HORARIOS
from database import read, read_filtered, get_client, connection
from services.alertas import alert_view
from services.gestion_recomendaciones import recomendacion, GESTIONES
from services.clientes import cartera
from services.agenda import day_agenda, minutes
from services.fechas import hoy, to_date, fecha_visible
from services.formatos import fmt, txt
from components.comunes import (
    action,
    aviso_operativo,
    badge,
    client_options,
    opcion_cliente,
    empty,
    field,
    opener,
    options,
    panel,
    table,
)
from components.comunes import link_cliente, link_direccion
from components.mapas import mapa_individual
from components.graficos import energy_fig, evidencia_energia_fig, disponibilidad_evidencia_fig
from components.calendario import day_rows
from services.perfiles import ETIQUETAS, EDITABLES, OPCIONES, direccion


def perfil_fields(c=None, campos=None):
    c = c or {}
    return dbc.Row(
        [dbc.Col(field("perfil-" + k, ETIQUETAS[k], c.get(k),
                       options=(opciones_preferencias(OPCIONES[k]) if k == "disponibilidad_cliente" else options(OPCIONES[k])) if k in OPCIONES else None,
                       **({"searchable": False} if k in OPCIONES else {})), md=6)
         for k in (EDITABLES if campos is None else campos)], className="g-2",
    )


def formulario_alta(anterior=None):
    from services.clientes import (catalogo_equipos, ORIENTACIONES, ficha_para_alta,
                                   clave_direccion, referencia_coordenadas_existente, MOTIVOS_REEMPLAZO)
    c = ficha_para_alta(anterior) if anterior else {}
    ubicacion = clave_direccion(c.get("comuna"), c.get("calle"), c.get("numero_sintetico"))
    meta = ""
    if anterior and c.get("lat") is not None and c.get("lon") is not None and c.get("calle"):
        meta = referencia_coordenadas_existente(ubicacion, c["lat"], c["lon"], c.get("fuente_ubicacion"))
    from services.fechas import fecha_visible
    paneles, inversores = catalogo_equipos()
    comunas = sorted(read("instalaciones").comuna.dropna().unique())
    def select_modelos(modelos, marca, modelo, potencia, unidad):
        return [{"label": f"{v[marca]} · {v[modelo]} · {v[potencia]:g} {unidad}", "value": k}
                for k, v in modelos.items()]
    def fila(*campos):
        return dbc.Row([dbc.Col(c, md=6) for c in campos], className="g-2")
    cliente = [field("name", "Nombre completo", c.get("nombre_completo")),
               fila(field("email", "Correo", c.get("correo")), field("phone", "Teléfono", c.get("telefono"))),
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
                     *[aviso_operativo(a, "error") for a in avisos],
                     field("alta-confirmar", "Confirmar archivo de la ficha anterior", "No", options=options(["No", "Sí"]), searchable=False)] if anterior else []),
                  action("add", anterior or "new", "Registrar y archivar ficha anterior" if anterior else "Guardar cliente e instalación", "success", disabled=bool(avisos))]
    tabs = [("cliente", "Cliente", cliente), ("propiedad", "Propiedad", propiedad),
            ("equipo", "Equipamiento", equipo), ("activacion", "Activación", activacion)]
    # Mantener todos los campos montados para preservar valores y State(ALL).
    return [html.Small("Completa las cuatro pestañas antes de guardar.", className="muted d-block small mb-2"),
            html.P(f"Ficha de origen: {anterior} · {c.get('id_instalacion')} · {c.get('nombre_completo')}. Se asignarán nuevos identificadores al guardar.", className="fw-semibold solar-form-origin") if anterior else None,
            dbc.Tabs([dbc.Tab(label=label, tab_id=key) for key, label, _ in tabs],
                     id="alta-tabs", active_tab="cliente", className="solar-form-tabs"),
            *[html.Div(body, id="alta-paso-"+key, className="pt-3",
                       style={} if key=="cliente" else {"display":"none"}) for key, _, body in tabs]]


def nav_back(cid):
    return opener(
        "client", f"{cid}|back-modal", "← Volver a la ficha", "secondary", outline=True
    )


def client_modal(cid, tab="propiedad"):
    from services.mi_trabajo import TABS
    tab = tab if tab in TABS else "propiedad"
    c = cartera(cid, include_loss=False)
    if c.empty:
        raise ValueError("Cliente no encontrado.")
    r = c.iloc[0]
    actions = html.Div(
        [
            opener("edit", cid, "Editar ficha", outline=True),
            opener("note", cid, "＋ Agregar nota", "success", outline=True),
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
        className="client-executive-actions",
    )
    archivada = r.get("estado_cliente") == "Inactivo"
    if archivada:
        actions = html.P("Ficha archivada · Solo consulta. No participa en el monitoreo ni en nuevas gestiones.", className="muted")
    else:
        actions.children += [opener("add", cid, "Registrar nueva configuración", "success", outline=True),
                             opener("archivar-ficha", cid, "Archivar ficha", outline=True)]
    if not archivada:
        botones = list(actions.children)
        actions.children = [html.Div(botones[i:i+2], className="client-action-group") for i in range(0, len(botones), 2)]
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
        active_tab=tab,
        className="client-executive-tabs",
    )
    return [html.Div([
        html.Div(
            [
                html.Span(f"{cid} · {txt(r.get('comuna'))}", className="muted"),
                html.Span("Archivada", className="muted") if archivada else badge(r["nivel"]),
            ],
            className="client-executive-heading",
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
                client_tab(cid, tab, r=r),
                id={"type": "client-tab-content", "cid": cid},
                className="client-executive-content",
            )
        ),
    ], className="client-executive")]


def client_history(title, content):
    return html.Section([
        html.Div(html.H6(title), className="client-table-heading"),
        content,
    ], className="client-table-section client-history")


def client_status(value, kind):
    text = txt(value)
    key = text.casefold().strip()
    styles = {
        "visit": {"realizada": "done", "confirmada": "confirmed", "agendada": "confirmed", "pendiente de registrar resultado": "pending", "cancelada": "cancelled"},
        "contact": {"aceptada": "done", "sin respuesta": "pending"},
    }
    tone = styles.get(kind, {}).get(key, "neutral")
    return html.Span(text, className="client-history-status client-history-status-" + tone)


def client_tab(cid, tab, r=None):
    if tab in ("propiedad", "tecnica"):
        if r is None:
            c = cartera(cid, include_loss=False)
            if c.empty:
                raise ValueError("Cliente no encontrado.")
            r = c.iloc[0]
        iid = r["id_instalacion"]

        def info(label, value):
            return html.Div([
                html.Span(label, className="client-table-label"),
                html.Div(value, className="client-table-value"),
            ], className="client-table-field")

        def section(title, entries, columns=2, status=None, prefix=None):
            status_class = {"Al día": "done", "Próximo a vencer": "pending", "Vencido": "overdue"}.get(status, "neutral")
            return html.Section([
                html.Div([html.H6(title), html.Span(status, className="client-table-status client-table-status-" + status_class) if status is not None else None], className="client-table-heading"),
                prefix,
                html.Div([info(k, v) for k, v in entries], className=f"client-table-grid client-table-cols-{columns}"),
            ], className="client-table-section")

        if tab == "propiedad":
            perfil = {
                k: (ETIQUETAS[k], "Archivado" if k == "estado_cliente" and r.get(k) == "Inactivo" else txt(preferencia_visible(r.get(k)) if k == "disponibilidad_cliente" else r.get(k)))
                for k in ETIQUETAS if k not in ("calle", "numero_sintetico")
            }
            contacto = ["canal_preferido", "disponibilidad_cliente", "estado_cliente"]
            propiedad = ["tipo_propiedad", "pisos", "cubierta", "ubicacion_paneles"]
            preparacion = ["dificultad_acceso", "duracion_estimada_min", "equipamiento", "observaciones_acceso"]
            otros = [v for k, v in perfil.items() if k not in contacto + propiedad + preparacion]
            return [
                section("Identificación y contacto", [
                    ("Teléfono", txt(r.get("telefono"))),
                    ("Correo", txt(r.get("correo"))),
                    *[perfil[k] for k in contacto],
                ], prefix=html.Div(info("Dirección", link_direccion(
                    iid, direccion(r.get("calle"), r.get("numero_sintetico"), r.get("comuna")), "ficha"
                )), className="client-table-address")),
                html.Div([
                    section("Propiedad y montaje", [perfil[k] for k in propiedad], columns=1),
                    section("Preparación técnica", [perfil[k] for k in preparacion], columns=1),
                ], className="client-table-pair"),
                section("Otros datos", otros) if otros else None,
                html.Small("Dirección referencial · fuente calle: " + txt(r.get("fuente_calle")) + " · perfil: " + txt(r.get("perfil_origen")), className="muted d-block"),
                html.Small("Duración orientativa; equipamiento sujeto a evaluación de seguridad.", className="muted d-block"),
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
            ("Orientación", txt(r.get("orientacion"))),
            ("Inclinación", fmt(r.get("inclinacion_grados"), 0, "°")),
            ("Antigüedad", fmt(r.get("antiguedad_meses"), 1, " meses")),
            ("Fecha instalación", txt(r.get("fecha_instalacion"))),
            ("Última intervención", txt(r.get("ultima_mantencion"))),
            ("Última preventiva completa", txt(r.get("ultima_preventiva"), "Sin registro en esta ficha")),
            ("Próxima preventiva", txt(r.get("proxima_preventiva"))),
            ("Estado preventivo", txt(r.get("estado_preventivo"))),
            ("Correo", txt(r.get("correo"))),
            ("Teléfono", txt(r.get("telefono"))),
        ]
        if txt(r.get("base_preventiva_heredada"), "") and txt(r.get("ultima_preventiva"), "") == "":
            attrs.append(("Referencia preventiva heredada", txt(r.get("base_preventiva_heredada"))))
        return [
            html.Div([html.Span([html.Small(k + ": ", className="muted"), html.Strong(v)]) for k, v in attrs[:3]], className="client-table-identity"),
            section("Situación de mantenimiento", attrs[12:15] + attrs[18:], columns=3, status=attrs[15][1]),
            section("Especificaciones fotovoltaicas", [attrs[i] for i in (4, 5, 8, 9, 11, 10)], prefix=html.Div([info(*attrs[i]) for i in (6, 7, 3)], className="client-table-metrics")),
            html.Small("Datos de demostración. No identifican a los habitantes reales.", className="muted"),
        ]
    if tab == "monitoreo":
        c = get_client(cid)
        hist = read_filtered("monitoreo", installation=c["id_instalacion"])
        resumen_vivo = None
        if c.get("estado_cliente") != "Inactivo":
            from datetime import datetime
            from services.monitoreo_vivo import serie
            from services.generacion_energetica import reloj, ZONA, PASO
            datos, ultima_valida = serie(c["id_instalacion"])
            estado = "Sin muestras disponibles"
            if not datos.empty:
                muestra = datos.iloc[-1]
                if reloj().timestamp() - int(muestra.instante_utc) > 3 * PASO:
                    estado = "Telemetría no reciente · estado actual no verificable"
                else:
                    estado = str(muestra.estado_comunicacion)
            ultima = (datetime.fromtimestamp(int(ultima_valida), ZONA).strftime("%d/%m/%Y · %H:%M:%S")
                      if ultima_valida is not None else "Sin medición válida registrada en vivo")
            resumen_vivo = html.Div([
                html.Div([html.Strong("Comunicación · "), estado]),
                html.Small("Última medición observada: " + ultima, className="muted d-block"),
                html.Small("Estado al abrir esta pestaña. Telemetría emulada.", className="muted d-block"),
                opener("analisis-caso", f"{cid}|vivo-ficha|", "Consultar monitoreo en vivo", color="link"),
            ], className="solar-op-panel p-2 mb-3")
        if hist.empty:
            eventos = read_filtered("bitacora", client=cid)
            altas = eventos.loc[eventos.titulo.eq("Alta en Solar Manager"), "fecha"]
            from services.fechas import fecha_visible
            return [html.H6("Aún no hay jornadas completas de generación." if not altas.empty else "Sin historial energético diario."),
                    html.P("El análisis diario estará disponible cuando se consoliden jornadas completas. La falta de historial no implica ausencia de fallas." if c.get("estado_cliente") != "Inactivo" else "Esta ficha archivada no recibe nuevas mediciones.", className="muted"),
                    html.Small(f"Fecha de incorporación: {fecha_visible(altas.min())}.", className="muted d-block") if not altas.empty else None,
                    resumen_vivo]
        fig = energy_fig(c["id_instalacion"], data=hist)
        fig.update_layout(font=dict(family="Segoe UI, Arial, sans-serif", color="#536663", size=12),
                          margin=dict(l=18, r=16, t=12, b=65),
                          legend=dict(orientation="h", y=-0.22, yanchor="top", traceorder="normal"))
        fig.update_xaxes(gridcolor="#e0e8e4", automargin=True)
        fig.update_yaxes(gridcolor="#e0e8e4", automargin=True)
        for trace in fig.data:
            name = trace.name or ""
            if name == "Observada":
                trace.update(line=dict(color="#287475"), legendrank=10)
            elif name == "Esperada":
                trace.update(line=dict(color="#b98223"), legendrank=20)
            elif name.startswith("Umbral operativo"):
                trace.update(legendrank=30)
            elif name == "Día bajo el umbral":
                trace.update(legendrank=40)
            elif name.startswith("Sin dato observado"):
                trace.update(legendrank=50)
        return [
            resumen_vivo,
            html.H6("Rendimiento energético", className="client-monitor-title"),
            dcc.Graph(config={"displayModeBar": False}, figure=fig),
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
        from database import notas_manuales
        from components.comunes import commits_manuales
        with connection() as con:
            migrar_registro(con)
            notas=notas_manuales(con,cid=cid)
            detallados={r[0] for r in con.execute("SELECT mid FROM detalle_intervenciones WHERE cid=?",(cid,))}
        return client_history("Historial de mantenciones", (
            table(
                ["Fecha", "Tipo", "Diagnóstico", "Trabajos", "Detalle"],
                [
                    [
                        x.fecha,
                        x.tipo_mantenimiento,
                        commits_manuales([n for n in notas if n["mantenimiento"]==x.id_mantenimiento and n["campo"]=="Observación de intervención"]) or txt(x.diagnostico),
                        txt(x.trabajos_realizados),
                        opener("detalle-intervencion",x.id_mantenimiento,"Ver registro",outline=True) if x.id_mantenimiento in detallados else "—",
                    ]
                    for x in m.itertuples()
                ],
            )
            if len(m)
            else empty()
        ))
    if tab == "contactos":
        from services.fechas import fecha_evento
        from database import notas_manuales
        from components.comunes import commits_manuales
        with connection() as con:
            notas = notas_manuales(con,cid=cid)
        co = read_filtered("contactos", client=cid)
        eventos = read_filtered("bitacora", client=cid)
        gmail = eventos[(eventos.categoria=="Comunicación") & eventos.titulo.isin(["Correo enviado por Gmail","Respuesta Gmail","Correo de confirmación enviado","Correo de cancelación enviado","Recordatorio enviado","Correo de recordatorio enviado"])]
        filas=[]
        for x in co.itertuples():
            filas.append((str(x.fecha),str(getattr(x,"registrada",None) or ""),[fecha_evento(x.fecha,getattr(x,"registrada",None)),x.canal,txt(x.motivo),client_status(x.respuesta,"contact"),commits_manuales([n for n in notas if n["contacto"]==x.id_contacto]) or txt(x.nota)]))
        for x in gmail.itertuples():
            filas.append((str(x.fecha),str(getattr(x,"registrada",None) or ""),[fecha_evento(x.fecha,getattr(x,"registrada",None)),"Correo",x.titulo,"—",txt(evento_visible(x.categoria,x.titulo,x.detalle))]))
        filas.sort(key=lambda x:(x[0],x[1]),reverse=True)
        return client_history("Historial de comunicaciones",table(["Fecha", "Canal", "Motivo", "Respuesta", "Observación"],[x[2] for x in filas]) if filas else empty())
    if tab == "bitacora":
        from services.fechas import fecha_evento
        from database import notas_manuales
        from components.comunes import commits_manuales
        with connection() as con:
            notas = notas_manuales(con,cid=cid)
        with connection() as con:
            existe=con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='jornada_visitas'").fetchone()
            jornadas_historicas={str(v['id_visita']):(str(v['fecha'])[:10],v['jornada']) for v in con.execute("SELECT a.id_visita,a.fecha,j.jornada FROM agenda a JOIN jornada_visitas j ON j.vid=a.id_visita WHERE a.id_cliente=?",(cid,))} if existe else {}
        b = read_filtered("bitacora", client=cid).sort_values(
            ["fecha", "id_evento"], ascending=False
        )
        from services.clientes import CAMPOS_PERSONALES, leer_cambios_personales, TITULO_CAMBIOS_PERSONALES
        activo = get_client(cid).get("estado_cliente") != "Inactivo"
        def detalle_evento(x):
            cambios = leer_cambios_personales(x.detalle) if x.categoria == "Cliente" and x.titulo == TITULO_CAMBIOS_PERSONALES else {}
            if not cambios:
                detalle=x.detalle
                if x.categoria=='Agenda' and x.titulo=='Visita cancelada' and isinstance(detalle,str):
                    import re
                    m=re.fullmatch(r'(\d{4}-\d{2}-\d{2}) a las \d{2}:\d{2}\. Bloque liberado\.',detalle)
                    v=jornadas_historicas.get(str(x.id_origen))
                    if m and v and v[0]==m[1]:
                        from services.nomenclatura_jornadas import jornada_visible
                        detalle=f'{m[1]} · {jornada_visible(v[1])}. Capacidad de la jornada liberada.'
                valor=txt(evento_visible(x.categoria,x.titulo,detalle), "")
                return html.P(valor, className="mb-1") if valor else None
            return html.Div([
                table(["Campo", "Anterior", "Actualizado"], [[CAMPOS_PERSONALES[k][1], valor_personal_visible(k,v["antes"]) or "—", valor_personal_visible(k,v["despues"]) or "—"] for k, v in cambios.items()]),
                opener("edit-recover", f"{cid}|{x.id_evento}", "Recuperar información anterior", color="link", className="solar-restore-link") if activo else None,
            ])
        history = (
            html.Div(
                [
                    html.Div(
                        [
                            html.Div([
                                html.Small(fecha_evento(x.fecha,getattr(x,"registrada",None)), className="muted"),
                                html.Span(x.categoria, className="client-event-category"),
                                html.Small(f"Referencia: {x.id_origen}", className="muted client-event-reference") if txt(x.id_origen, "") else None,
                            ], className="client-event-meta"),
                            html.H6(x.titulo, className="mt-1 mb-1"),
                            detalle_evento(x),
                            commits_manuales([n for n in notas if n["evento"]==x.id_evento]),
                        ],
                        className="timeline-event client-event",
                        **{"data-event-category": str(x.categoria).casefold()},
                    )
                    for x in b.itertuples()
                ],
                className="timeline",
            )
            if len(b)
            else empty()
        )
        return client_history(f"Historial de actividad · {len(b)} registros", history)
    if tab == "visitas":
        ag = read_filtered("agenda", client=cid).sort_values(
            ["fecha", "hora"], ascending=False
        )
        visits = (
            table(
                ["Fecha", "Ventana / hora anterior", "Estado", "Motivo"],
                [[x.fecha, etiqueta_visita(x.id_visita, x.hora, x.fecha), client_status(x.estado, "visit"), x.motivo] for x in ag.itertuples()],
            )
            if len(ag)
            else empty()
        )
        return client_history("Historial de visitas", visits)
    if tab == "alertas":
        a = alert_view(cid)
        if get_client(cid).get("estado_cliente") == "Inactivo":
            return client_history("Historial de alertas", table(["Tipo", "Prioridad", "Estado al cierre", "Gestión histórica"], [[x.tipo_alerta, x.prioridad, x.estado, x.gestion] for x in a.itertuples()]) if len(a) else empty("Sin antecedentes de alertas."))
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
        return client_history("Alertas de la instalación", alerts)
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
    if context and context.get('kind') == 'home-resultados':
        from components.inicio import resultados_pendientes
        return resultados_pendientes()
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
        return get_client(first)["nombre_completo"], client_modal(first, context.get("client_tab", "propiedad"))
    if kind == "registrar-instalacion":
        with connection() as con:
            clientes = con.execute("SELECT id_cliente,nombre_completo,id_instalacion,comuna FROM clientes WHERE COALESCE(estado_cliente,'Activo')<>'Inactivo' ORDER BY nombre_completo").fetchall()
        return "Registrar instalación", [
            html.P("Selecciona el tipo de registro que deseas realizar.", className="muted"),
            html.Div([
                html.Section([html.H6("Nuevo cliente", className="solar-choice-title"),
                    html.P("Registrar un cliente que todavía no dispone de una ficha en Solar Manager."),
                    opener("add", "new", "Nuevo cliente", "success")], className="solar-choice"),
                html.Section([html.H6("Cliente existente", className="solar-choice-title"),
                    html.P("Ampliación, reemplazo o cambio de domicilio."),
                    field("alta-origen", "Buscar ficha activa", options=[opcion_cliente(f"{c['nombre_completo']} · {c['id_cliente']} · {c['id_instalacion']} · {c['comuna']}", c["id_cliente"]) for c in clientes], searchable=True),
                    action("cargar-ficha", "origen", "Cargar datos de la ficha", "success", outline=True)], className="solar-choice"),
            ], className="solar-choice-grid"),
            html.P("Utiliza esta opción para ampliación, reemplazo o cambio de domicilio. Se archivará la ficha anterior solo al confirmar el nuevo registro.", className="muted solar-form-info")]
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
            *[aviso_operativo(a, "error") for a in avisos],
            field("archivo-motivo", "Motivo del archivo", typ="textarea", rows=2),
            field("archivo-confirmar", "Confirmar archivo", "No", options=options(["No", "Sí"]), searchable=False),
            action("archivar-ficha", first, "Confirmar archivo", "danger", disabled=bool(avisos))]
    if kind in ("edit", "edit-confirm"):
        from services.clientes import CAMPOS_PERSONALES, valores_personales, cambios_personales
        c = get_client(first)
        if c.get("estado_cliente") == "Inactivo":
            raise ValueError("La ficha está archivada y es de consulta.")
        base = context.get("edit_base", valores_personales(c))
        datos = context.get("edit_values", base)
        cambios = cambios_personales(base, datos, validar=False)
        if kind == "edit-confirm":
            return "Confirmar cambios", [
                html.P(f"{first} · {base['name']}"),
                table(["Campo", "Información actual", "Nueva información"],
                      [[CAMPOS_PERSONALES[k][1], valor_personal_visible(k,v["antes"]) or "—", valor_personal_visible(k,v["despues"]) or "—"] for k, v in cambios.items()]),
                html.P("Solo se modificarán los campos indicados. Los valores anteriores quedarán en la bitácora.", className="muted"),
                action("edit-confirm", first, "Confirmar cambios", "success", disabled=not cambios),
            ]
        campos = []
        for k, (col, label) in CAMPOS_PERSONALES.items():
            extra = {"options": opciones_preferencias(OPCIONES[col]) if col == "disponibilidad_cliente" else options(OPCIONES[col]), "searchable": False} if col in OPCIONES else {}
            campos.append(html.Div([
                field(k, label, datos[k] or None, **extra),
                action("edit-restaurar", f"{first}|{k}", "Restaurar", "link", className="solar-restore-link", style={} if k in cambios else {"display":"none"}),
            ], className="solar-edit-field"))
        return "Editar ficha del cliente", [
            html.P(f"{first} · {base['name']}", className="muted"),
            html.Div([html.H6("Datos personales"), html.Div(campos[:3], className="solar-edit-grid"),
                      html.H6("Preferencias de atención"), html.Div(campos[3:], className="solar-form-grid")]),
            html.Small("Solo datos personales y preferencias de contacto. Para cambios de propiedad o equipamiento, registra una nueva configuración.", className="muted d-block mb-3"),
            html.Div([
                action("edit-restaurar", f"{first}|todos", "Restaurar datos originales", "link", style={} if cambios else {"display":"none"}),
                action("edit-review", first, "Guardar cambios", "success", disabled=not cambios),
            ], className="d-flex flex-wrap justify-content-between gap-2"),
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
        if kind == "evidencia-alerta":
            from services.fechas import fecha_visible
            energetica = r.origen == "Monitoreo energético"
            sin_comunicacion = energetica and r.tipo_alerta == "Sin comunicación"
            contenido = [
                html.Div([
                    html.Div([html.H5(r.tipo_alerta, className="solar-evidence-title"),
                              html.Div([link_cliente(cid, r.nombre_completo, "modal-alert"),
                                        f" · Detección: {fecha_visible(r.fecha_deteccion)}"],
                                       className="muted")]),
                    badge(r.prioridad),
                ], className="solar-evidence-head"),
                html.Div(txt(r.descripcion), className="solar-evidence-fact"),
            ]
            if sin_comunicacion:
                contenido.extend([
                    html.H6("Disponibilidad de mediciones", className="solar-evidence-label"),
                    dcc.Graph(figure=disponibilidad_evidencia_fig(r.id_instalacion, start=r.fecha_inicio),
                              config={"displayModeBar": False, "responsive": True}),
                    html.P("Cada marca corresponde a un registro diario. Sin medición observada no se puede verificar la generación efectiva; no significa generación cero.",
                           className="solar-evidence-warning"),
                ])
            elif energetica:
                contenido.append(dcc.Graph(figure=evidencia_energia_fig(r.id_instalacion, start=r.fecha_inicio),
                    config={"displayModeBar": False, "responsive": True},
                    responsive=True, className="solar-evidence-graph"))
            contenido.extend([
                html.Div([html.H6("Acción recomendada", className="solar-evidence-label"),
                          html.Div(recomendacion(r.tipo_alerta))], className="solar-evidence-advice"),
                html.P(f"Detección: {r.estado}. La gestión manual no altera la señal energética histórica.",
                       className="muted solar-evidence-note"),
            ])
            variante = "disponibilidad" if sin_comunicacion else ("energia" if energetica else "fecha")
            return "Evidencia técnica", html.Div(contenido, className="solar-evidence solar-evidence-" + variante)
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
                    f" · {d} · {etiqueta_visita(first,r.hora,d)} · {r.duracion_min} min",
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
                aviso_operativo("La visita quedará en el historial como cancelada. Se liberará su capacidad."),
                field("cancel-nota", "Motivo de cancelación (obligatorio)", typ="textarea", rows=2)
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
            mensaje = aviso_operativo(str(exc))
            return ([], None, oculto, nuevo, mensaje, no_update, no_update,
                    no_update, no_update, referencia, "")
        if not resultados:
            mensaje = aviso_operativo("Sin coincidencias de dirección en la comuna. Revisa la escritura o ingresa las coordenadas manualmente.")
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
            texto, clase = ('Número coincidente en la cartografía. Comprueba el punto antes de guardar.' if 'número coincidente' in fuente else f'Fuente de ubicación: {fuente}. Comprueba el punto antes de guardar.'), 'text-success'
        elif meta and not seleccion_corresponde_direccion(f):
            texto, clase = 'Dirección modificada. Verifica el punto y conserva las coordenadas si corresponde.', 'text-warning'
        elif meta:
            texto, clase = 'Coordenadas de registro manual. Verifica el punto antes de guardar.', 'muted'
        else:
            texto, clase = 'Coordenadas ingresadas manualmente.', 'muted'
        url = f'https://www.openstreetmap.org/?mlat={a:.8f}&mlon={b:.8f}#map=18/{a:.8f}/{b:.8f}'
        pendiente = bool(meta) and not seleccion_corresponde_direccion(f)
        return [aviso_operativo(texto) if clase == "text-warning" else html.Span(texto, className=clase), ' · ',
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

    @app.callback(Output("alta-fecha-visible", "children"), Input({"type":"date-field", "name":"install-date"}, "date"))
    def fecha_alta(valor):
        from services.fechas import fecha_visible
        return fecha_visible(valor)


    @app.callback(
        Output("draft-text", "children"),
        Input({"type": "date-field", "name": "contact-date"}, "date"),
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
        Output({"type":"action", "kind":"edit-review", "key":ALL}, "disabled"),
        Output({"type":"action", "kind":"edit-restaurar", "key":ALL}, "style"),
        Input({"type":"field", "name":ALL}, "value"),
        State({"type":"field", "name":ALL}, "id"),
        State({"type":"action", "kind":"edit-review", "key":ALL}, "id"),
        State({"type":"action", "kind":"edit-restaurar", "key":ALL}, "id"),
        State("modal-context", "data"),
    )
    def controles_edicion(values, ids, reviews, restores, context):
        from services.clientes import cambios_personales
        if not context or context.get("kind") != "edit" or not context.get("edit_base"):
            return [True for _ in reviews], [{"display":"none"} for _ in restores]
        cambios = cambios_personales(context["edit_base"], {k["name"]:v for k,v in zip(ids,values)}, validar=False)
        return [not cambios for _ in reviews], [
            {} if (r["key"].split("|")[-1] in cambios or (r["key"].endswith("|todos") and cambios)) else {"display":"none"}
            for r in restores]

    @app.callback(
        Output({"type":"action","kind":"cancel","key":ALL},"disabled"),
        Input({"type":"field","name":ALL},"value"),
        State({"type":"field","name":ALL},"id"),
        State({"type":"action","kind":"cancel","key":ALL},"id"),
        prevent_initial_call=True,
    )
    def habilitar_cancelacion(valores, ids, botones):
        nota=next((v for k,v in zip(ids,valores) if k["name"]=="cancel-nota"),None)
        return [not bool(str(nota or '').strip()) for _ in botones]

    @app.callback(
        Output("detail-modal", "is_open"),
        Output("modal-title", "children"),
        Output("modal-body", "children"),
        Output("close-modal", "children"),
        Input("modal-context", "data"),
        Input("revision", "data"),
    )
    def show_modal(context, revision):
        if not context:
            return False, "", [], "Cerrar"
        import json
        volver = "← Volver a editar" if context.get("kind") == "edit-confirm" else ("← Volver" if context.get("parent") else "Cerrar")
        try:
            t, b = render_modal_content(context)
        except (ValueError, KeyError, IndexError) as exc:
            t, b = "Aviso", aviso_operativo(str(exc), "error")
        # Identidad estable: las actualizaciones de campos no cambian la vista.
        vista = json.dumps(context, sort_keys=True, ensure_ascii=False)
        borrador = context.get("kind") in ("edit", "edit-confirm") and context.get("edit_values") != context.get("edit_base")
        return True, t, html.Div(b, **{"data-solar-modal-view": vista,
                                     "data-solar-modal-revision": str(revision or 0),
                                     "data-solar-modal-dirty": "1" if borrador else "0",
                                     "data-solar-modal-kind": context.get("kind", "")}), volver

    @app.callback(
        Output("modal-context", "data"),
        Output("revision", "data"),
        Output("modal-feedback", "children"),
        Input({"type": "open-modal", "kind": ALL, "key": ALL}, "n_clicks"),
        Input({"type": "action", "kind": ALL, "key": ALL}, "n_clicks"),
        Input("close-modal", "n_clicks"),
        Input({"type": "client-graph", "scope": ALL}, "clickData"),
        Input("close-modal-all", "n_clicks"),
        State({"type": "field", "name": ALL}, "id"),
        State({"type": "field", "name": ALL}, "value"),
        State({"type": "date-field", "name": ALL}, "id"),
        State({"type": "date-field", "name": ALL}, "date"),
        State("modal-context", "data"),
        State("revision", "data"),
        State({"type": "client-tabs", "cid": ALL}, "id"),
        State({"type": "client-tabs", "cid": ALL}, "active_tab"),
        prevent_initial_call=True,
    )
    def modal_actions(
        open_clicks,
        action_clicks,
        close_clicks,
        graph_clicks,
        close_all_clicks,
        field_ids,
        field_values,
        date_ids,
        date_values,
        context,
        rev,
        client_tab_ids,
        client_tab_values,
    ):
        trigger = ctx.triggered_id
        if context and context.get("kind") == "client":
            from services.mi_trabajo import TABS
            cid = context["key"].split("|")[0]
            tab = next((v for ident,v in zip(client_tab_ids or [],client_tab_values or [])
                        if ident.get("cid")==cid and v in TABS),None)
            if tab:
                context = {**context,"client_tab":tab}
        if trigger == "close-modal-all":
            return (None, no_update, "") if close_all_clicks else (no_update,) * 3
        if trigger == "close-modal":
            return ((context or {}).get("parent"), no_update, "") if close_clicks else (no_update,) * 3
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
            if kind in ("edit", "edit-recover"):
                from services.clientes import valores_personales, recuperar_personal
                try:
                    with connection() as con:
                        c = get_client(first, con)
                        if c.get("estado_cliente") == "Inactivo":
                            raise ValueError("La ficha está archivada y es de consulta.")
                        base = valores_personales(c)
                        base, datos = recuperar_personal(con, first, parts[1]) if kind == "edit-recover" else (base, base.copy())
                    return {"kind":"edit", "key":first, "parent":context, "edit_base":base, "edit_values":datos}, no_update, ""
                except (ValueError, IndexError) as exc:
                    return no_update, no_update, aviso_operativo(str(exc), "error")
            if kind == "schedule" and first != "day":
                from services.capacidad_jornadas import esquema, visitas_vigentes
                with connection() as con:
                    esquema(con)
                    pending=con.execute("SELECT id FROM jornada_solicitudes WHERE cid=? AND estado='Pendiente' ORDER BY id DESC LIMIT 1",(first,)).fetchone()
                    visitas=visitas_vigentes(con,first)
                if pending:
                    kind,key="respuesta-jornada",str(pending[0])
                elif len(visitas)==1:
                    kind,key="visita-detalle",str(visitas[0]['id_visita'])
            if kind == "client" and len(parts) == 3 and parts[1] == "mi-trabajo":
                from services.mi_trabajo import TABS
                return {"kind":"client","key":first,"client_tab":parts[2] if parts[2] in TABS else "propiedad","parent":context}, no_update, ""
            ancestor = context
            while ancestor:
                if ancestor.get('kind') == kind and ancestor.get('key') == key:
                    return ancestor, no_update, ""
                ancestor = ancestor.get('parent')
            return {"kind": kind, "key": key, "parent": context}, no_update, ""
        f = {x["name"]: v for x, v in zip(field_ids, field_values)}
        f.update({x["name"]: v for x, v in zip(date_ids, date_values)})

        def next_context(k, v):
            return {"kind": k, "key": str(v)}

        try:
            if kind in ("edit-review", "edit-restaurar"):
                from services.clientes import cambios_personales, CAMPOS_PERSONALES
                if not context or context.get("kind") != "edit" or context.get("key") != first:
                    raise ValueError("Vuelve a abrir la ficha antes de editar.")
                base = context["edit_base"]
                datos = {k: str(f.get(k, base[k]) or "").strip() for k in CAMPOS_PERSONALES}
                if kind == "edit-restaurar":
                    campo = parts[1]
                    if campo == "todos":
                        datos = base.copy()
                    elif campo in CAMPOS_PERSONALES:
                        datos[campo] = base[campo]
                    else:
                        raise ValueError("Campo desconocido.")
                    return {**context, "edit_values": datos, "edit_reset":context.get("edit_reset", 0)+1}, no_update, ""
                cambios = cambios_personales(base, datos)
                if not cambios:
                    raise ValueError("No hay cambios para guardar.")
                borrador = {**context, "edit_values":datos}
                return {"kind":"edit-confirm", "key":first, "edit_base":base, "edit_values":datos, "parent":borrador}, no_update, ""
            if kind == "cargar-ficha":
                cid = f.get("alta-origen")
                if not cid:
                    raise ValueError("Selecciona una ficha activa.")
                from services.clientes import ficha_para_alta
                ficha_para_alta(cid)
                return {"kind":"add", "key":cid, "parent":context}, no_update, ""
            if kind == 'cambiar-canal':
                sid, canal = key.split('|',1)
                if not context or context.get('kind')!='respuesta-jornada' or str(context.get('key')).split('|')[0]!=sid or canal not in ('Correo','Teléfono','WhatsApp'):
                    raise ValueError('Canal inválido para esta gestión.')
                return {**context,'canal_visual':canal}, no_update, ""
            if kind=='enviar-gmail':
                from services.gmail_operativo import enviar
                enviar(int(key),f.get('com-destino'))
                return context,(rev or 0)+1,dbc.Alert('Correo enviado por Gmail. La solicitud queda pendiente de respuesta.',color='success')
            if kind=='enviar-confirmacion-visita':
                from services.gmail_operativo import conectado
                from services.confirmacion_visitas import encolar_confirmacion_manual
                if not conectado(): raise ValueError('Gmail no conectado.')
                vid,sid,esperado=key.split('|',2)
                if not context or context.get('kind')!='confirmacion-visita' or context.get('key')!=vid:
                    raise ValueError('Vuelve a abrir el formulario de confirmación.')
                with connection() as con:
                    con.execute('BEGIN IMMEDIATE')
                    if not encolar_confirmacion_manual(con,vid,sid,f.get('confirmacion-destino'),esperado):
                        raise ValueError('No se pudo preparar la confirmación.')
                return context.get('parent') or {'kind':'visita-detalle','key':vid}, (rev or 0)+1, dbc.Alert('Confirmación en cola de Gmail. Consulta su estado en Detalle de visita.',color='success')
            with connection() as con:
                # Serializa escrituras y validación de horarios.
                con.execute("BEGIN IMMEDIATE")
                newcontext = no_update
                message = "Cambios guardados."
                if kind == 'simular-conectividad' and (not context or context.get('kind')!='resultado-solicitud' or str(context.get('key')).split('|')[0]!=str(key)):
                    raise ValueError('Vuelve a abrir el resultado de esta gestión.')
                if kind in ("simular-conectividad", "crear-jornada", "crear-remota", "registrar-envio", "resolver-jornada", "guardar-jornada", "restablecer-jornada", "guardar-bloqueo", "editar-solicitud", "cancelar-solicitud", "ampliar-visita"):
                    newcontext, message = accion_jornada(con, kind, key, f)
                elif kind == "add":
                    from services.clientes import reemplazar_ficha
                    cid = add_client(con, f) if first == "new" else reemplazar_ficha(con, first, f)
                    newcontext = next_context("client", cid)
                    message = f"Cliente {cid} creado correctamente." if first == "new" else f"Nueva ficha {cid} registrada; {first} archivada. Historial conservado."
                elif kind == "edit-confirm":
                    from services.clientes import editar_personal
                    if not context or context.get("kind") != "edit-confirm" or context.get("key") != first:
                        raise ValueError("Revisa y confirma los cambios antes de guardar.")
                    editar_personal(con, first, context["edit_values"], base_esperada=context["edit_base"])
                    newcontext = next_context("client", first)
                    message = "Datos personales actualizados. Valores anteriores conservados en la bitácora."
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
                        "", manuales=[("Nota técnica",f.get("note")),("Título de nota", f.get("note-title") if f.get("note-title") != "Observación técnica" else None)],
                    )
                    newcontext = next_context("client", first)
                    message = "Nota agregada a la bitácora."
                elif kind == "maintenance":
                    from services.registro_intervenciones import registrar_intervencion
                    mid=registrar_intervencion(con,first,parts[1] if len(parts)>1 else None,f)
                    newcontext=next_context('detalle-intervencion',mid)
                    message=f"Intervención {mid} registrada. El historial y los estados se actualizaron; la recuperación energética requiere evidencia."
                elif kind == "alert":
                    anterior=con.execute("SELECT nota FROM gestion_alertas WHERE id_alerta=?",(first,)).fetchone()
                    nueva=f.get("note")
                    manual=bool(nueva and (not anterior or str(nueva).strip()!=str(anterior[0] or "").strip()))
                    cid = guardar_decision(con, first, f.get("alert-status"), nueva, manual=manual, conservar_nota=not manual)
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
                        manuales=[("Nota de visita",f.get("note")),("Motivo de visita",f.get("schedule-motive") if f.get("schedule-motive") != "Visita técnica" else None)],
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
                        con, first, kind, f.get("schedule-date"), f.get("schedule-time"), nota=f.get("cancel-nota")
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
                        else "Visita cancelada. Capacidad de la jornada liberada."
                    )
                else:
                    raise ValueError("Acción desconocida.")
            if isinstance(newcontext, dict):
                # Los pasos de una gestión reemplazan el paso anterior, no apilan formularios obsoletos.
                parent=(context or {}).get('parent')
                if kind == "edit-confirm" and parent:
                    # Volver a la ficha original sin apilar la edición ni la confirmación.
                    parent = parent.get("parent")
                    if parent and parent.get("kind") == "client" and parent.get("key") == first:
                        parent = parent.get("parent")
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
                aviso_operativo(str(exc), "error"),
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
