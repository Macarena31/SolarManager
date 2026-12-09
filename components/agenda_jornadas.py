from services.nomenclatura_jornadas import jornada_visible, preferencia_visible, opciones_jornadas, respuesta_visible
from services.capacidad_jornadas import etiqueta_visita, opciones_fecha
from dash import html, dcc, Input, Output, ALL, no_update
import dash_bootstrap_components as dbc
from database import connection, get_client, notas_manuales, contactos_solicitud
from components.comunes import commits_manuales
from services.fechas import hoy, to_date, fecha_visible
from services.capacidad_jornadas import (
    esquema,
    capacidad,
    ventana,
    VENTANAS,
    duracion_cliente,
    solicitar,
    responder,
    minutes,
    jornada_hora,
    configuracion_semanal, guardar_configuracion_semanal,
)
from components.comunes import (
    field,
    options,
    opener,
    action,
    aviso_operativo,
    panel,
    table,
    empty,
    link_cliente,
)
from datetime import timedelta
from services.capacidad_jornadas import sugerir_jornada, jornadas_preferidas
from services.feriados_chile import nombre_feriado, feriados_anio
from components.preferencias_propuesta import bloque_preferencias
from services.gestion_comunicaciones import (
    iniciar,
    resolver,
    es_remota,
    mensaje,
    casos_validos,
    enlace_contacto,
    registrar_envio,
    preparar_esquema,
    solicitud_pendiente,
    editar_solicitud,
    cancelar_solicitud,
    ampliar_visita,
)

from components.calendario import page_calendar
from components.comunes import title


def opciones_hora_semanal(jornada):
    """Prioriza cuartos de hora y conserva cada minuto para búsquedas exactas."""
    rango = range(0, 781) if jornada == "Mañana" else range(840, 1440)
    orden = sorted(rango, key=lambda minuto: (minuto % 15 != 0, minuto))
    return options(f"{minuto // 60:02d}:{minuto % 60:02d}" for minuto in orden)


def jornada_habilitada_formulario(valor):
    # El checklist conserva la familia de IDs usada para guardar campos.
    return valor == "Sí" or (isinstance(valor, (list, tuple)) and "Sí" in valor)


def campo_excepcion():
    return html.Details([html.Summary("Autorizar excepción manual"),
        html.Small("Solo para preferencias, fines de semana, feriados o jornadas bloqueadas. No elimina límites de capacidad ni permite jornadas iniciadas.",className="muted"),
        field("j-excepcion", "Justificación obligatoria si la jornada es incompatible", typ="textarea", rows=2)],className="solar-contact-details")


def jf(name="jornada", value="Mañana", fecha=None):
    if fecha is None:
        opts = opciones_jornadas(VENTANAS)
    else:
        with connection() as con:
            opts = opciones_fecha(con, fecha)
    return field(
        name,
        "Jornada propuesta",
        value,
        options=opts,
        searchable=False,
    )


def datos_contacto(c, contexto):
    return html.Div(
        [
            html.H5(link_cliente(c["id_cliente"], c["nombre_completo"], contexto)),
            html.Div(
                [
                    html.Strong("Teléfono: "),
                    str(c.get("telefono") or "Sin teléfono registrado"),
                ]
            ),
            html.Div(
                [
                    html.Strong("Correo de ficha: "),
                    str(c.get("correo") or "Sin correo registrado"),
                ]
            ),
            html.Div(
                [
                    html.Strong("Disponibilidad habitual: "),
                    preferencia_visible(c.get("disponibilidad_cliente") or "A coordinar"),
                ]
            ),
            html.Div(
                [
                    html.Strong("Canal preferido: "),
                    str(c.get("canal_preferido") or "Sin preferencia registrada"),
                ]
            ),
            html.Small(
                "Datos de ficha del escenario sintético. Para pruebas reales, utiliza únicamente contactos autorizados.",
                className="muted",
            ),
        ],
        className="mb-3",
    )


def etiquetas_bloqueos(d, bloqueos):
    jornadas = bloqueos.get(str(d), set())
    if not jornadas:
        return []
    texto = (
        "Día bloqueado"
        if jornadas == set(VENTANAS)
        else "Bloqueado: " + " / ".join(jornada_visible(j) for j in VENTANAS if j in jornadas)
    )
    return [html.Div(texto, className="day-blocked", title=texto)]


def mapa_bloqueos():
    with connection() as con:
        esquema(con)
        rows = con.execute("SELECT fecha, jornada FROM jornada_bloqueos").fetchall()
    result = {}
    for row in rows:
        result.setdefault(row["fecha"], set()).add(row["jornada"])
    return result


def cambiar_bloqueo(con, fecha, jornada, operacion):
    d = to_date(fecha)
    if d is None:
        raise ValueError("Selecciona una fecha.")
    jornadas = list(VENTANAS) if jornada == "Día completo" else [jornada]
    if any(j not in VENTANAS for j in jornadas):
        raise ValueError("Jornada inválida.")
    if operacion in ("Habilitar feriado", "Restablecer feriado"):
        if not nombre_feriado(d):
            raise ValueError("La fecha no corresponde a un feriado nacional del calendario cargado.")
        if d < hoy():
            raise ValueError("No se puede cambiar la disponibilidad de una fecha pasada.")
        if operacion == "Restablecer feriado":
            for j in jornadas:
                if capacidad(con, d, j)["n"]:
                    raise ValueError(f"Hay visitas comprometidas en {jornada_visible(j)}. Reagéndalas primero.")
            con.executemany(
                "DELETE FROM jornada_feriados_habilitados WHERE fecha=? AND jornada=?",
                [(str(d), j) for j in jornadas],
            )
        else:
            for j in jornadas:
                if not ventana(con, d, j)[0]:
                    raise ValueError(f"{jornada_visible(j)} está fuera de la disponibilidad semanal. Configura primero esa jornada.")
                if con.execute("SELECT 1 FROM jornada_bloqueos WHERE fecha=? AND jornada=?", (str(d), j)).fetchone():
                    raise ValueError(f"{jornada_visible(j)} tiene un bloqueo particular. Desbloquéalo primero.")
            con.executemany(
                "INSERT OR IGNORE INTO jornada_feriados_habilitados VALUES (?,?)",
                [(str(d), j) for j in jornadas],
            )
        return
    if operacion == "Bloquear":
        # Validar todas las jornadas antes de escribir cualquier bloqueo.
        for j in jornadas:
            if capacidad(con, d, j)["n"]:
                raise ValueError(
                    f"Hay visitas comprometidas en {jornada_visible(j)}. Reagéndalas primero."
                )
        con.executemany(
            "INSERT OR IGNORE INTO jornada_bloqueos VALUES (?,?)",
            [(str(d), j) for j in jornadas],
        )
    elif operacion == "Desbloquear":
        con.executemany(
            "DELETE FROM jornada_bloqueos WHERE fecha=? AND jornada=?",
            [(str(d), j) for j in jornadas],
        )
    else:
        raise ValueError("Acción inválida.")


def menu_solicitud(sid, contexto=None):
    """Mismas acciones en el listado y el modal, con IDs distintos."""
    key = str(sid) if contexto is None else f"{sid}|{contexto}"
    return dbc.DropdownMenu(
        [
            dbc.DropdownMenuItem(
                "Editar solicitud" if contexto else "Editar",
                id={"type": "open-modal", "kind": "editar-solicitud", "key": key},
                n_clicks=0,
            ),
            dbc.DropdownMenuItem(
                "Cancelar solicitud" if contexto else "Cancelar",
                id={"type": "open-modal", "kind": "cancelar-solicitud", "key": key},
                n_clicks=0, className="solicitud-menu-cancelar",
            ),
        ],
        label=html.Span([html.Span("⋮", **{"aria-hidden": "true"}),
                         html.Span("Más acciones", className="visually-hidden")]),
        caret=False, color="link", size="sm", align_end=True,
        className="solicitud-menu", toggle_class_name="solicitud-menu-toggle",
    )


def acciones_solicitud(r):
    if r["estado"] != "Pendiente":
        return opener("resultado-solicitud", r["id"], "Ver gestión", color="success", outline=True)
    return html.Div(
        [opener("respuesta-jornada", r["id"], "Gestionar contacto", color="link"),
         menu_solicitud(r["id"])],
        className="solicitud-acciones-compactas",
    )


def _estado_solicitud_visible(estado):
    """Resultado histórico, sin énfasis cromático."""
    return html.Span(estado, className="prisma-estado-solicitud")


def _visita_vinculada_visible(con, r, momento):
    """Estado de la visita real, sin convertir una propuesta antigua en cita vigente."""
    from services.tiempo_agenda import estado_visita

    def etiqueta(texto, clase="neutro", detalle=None):
        return html.Div([
            html.Span(texto, className=f"prisma-visita-estado prisma-visita-{clase}"),
            html.Div(detalle, className="prisma-visita-detalle") if detalle else None,
        ], className="prisma-visita-vinculada")

    if r["jornada"] == "Remota":
        return etiqueta("Sin visita")
    if not r["visita"]:
        if r["estado"] == "Pendiente":
            return etiqueta("Por confirmar", "pendiente",
                            "Reprogramación propuesta" if r["anterior"] else None)
        return etiqueta("Sin visita")
    if not r["v_id"]:
        return etiqueta("No disponible", detalle=r["visita"])

    v = {"id_visita": r["v_id"], "estado": r["v_estado"], "fecha": r["v_fecha"],
         "hora": r["v_hora"], "duracion_min": r["v_duracion"]}
    actual = estado_visita(con, v, momento=momento)
    clase = {"Confirmada": "confirmada", "Agendada": "confirmada",
             "Realizada": "realizada", "Cancelada": "cancelada",
             "Pendiente de registrar resultado": "pendiente"}.get(actual, "neutro")
    jornada_actual = r["v_jornada"] or jornada_hora(v["hora"])
    distinta = (to_date(r["fecha"]) != to_date(v["fecha"]) or r["jornada"] != jornada_actual)
    destino = f"{fecha_visible(v['fecha'])} · {jornada_visible(jornada_actual)}"
    if distinta:
        if actual in ("Confirmada", "Agendada"):
            return etiqueta("Reprogramada", "confirmada", f"{actual} · {destino}")
        return etiqueta(actual, clase, f"Fecha reprogramada: {destino}")
    if r["v_ultima_solicitud"] is not None and r["id"] != r["v_ultima_solicitud"]:
        return etiqueta(actual, clase, "Solicitud anterior")
    return etiqueta(actual, clase)


def _motivo_solicitud_visible(motivo, jornada):
    """Misma semántica cromática que Recomendaciones; sin inferir fallas."""
    tipos = {parte.strip() for parte in str(motivo or "").split("/")}
    if jornada == "Remota" or "Verificación de conectividad" in tipos:
        clase = "remota"
    elif "Interrupción de generación" in tipos:
        clase = "urgente"
    elif "Bajo rendimiento" in tipos:
        clase = "perdida"
    elif "Sin comunicación" in tipos:
        clase = "remota"
    elif tipos & {"Mantención vencida", "Mantención próxima"}:
        clase = "preventiva"
    else:
        clase = "general"
    return html.Span(motivo, className=f"prisma-motivo-solicitud prisma-tipo-{clase}")


def solicitudes(historico=False):
    with connection() as con:
        preparar_esquema(con)
        from database import esquema_notas
        from services.gmail_operativo import esquema_gmail
        esquema_notas(con); esquema_gmail(con)
        rows = con.execute(
            """SELECT s.*,c.nombre_completo,
                COALESCE((SELECT co.canal FROM contactos co WHERE co.sid=s.id ORDER BY co.registrada DESC,co.id_contacto DESC LIMIT 1),
                         (SELECT 'Correo' FROM gmail_envios e WHERE e.sid=s.id AND e.estado='Enviado' ORDER BY e.creada_utc DESC LIMIT 1), s.canal) AS canal_visible
                , a.id_visita AS v_id, a.estado AS v_estado, a.fecha AS v_fecha,
                a.hora AS v_hora, a.duracion_min AS v_duracion, jv.jornada AS v_jornada,
                (SELECT MAX(sa.id) FROM jornada_solicitudes sa
                 WHERE sa.visita=s.visita AND sa.estado='Aceptada') AS v_ultima_solicitud
                FROM jornada_solicitudes s JOIN clientes c ON c.id_cliente=s.cid
                LEFT JOIN agenda a ON a.id_visita=s.visita AND a.id_cliente=s.cid
                LEFT JOIN jornada_visitas jv ON jv.vid=a.id_visita
                ORDER BY s.id DESC"""
        ).fetchall()
        # El listado de solicitudes no contiene necesariamente las visitas del
        # escenario anterior al flujo de comunicaciones. No fabricar solicitudes.
        realizadas = [r for r in rows if r["v_estado"] == "Realizada"
                      and r["estado"] != "Pendiente"]
        ids_historicos = {r["id"] for r in realizadas}
        rows = realizadas if historico else [r for r in rows if r["id"] not in ids_historicos]
        from services.tiempo_agenda import ahora
        momento = ahora()
        visitas_visibles = {r["id"]: _visita_vinculada_visible(con, r, momento) for r in rows}
        anteriores = con.execute(
            """SELECT a.id_visita,a.id_cliente,a.fecha,a.hora,a.motivo,
                      c.nombre_completo,jv.jornada
               FROM agenda a JOIN clientes c ON c.id_cliente=a.id_cliente
               LEFT JOIN jornada_visitas jv ON jv.vid=a.id_visita
               WHERE a.estado='Realizada' AND NOT EXISTS (
                   SELECT 1 FROM jornada_solicitudes s
                   WHERE s.visita=a.id_visita AND s.cid=a.id_cliente
                     AND s.estado<>'Pendiente')
               ORDER BY a.fecha DESC,a.hora DESC,a.id_visita DESC"""
        ).fetchall() if historico else []

    filas = [
        ((r["v_fecha"] or r["fecha"] or "", r["v_hora"] or "", str(r["id"])), [
            link_cliente(r["cid"], r["nombre_completo"], f"sol-{r['id']}"),
            ("Sin visita · verificación remota" if r["jornada"] == "Remota"
             else f"{fecha_visible(r['fecha'])} · {jornada_visible(r['jornada'])}"),
            _motivo_solicitud_visible(r["motivo"], r["jornada"]), r["canal_visible"],
            _estado_solicitud_visible(r["estado"]), visitas_visibles[r["id"]], acciones_solicitud(r),
        ]) for r in rows
    ]
    for v in anteriores:
        horario = jornada_visible(v["jornada"]) if v["jornada"] else (
            f"{v['hora']} · horario anterior" if v["hora"] else "Sin horario registrado")
        filas.append(((v["fecha"] or "", v["hora"] or "", v["id_visita"]), [
            link_cliente(v["id_cliente"], v["nombre_completo"], f"hist-vis-{v['id_visita']}"),
            f"{fecha_visible(v['fecha'])} · {horario}",
            _motivo_solicitud_visible(v["motivo"], v["jornada"]), "—", "Sin solicitud vinculada",
            html.Span("Realizada", className="prisma-visita-estado prisma-visita-realizada"),
            opener("visita-detalle", v["id_visita"], "Ver visita", color="success", outline=True),
        ]))
    if historico:
        filas.sort(key=lambda x: x[0], reverse=True)
    listado = table(
        ["Cliente", "Fecha / jornada", "Motivo", "Canal", "Estado de solicitud", "Visita vinculada", "Acción"],
        [fila for _, fila in filas],
    ) if filas else empty("No hay visitas realizadas en el histórico." if historico else
                          "No hay solicitudes nuevas. Inicia una gestión desde Recomendaciones.")
    if filas:
        listado.responsive = False
        listado.className += " solicitudes-tabla"
    if historico:
        return html.Div([
            html.P("Visitas realizadas y sus solicitudes vinculadas, cuando existen. Las visitas antiguas sin solicitud conservan sus datos originales.", className="muted"),
            html.Div(listado, className="prisma-historico-tabla"),
        ], className="solicitudes-listado")
    return panel([
        html.Div([html.H5("Solicitudes registradas"),
                  opener("historico-solicitudes", "principal", "Historial de visitas realizadas", color="success", outline=True)],
                 className="prisma-solicitudes-cabecera"),
        html.P("Las propuestas no reservan capacidad hasta que el cliente confirma. Antes de confirmar una visita, Solar Manager comprueba nuevamente la disponibilidad de la jornada.", className="solar-nota-auxiliar"),
        listado,
        html.Hr(),
        html.Small("Estado de solicitud: resultado histórico del contacto. Visita vinculada: situación actual de la visita, incluso si fue reprogramada o cancelada. Las visitas realizadas se consultan en el historial.", className="solar-nota-auxiliar"),
    ], extra="solicitudes-listado")


def disponibilidad():
    with connection() as con:
        esquema(con)
        rows = con.execute(
            "SELECT * FROM jornada_config ORDER BY dia,jornada"
        ).fetchall()
        semana = {(i,j):configuracion_semanal(con,i,j) for i in range(7) for j in VENTANAS}
        blocks = con.execute(
            "SELECT * FROM jornada_bloqueos ORDER BY fecha,jornada"
        ).fetchall()
        excepciones = con.execute(
            "SELECT fecha,jornada FROM jornada_feriados_habilitados ORDER BY fecha,jornada"
        ).fetchall()
    fecha_actual = hoy()
    proximos = [(d, nombre) for anio in (fecha_actual.year, fecha_actual.year + 1)
                for d, nombre in feriados_anio(anio).items() if d >= fecha_actual]
    dias = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
    # La base es la misma que ventana(): lunes a viernes, VENTANAS y 3 visitas.
    # Las configuraciones por día/jornada se muestran por separado, sin alterar datos.
    def tarjeta(titulo, contenido, accion=None):
        return html.Section([
            html.Div(html.H5(titulo), className="prisma-av-head"),
            html.Div(contenido, className="prisma-av-body"),
            html.Div(accion, className="prisma-av-footer") if accion is not None else None,
        ], className="prisma-av-card")

    def sin_datos(texto):
        return html.P(texto, className="prisma-av-empty")

    def jornada_base(j, a, b):
        return html.Div([
            html.Div([html.Strong(jornada_visible(j)), html.Small(f"{a}–{b}")]),
            html.Span(f"{minutes(b)-minutes(a)} min", className="prisma-av-minutes"),
        ], className="prisma-av-shift")

    # Agrupar exclusivamente en la presentación. No se escribe ni combina SQLite.
    def agrupar_por_fecha(registros):
        grupos = {}
        for r in registros:
            grupos.setdefault(r["fecha"], set()).add(r["jornada"])
        resultado = []
        for f, js in sorted(grupos.items()):
            ordenadas = [j for j in VENTANAS if j in js] + sorted(js - set(VENTANAS))
            detalle = "Día completo" if js == set(VENTANAS) else " / ".join(jornada_visible(j) for j in ordenadas)
            resultado.append((f, detalle))
        return resultado

    def fila_fecha(fecha, texto, detalle, estado=None):
        return html.Div([
            html.Div([html.Strong(texto), html.Small(fecha_visible(fecha))], className="prisma-av-date-text"),
            html.Span(detalle, className="prisma-av-status" + (" prisma-av-" + estado if estado else "")) if detalle else None,
        ], className="prisma-av-date-row")

    base = tarjeta("Disponibilidad habitual", [
        html.Div("Disponibilidad semanal efectiva", className="prisma-av-label"),
        html.Div([
            html.Div([html.Span(className="prisma-av-band-spacer"),
                      html.Span("AM", className="prisma-av-band-label"),
                      html.Span("PM", className="prisma-av-band-label")],
                     className="prisma-av-week-column"),
            *[html.Div([html.Strong(d[:3]), *[
                html.Span(
                    title=f"{d} · {jornada_visible(j)} · " + ("Habilitada" if semana[i,j][0] else "No habilitada"),
                    role="img", **{"aria-label": f"{d} · {jornada_visible(j)} · " + ("Habilitada" if semana[i,j][0] else "No habilitada")},
                    className="prisma-av-weekday" + (" is-working" if semana[i,j][0] else ""))
                for j in VENTANAS]], className="prisma-av-week-column") for i,d in enumerate(dias)],
        ], className="prisma-av-week prisma-av-bands"),
        html.Div([
            html.Span([html.Span(className="prisma-av-key-swatch is-working", **{"aria-hidden": "true"}), "Habilitada"], className="prisma-av-key-item"),
            html.Span([html.Span(className="prisma-av-key-swatch", **{"aria-hidden": "true"}), "No habilitada"], className="prisma-av-key-item"),
        ], className="prisma-av-band-key"),
        html.Small("Los bloqueos y feriados se gestionan por separado.", className="prisma-av-note"),
        html.Div("Configuración por defecto", className="prisma-av-label"),
        html.Small("Lunes a viernes · sábado y domingo no laborables por defecto", className="prisma-av-note"),
        html.Div([jornada_base(j, a, b) for j, (a, b) in VENTANAS.items()], className="prisma-av-shifts"),
        html.Div([html.Span("Máximo por jornada (base)"), html.Strong("3 visitas")], className="prisma-av-limit"),
    ], opener("config-jornada", "new", "Configurar jornada", color="primary"))

    semanales = tarjeta("Excepciones semanales", [
        html.Div([
            html.Div([
                html.Div([html.Strong(dias[r["dia"]] if 0 <= r["dia"] < len(dias) else str(r["dia"])),
                          html.Small(f"{jornada_visible(r['jornada'])} · {r['inicio']}–{r['fin']} · Máx. {r['max_visitas']} visitas")],
                         className="prisma-av-date-text"),
                html.Span("Habilitada" if r["habilitada"] else "No habilitada",
                          className="prisma-av-status " + ("prisma-av-enabled" if r["habilitada"] else "prisma-av-blocked")),
                opener("config-jornada", f"{r['dia']}|{r['jornada']}", "Editar", outline=True),
            ], className="prisma-av-date-row") for r in rows
        ], className="prisma-av-list") if rows else sin_datos("Sin excepciones semanales."),
    ])

    bloqueos = tarjeta("Bloqueos de fechas", [
        html.Div([fila_fecha(f, detalle, "Bloqueado", "blocked") for f, detalle in agrupar_por_fecha(blocks)],
                 className="prisma-av-list") if blocks else sin_datos("Sin bloqueos."),
        html.Small("Una visita autorizada excepcionalmente no elimina el bloqueo de esa fecha.", className="prisma-av-note"),
    ], opener("bloquear-jornada", "new", "Gestionar bloqueos y feriados", color="primary"))

    feriados = tarjeta("Feriados nacionales de Chile", [
        html.P("Bloqueados por defecto. Las excepciones requieren autorización expresa y no anulan los bloqueos particulares ni la disponibilidad semanal. Respetar las restricciones laborales aplicables.", className="prisma-av-note"),
        html.Div([fila_fecha(d, nombre, None) for d, nombre in sorted(proximos)[:8]], className="prisma-av-list")
        if proximos else sin_datos("Sin calendario futuro cargado."),
        html.Small("Calendario cargado: 2026 y 2027. Actualizar antes de reservar en años posteriores.", className="prisma-av-note"),
        html.Details([
            html.Summary(f"Excepciones de feriados habilitadas ({len(excepciones)} jornadas)"),
            html.Div([fila_fecha(f, detalle, "Habilitada", "enabled") for f, detalle in agrupar_por_fecha(excepciones)],
                     className="prisma-av-list") if excepciones else sin_datos("Sin excepciones."),
        ], open=bool(excepciones), className="prisma-av-holiday-exceptions"),
    ])
    return html.Div([
        html.Div([base, semanales], className="prisma-av-column"),
        html.Div([bloqueos, feriados], className="prisma-av-column"),
    ], className="prisma-availability")


def historial_contactos(rows, notas):
    return [html.Div([html.Div(f"{fecha_visible(r['fecha'])} · {r['canal']} · {r['respuesta']}",className='small'),
                     commits_manuales([n for n in notas if n['contacto']==r['id_contacto']])],className='mb-2') for r in rows]


def modal_jornada(context):
    kind = context["kind"]
    parts = context["key"].split("|")
    first = parts[0]
    if kind == "historico-solicitudes":
        return "Historial de visitas realizadas", [solicitudes(historico=True)]
    if kind == "day":
        from components.calendario import detalle_jornada

        d = to_date(first)
        if d is None:
            raise ValueError("Fecha inválida.")
        return f"Agenda · {fecha_visible(d)}", detalle_jornada(d, "modal")
    if kind == "visita-detalle":
        from components.calendario import detalle_visita

        return detalle_visita(first)
    if kind == "confirmacion-visita":
        from services.confirmacion_visitas import confirmacion_vigente, plantilla_confirmacion, _correo_valido, estado_confirmacion
        from services.gmail_operativo import conectado
        with connection() as con:
            datos=confirmacion_vigente(con,first)
            if not datos: raise ValueError("La visita ya no admite una confirmación por correo.")
            r,c,conf=(datos[k] for k in ('r','c','conf'))
            if conf and conf['estado'] in ('Pendiente','Enviando','Incierto'):
                raise ValueError(estado_confirmacion(con,r['id']))
            subject,_,preview=plantilla_confirmacion(c,r,datos['inicio'],datos['fin'],datos['anterior'],preview=True)
            destino=(conf['destino'] if conf else c.get('correo')) or ''
            esperado=conf['message_id'] if conf else 'nuevo'
        return "Enviar confirmación de visita", [
            html.H5(c['nombre_completo']),
            html.P(f"{fecha_visible(r['fecha'])} · {jornada_visible(r['jornada'],inicio=datos['inicio'],fin=datos['fin'])}"),
            field('confirmacion-destino','Correo autorizado del destinatario',destino if _correo_valido(destino) else '',typ='email'),
            html.P(subject,className='small muted'),
            html.Details([html.Summary('Ver correo que se enviará'),html.Iframe(srcDoc=preview,sandbox='',className='solar-contact-preview')],className='solar-contact-details'),
            html.Small('Este correo no modifica la visita ni requiere otra aceptación. Verifica el destinatario antes de enviarlo.',className='muted d-block mb-2'),
            html.Small('Gmail no conectado.',className='text-warning d-block') if not conectado() else html.Div(),
            action('enviar-confirmacion-visita',f"{first}|{r['id']}|{esperado}",'Reenviar correo' if conf and conf['estado']=='Enviado' else 'Enviar correo','success',disabled=not conectado()),
        ]
    if kind == "cancel":
        from components.calendario import visitas_dia, texto_ventana

        with connection() as con:
            r = con.execute(
                "SELECT fecha FROM agenda WHERE id_visita=?", (first,)
            ).fetchone()
            if not r:
                raise ValueError("Visita no encontrada.")
            v = next(
                x
                for x in visitas_dia(con, to_date(r["fecha"]))
                if x["id_visita"] == first
            )
            if v["estado"] not in ("Confirmada", "Agendada"):
                raise ValueError("La visita ya no está pendiente.")
            horario = texto_ventana(con, v)
        return "Cancelar visita", [
            html.H5(v["nombre_completo"]),
            html.P(f"{first} · {fecha_visible(v['fecha'])} · {horario}"),
            html.P(v["motivo"]),
            aviso_operativo("Si existe un destinatario autorizado para esta visita, Solar Manager enviará un aviso de cancelación por correo. En otro caso, comunica la cancelación manualmente. La visita permanece en el historial y se libera su capacidad."),
            field("cancel-nota", "Motivo de cancelación (obligatorio)", typ="textarea", rows=2),
            action("cancel", first, "Confirmar cancelación", "danger", disabled=True),
        ]
    if kind in ("editar-solicitud", "cancelar-solicitud"):
        with connection() as con:
            r = solicitud_pendiente(con, int(first))
            c = get_client(r["cid"], con)
            remote = es_remota(con, r["id"])
        head = [
            datos_contacto(c, f"editar-solicitud-{first}"),
            html.P(f"Solicitud {first} · {r['motivo']}"),
        ]
        if kind == "cancelar-solicitud":
            return "Cancelar solicitud", head + [
                html.P(
                    "Se conserva el historial. Una visita ya confirmada no se cancela por esta acción."
                ),
                field("j-nota", "Motivo de cancelación", typ="textarea", rows=2),
                action("cancelar-solicitud", first, "Confirmar cancelación", "danger"),
            ]
        fields = (
            []
            if remote
            else [
                field("j-fecha", "Fecha propuesta de visita", r["fecha"], "date"),
                jf(value=r["jornada"]),
                field(
                    "j-duracion",
                    "Duración estimada de intervención (min)",
                    r["duracion"],
                    "number",
                    min=30,
                    step=15,
                ),
                field(
                    "j-motivo",
                    "Motivo de visita (los casos vinculados se conservan)",
                    r["motivo"],
                    disabled=bool(r["aid"]),
                ),
            ]
        )
        canales = ["Correo", "Teléfono", "WhatsApp"]
        canal_propuesto = parts[2] if len(parts) == 3 and parts[1] == "contacto" and parts[2] in canales else r["canal"]
        return "Editar solicitud", head + [html.Div(fields,className="solar-op-fields"), campo_excepcion() if not remote else None] + [
            field(
                "j-canal",
                "Canal de contacto",
                canal_propuesto,
                options=options(canales),
                searchable=False,
            ),
            html.P(
                "Si cambias fecha, jornada, duración o alcance, comunica la nueva propuesta antes de registrar su aceptación. Cambiar solo el canal no invalida el correo anterior."
            ),
            action(
                "editar-solicitud", first, "Guardar y continuar contacto", "success"
            ),
        ]
    if kind == "ampliar-visita":
        with connection() as con:
            preparar_esquema(con)
            v = con.execute(
                "SELECT * FROM agenda WHERE id_visita=?", (first,)
            ).fetchone()
            if not v:
                raise ValueError("Visita no encontrada.")
            c = get_client(v["id_cliente"], con)
            rr = casos_validos(con, v["id_cliente"], parts[1].split(","))
        return "Ampliar alcance de visita", [
            html.H5(c["nombre_completo"]),
            html.P(
                f"Visita {first} · {fecha_visible(v['fecha'])} · {etiqueta_visita(first,v['hora'],v['fecha'])}"
            ),
            html.P(
                "Problemas a incorporar: " + " / ".join(r["tipo_alerta"] for r in rr)
            ),
            field(
                "j-duracion",
                "Duración total estimada de la intervención (min)",
                v["duracion_min"],
                "number",
                min=30,
                step=15,
            ),
            field(
                "j-canal",
                "Canal de contacto",
                "Correo",
                options=options(["Correo", "Teléfono", "WhatsApp"]),
                searchable=False,
            ),
            html.P(
                "Verifica si la duración total es suficiente. Se comprobará la capacidad de la jornada. La visita original permanece confirmada hasta que el cliente acepte la ampliación."
            ),
            campo_excepcion(),
            action(
                "ampliar-visita",
                context["key"],
                "Preparar ampliación y contactar",
                "success",
            ),
        ]
    if kind in ("schedule", "contact", "reschedule"):
        from components.comunes import client_options

        old = None
        aid = None
        aids = []
        remote = False
        channel = "Correo"
        d = str(hoy() + timedelta(days=1))
        j = "Mañana"
        motive = "Visita técnica"
        if kind == "reschedule":
            with connection() as con:
                old = dict(
                    con.execute(
                        "SELECT * FROM agenda WHERE id_visita=?", (first,)
                    ).fetchone()
                )
                cid = old["id_cliente"]
            motive = old["motivo"]
            d = old["fecha"]
            j = jornada_hora(old["hora"])
        elif kind == "contact":
            cid = first
            channel = parts[1] if len(parts) > 1 else "Correo"
            aid = parts[2] if len(parts) > 2 else None
            if aid:
                with connection() as con:
                    r = con.execute(
                        "SELECT tipo_alerta FROM alertas WHERE id_alerta=? AND id_cliente=?",
                        (aid, cid),
                    ).fetchone()
                    if r:
                        motive = r[0]
            else:
                motive = "Coordinación de intervención"
            aids = (
                parts[4].split(",")
                if len(parts) > 4 and parts[4]
                else ([aid] if aid else [])
            )
            if aids:
                with connection() as con:
                    rr = casos_validos(con, cid, aids)
                remote = any(
                    x["tipo_alerta"] == "Sin comunicación" for x in rr
                ) and not any(
                    x["tipo_alerta"] == "Interrupción de generación" for x in rr
                )
                if remote:
                    aids = [
                        x["id_alerta"]
                        for x in rr
                        if x["tipo_alerta"] == "Sin comunicación"
                    ]
                else:
                    motive = " / ".join(x["tipo_alerta"] for x in rr)
            if remote:
                with connection() as con:
                    preparar_esquema(con)
                    pending = con.execute(
                        "SELECT id FROM jornada_solicitudes WHERE cid=? AND estado='Pendiente'",
                        (cid,),
                    ).fetchone()
                if pending:
                    return "Solicitud existente", [
                        html.P("Ya existe una solicitud pendiente."),
                        opener(
                            "respuesta-jornada",
                            pending[0],
                            "Continuar gestión",
                            "success",
                        ),
                    ]
                return "Verificación remota", [
                    html.P(
                        "Se solicitará comprobar la conectividad. No se agendará una visita."
                    ),
                    field(
                        "j-cliente",
                        "Cliente",
                        cid,
                        options=client_options(),
                        searchable=True,
                        disabled=True,
                    ),
                    field(
                        "j-canal",
                        "Canal",
                        channel,
                        options=options(["WhatsApp", "Correo", "Teléfono"]),
                        searchable=False,
                    ),
                    action(
                        "crear-remota",
                        ",".join(aids),
                        "Aprobar y preparar contacto",
                        "success",
                    ),
                ]
        else:
            cid = None if first == "day" else first
            d = parts[1] if len(parts) > 1 else d
            j = parts[2] if len(parts) > 2 and parts[2] in VENTANAS else "Mañana"
        # Una fecha/jornada elegida desde el calendario, o una visita vigente,
        # constituye una selección explícita: se muestra la recomendación sin sustituirla.
        conservar_jornada = kind == "reschedule" or (kind == "schedule" and len(parts) > 1)
        fecha_base, jornada_base = d, j
        if cid:
            with connection() as con:
                preparar_esquema(con)
                pending = con.execute(
                    "SELECT id FROM jornada_solicitudes WHERE cid=? AND estado='Pendiente'",
                    (cid,),
                ).fetchone()
                from services.capacidad_jornadas import visitas_vigentes
                vigentes=visitas_vigentes(con,cid) if not old else []
                cliente = get_client(cid, con)
                estimate = duracion_cliente(cliente)
                if not pending and not conservar_jornada:
                    opcion = sugerir_jornada(con, cliente, d, estimate, j, dias=14, motivo=motive)
                    if opcion:
                        d, j = opcion
                    elif j not in jornadas_preferidas(cliente):
                        j = jornadas_preferidas(cliente)[0]
            if pending:
                return "Solicitud existente", [
                    html.P(
                        "Este cliente ya tiene una solicitud pendiente. Continúa o modifica esa gestión."
                    ),
                    opener(
                        "respuesta-jornada",
                        pending[0],
                        "Gestionar solicitud",
                        "success",
                    ),
                    opener(
                        "editar-solicitud", pending[0], "Editar solicitud", outline=True
                    ),
                    opener(
                        "cancelar-solicitud",
                        pending[0],
                        "Cancelar solicitud",
                        "danger",
                        outline=True,
                    ),
                ]
            if vigentes:
                return "Visita existente", [html.P("El cliente ya tiene una visita vigente. Revisa su detalle antes de crear otra solicitud."),
                    *[opener("visita-detalle",v['id_visita'],f"Ver visita · {fecha_visible(v['fecha'])}","success",className="me-2") for v in vigentes]]
        else:
            estimate = None
        duracion = old["duracion_min"] if old else estimate
        with connection() as con:
            preferencias = bloque_preferencias(con, cid, d, j, duracion, first if old else None, conservar_jornada, fecha_base=fecha_base, jornada_base=jornada_base, motivo=motive)
        programacion = []
        if old:
            from components.calendario import visitas_dia, texto_ventana
            with connection() as con:
                vigente = next((v for v in visitas_dia(con, to_date(old["fecha"])) if v["id_visita"] == first), None)
                horario_vigente = texto_ventana(con, vigente) if vigente else str(old["hora"])
            programacion = [html.Div([
                html.Div([html.Strong("Programación vigente"), html.Small(first, className="solar-nota-auxiliar")], className="solar-op-heading solar-propuesta-vigente-head"),
                html.Div([
                    html.Div([html.Small("Fecha"), html.Strong(f"{fecha_visible(old['fecha'])}")]),
                    html.Div([html.Small("Jornada / horario"), html.Strong(horario_vigente)]),
                    html.Div([html.Small("Duración estimada"), html.Strong(f"{old['duracion_min']} min")]),
                ], className="solar-op-metrics"),
            ], className="solar-op-panel solar-propuesta-vigente")]
        return ("Reagendar visita" if old else "Proponer ventana de atención"), [
            *programacion,
            html.Div([
                field("jp-cliente", "Cliente", cid, options=client_options(), searchable=True, disabled=bool(aids or old)),
                field("j-canal", "Canal", channel, options=options(["WhatsApp", "Correo", "Teléfono"]), searchable=False),
            ], className="solar-propuesta-cliente-canal"),
            html.H6("Nueva propuesta de atención" if old else "Planificación de la visita", className="solar-op-section"),
            html.Div([field("jp-fecha", "Fecha propuesta de visita", d, "date"),
            jf(name="jp-jornada", value=j, fecha=d),
            field(
                "jp-duracion",
                "Duración estimada de intervención (min)",
                duracion,
                "number",
                min=30,
                step=15,
            ),
            field("j-motivo", "Motivo", motive)], className="solar-op-fields"),
            html.Div(field("j-motivo-original", "", motive), style={"display":"none"}),
            *preferencias,
            campo_excepcion(),
            html.P(
                "Se comunicará una ventana, no una hora exacta. Guardar crea una solicitud pendiente; no envía mensajes reales ni reserva capacidad.",
                className="solar-nota-auxiliar",
            ),
            action(
                "crear-jornada",
                f"{','.join(aids)}|{first if old else ''}",
                "Guardar y continuar contacto",
                "success",
            ),
        ]
    if kind == "respuesta-jornada":
        from services.gmail_operativo import (
            vista_previa, estado_gmail, conectado, estado_envios, ultima_respuesta,
        )
        with connection() as con:
            preparar_esquema(con)
            r = con.execute(
                "SELECT * FROM jornada_solicitudes WHERE id=?", (first,)
            ).fetchone()
            if not r:
                raise ValueError("Solicitud no encontrada.")
            if r["estado"] != "Pendiente":
                return modal_jornada({"kind": "resultado-solicitud", "key": first})
            remote = es_remota(con, r["id"])
            c = get_client(r["cid"], con)
            canal = context.get("canal_visual") or r["canal"]
            destino = c.get("correo" if canal == "Correo" else "telefono") or ""
            _, ini, fin, _ = ventana(con, to_date(r["fecha"]), r["jornada"]) if not remote else (None, "", "", None)
            # El estado histórico no equivale a una respuesta a la propuesta vigente.
            estado = estado_envios(con, r["id"])
            respuesta = ultima_respuesta(con, r["id"])
            vigente = con.execute(
                "SELECT token,estado,destino FROM gmail_envios WHERE sid=? AND estado IN ('Enviado','Preparado','Incierto') ORDER BY creada_utc DESC,rowid DESC LIMIT 1",
                (r["id"],),
            ).fetchone()
            respuesta_vigente = con.execute(
                "SELECT resultado,detalle FROM gmail_respuestas WHERE token=? ORDER BY recibida_utc DESC,rowid DESC LIMIT 1",
                (vigente["token"],),
            ).fetchone() if vigente else None
            notas_contacto = notas_manuales(con,sid=r["id"])
            contactos = contactos_solicitud(con,r["id"])
            gmail_count = con.execute(
                "SELECT COUNT(*) FROM gmail_envios WHERE sid=? AND estado='Enviado'", (r["id"],)
            ).fetchone()[0]
            envios_manuales = con.execute(
                "SELECT COUNT(*) FROM comunicaciones_envio WHERE sid=?", (r["id"],)
            ).fetchone()[0] if con.execute(
                "SELECT 1 FROM sqlite_master WHERE name='comunicaciones_envio'"
            ).fetchone() else 0
            if canal == "Correo":
                subject, _, preview = vista_previa(con, r)
            elif canal == "WhatsApp":
                text = mensaje(con, r)
        solicita_contacto = bool(respuesta_vigente and respuesta_vigente["resultado"] == "Solicita contacto")
        requiere_revision = bool(respuesta_vigente and not solicita_contacto)
        if solicita_contacto:
            estado_visible = "Cliente solicita contacto"
        elif requiere_revision:
            estado_visible = "Respuesta por revisar"
        elif vigente and vigente["estado"] == "Enviado":
            estado_visible = "Esperando respuesta"
        elif vigente:
            estado_visible = "Envío por verificar"
        else:
            # Un contacto telefónico previo no siempre tiene un enlace a la solicitud.
            estado_visible = "Pendiente de contacto"
        header = [
            html.Div([
                html.Div([html.H5(link_cliente(c["id_cliente"], c["nombre_completo"], f"gestionar-solicitud-{first}")),
                          html.Div(r["motivo"] + (" · Verificación remota" if remote else ""), className="muted")]),
                html.Span(estado_visible, className="solar-contact-status"),
                menu_solicitud(r["id"], "contacto"),
            ], className="solar-contact-head"),
            html.Div([
                html.Div([html.Small("Tipo de gestión"), html.Strong("Verificación remota")])
            ] if remote else [
                html.Div([html.Small("Fecha propuesta"), html.Strong(fecha_visible(r["fecha"]))]),
                html.Div([html.Small("Jornada"), html.Strong(jornada_visible(r["jornada"], inicio=ini, fin=fin))]),
                html.Div([html.Small("Duración estimada"), html.Strong(f"{r['duracion']} min")]),
            ], className="solar-op-metrics solar-contact-metrics") if not remote else None,
            html.Div([
                html.Span(["Disponibilidad: ", preferencia_visible(c.get("disponibilidad_cliente") or "A coordinar")]),
                html.Span(["Canal preferido: ", str(c.get("canal_preferido") or "Sin preferencia registrada")]),
            ], className="solar-contact-preferences muted small"),
            html.Hr(),
            html.H6("Canal de contacto", className="solar-op-section"),
            html.Div([
                html.Span(medio, className="solar-contact-channel is-current", **{"aria-current": "true"})
                if medio == canal else action("cambiar-canal", f"{first}|{medio}", medio, color="link", className="solar-contact-channel")
                for medio in ("Correo", "Teléfono", "WhatsApp")
            ], className="solar-contact-channels", title="Cambiar el canal no cambia la propuesta."),
        ]
        if canal == "Correo":
            controls = [
                html.Div(estado_gmail(), className="small muted solar-contact-gmail"),
                field("com-destino", "Correo del destinatario", destino),
                html.Div([html.Small("Asunto", className="muted"), html.Div(subject)], className="solar-contact-subject"),
                html.Details([
                    html.Summary("Ver correo que se enviará"),
                    html.Iframe(srcDoc=preview, sandbox="", className="solar-contact-preview"),
                ], className="solar-contact-details"),
                html.Small("Usa únicamente contactos autorizados. Editar el destinatario no modifica la ficha.", className="muted"),
                html.Div([
                    html.Span((f"Envío: {vigente['estado']} · {vigente['destino']}" + (" · Respuesta recibida" if respuesta_vigente else "")) if vigente else "Correo aún no enviado para esta propuesta", className="muted small"),
                    action("enviar-gmail", first, "Enviar correo", "success", disabled=not conectado() or bool(vigente)),
                ], className="solar-contact-send"),
                html.Small("Las respuestas por Gmail se procesan automáticamente.", className="muted"),
            ]
        else:
            controls = [
                html.Div([html.Small("Teléfono de ficha", className="muted"),
                          html.Strong(str(destino or "Sin teléfono registrado")),
                          html.Small("Registra el resultado de la conversación por WhatsApp." if canal=="WhatsApp" else "Realiza la llamada y registra el resultado.", className="muted")], className="solar-contact-phone"),
            ]
        choices = (["Sin respuesta", "Conectividad restablecida", "Persiste el problema"] if remote else
                   ["Aceptada", "Rechazada", "Solicita otra fecha o jornada", "Sin respuesta"])
        manual = [
            html.Div(field("j-canal-visual", "", canal), style={"display":"none"}),
            html.P("Registra el resultado de la verificación." if remote else ("Comunícate por el medio acordado. Si acuerdan otra fecha, edita primero la propuesta." if solicita_contacto else "Si acepta, se verificará nuevamente la capacidad antes de confirmar la visita."), className="small muted"),
            html.Div([
                field("j-canal-respuesta", "Medio por el que respondió el cliente", None,
                      options=options(["Teléfono", "Correo", "WhatsApp"]), searchable=False) if canal=="Correo" else None,
                field("j-respuesta", "Respuesta del cliente", None, options=options(choices), searchable=False),
            ], className="solar-op-fields"),
            field("j-nota", "Observación (opcional)", typ="textarea", rows=2),
            html.Details([html.Summary("Enviar confirmación por correo (opcional)"),
                field("j-confirmacion-destino", "Correo autorizado para confirmar la visita", ""),
                html.Small("Solo se enviará si la visita queda confirmada. Si no indicas un correo, se reutilizará el destinatario de un envío vigente, si existe.", className="muted")], className="solar-contact-details") if not remote and not (vigente and vigente["estado"]=="Enviado") else None,
            html.Div(action("resolver-jornada", first, "Guardar respuesta", "success"), className="solar-contact-save"),
        ]
        if respuesta_vigente and not solicita_contacto:
            header.append(html.Small(respuesta_visible(respuesta_vigente["detalle"]), className="muted"))
        if solicita_contacto:
            # El seguimiento solicitado prevalece sobre un nuevo correo.
            sections = [html.H6("Registrar resultado del contacto", className="solar-op-section"), *manual,
                        html.Details([html.Summary("Ver comunicación original"), *controls], className="solar-contact-details")]
            # Teléfono disponible aunque el canal original sea correo.
            sections.insert(1, html.Small("Teléfono de ficha: " + str(c.get("telefono") or "Sin teléfono registrado"), className="muted"))
        elif canal == "Correo":
            sections = [*controls, html.Hr(), html.Details([
                html.Summary("Registrar una respuesta manualmente"), *manual,
            ], open=requiere_revision, className="solar-contact-details solar-contact-manual")]
        else:
            sections = [*controls, html.Hr(), html.H6("Registrar resultado del contacto", className="solar-op-section"), *manual]
        history = html.Details([
            html.Summary("Historial de comunicaciones"),
            html.Div([
                html.P(estado, className="mb-1"),
                html.P(f"Correos en estado Enviado: {gmail_count} · Envíos manuales registrados: {envios_manuales}", className="mb-1"),
                html.P(respuesta_visible(respuesta["detalle"]), className="mb-0") if respuesta else html.Small("No hay respuestas Gmail registradas.", className="muted"),
                *historial_contactos(contactos,notas_contacto),
                commits_manuales([n for n in notas_contacto if not n["contacto"]]),
            ], className="small muted solar-contact-history"),
        ], className="solar-contact-details")
        return "Gestionar contacto", [html.Div([*header, *sections, history], className="solar-contact-form")]
    if kind == "resultado-solicitud":
        from components.calendario import texto_ventana
        from services.tiempo_agenda import estado_visita
        with connection() as con:
            r = con.execute(
                "SELECT * FROM jornada_solicitudes WHERE id=?", (first,)
            ).fetchone()
            if not r:
                raise ValueError("Solicitud no encontrada.")
            c = get_client(r["cid"], con)
            # Una reprogramación rechazada no tiene `visita`, pero sí `anterior`.
            vid = r["visita"] or r["anterior"]
            actual = con.execute(
                "SELECT a.*, j.jornada AS ventana_registrada FROM agenda a "
                "LEFT JOIN jornada_visitas j ON j.vid=a.id_visita "
                "WHERE a.id_visita=? AND a.id_cliente=?", (vid, r["cid"]),
            ).fetchone() if vid else None
            estado_actual = estado_visita(con, actual) if actual else None
            horario_actual = texto_ventana(con, actual) if actual else None
            from services.gmail_operativo import ultima_respuesta

            respuesta = ultima_respuesta(con, r["id"])
            from services.confirmacion_visitas import estado_confirmacion

            notas_contacto = notas_manuales(con,sid=r["id"])
            contactos = contactos_solicitud(con,r["id"])
            confirmacion = estado_confirmacion(con, r["id"]) if r["estado"] == "Aceptada" and r["visita"] else None
            from services.recuperacion_simulada import estado_simulacion_remota
            simulacion = estado_simulacion_remota(con, r['id'])
        estado = r["estado"]
        remota = r["jornada"] == "Remota"
        clase = {"Aceptada": "confirmed", "Pendiente": "pending",
                 "Rechazada": "pending", "Postergada": "pending",
                 "Conectividad restablecida": "done", "Persiste el problema": "pending"}.get(estado, "neutral")
        datos_propuesta = [html.Div([html.Small("Tipo de gestión"), html.Strong("Verificación remota")])] if remota else [
            html.Div([html.Small("Fecha propuesta"), html.Strong(fecha_visible(r["fecha"]))]),
            html.Div([html.Small("Jornada propuesta"), html.Strong(jornada_visible(r["jornada"]))]),
            html.Div([html.Small("Duración estimada"), html.Strong(f"{r['duracion']} min")]),
        ]
        body = [
            datos_contacto(c, f"resultado-solicitud-{first}"),
            html.Div([
                html.Div([html.Strong(f"Solicitud N.º {first}"),
                          html.Span(estado, className="visit-state text-bg-danger" if estado == "Rechazada" else f"visit-state visit-state-{clase}")],
                         className="solar-op-heading d-flex justify-content-between align-items-center flex-wrap gap-2"),
                html.Div(datos_propuesta, className="solar-op-metrics"),
                html.Div([html.Small("Motivo"), html.P(r["motivo"])], className="solar-op-explain"),
            ], className="solar-op-panel"),
        ]
        if contactos or notas_contacto:
            body.append(html.Details([html.Summary("Historial de comunicaciones y observaciones"),*historial_contactos(contactos,notas_contacto),commits_manuales([n for n in notas_contacto if not n["contacto"]])],className="solar-contact-details"))
        if respuesta:
            if estado != "Pendiente" and respuesta["resultado"] != estado:
                body.append(
                    html.Details([
                        html.Summary("Ver respuesta anterior por Gmail"),
                        html.P(respuesta_visible(respuesta["detalle"]), className="muted mt-2"),
                    ], className="mb-3")
                )
            else:
                body.append(html.Div([html.H6("Respuesta del cliente por Gmail"), html.P(respuesta_visible(respuesta["detalle"]))]))
        if actual:
            clase_visita = {"Confirmada": "confirmed", "Agendada": "confirmed",
                            "Realizada": "done", "Cancelada": "cancelled",
                            "Pendiente de registrar resultado": "pending"}.get(estado_actual, "neutral")
            es_original = bool(r["anterior"] and estado != "Aceptada")
            body.append(html.Div([
                html.Div([html.Strong("Visita original · estado actual" if es_original else "Estado actual de la visita"),
                          html.Span(estado_actual, className=f"visit-state visit-state-{clase_visita}")],
                         className="solar-op-heading d-flex justify-content-between align-items-center flex-wrap gap-2"),
                html.Div([
                    html.Div([html.Small("Fecha de visita"), html.Strong(fecha_visible(actual["fecha"]))]),
                    html.Div([html.Small("Horario / jornada"), html.Strong(horario_actual)]),
                    html.Div([html.Small("Visita vinculada"), html.Strong(vid)]),
                ], className="solar-op-metrics"),
                html.Div([opener("visita-detalle", f"{vid}|solicitud", "Ver visita original" if es_original else "Ver visita actual", "success", outline=True)], className="solar-op-explain"),
            ], className="solar-op-panel"))
        elif vid:
            body.append(html.Small(f"Visita vinculada {vid}: no disponible.", className="solar-nota-auxiliar d-block"))
        if estado == "Aceptada" and r["visita"]:
            if confirmacion:
                body.append(html.Small(confirmacion, className="solar-nota-auxiliar d-block"))
            if actual:
                body.append(opener("pauta-tecnica", f"{r['cid']}|visita|{r['visita']}", "Ver pauta / PDF", outline=True))
        elif estado == "Pendiente":
            body.append(opener("respuesta-jornada", first, "Continuar contacto", "success"))
        elif estado in ("Rechazada", "Postergada", "Cancelada"):
            if r["anterior"]:
                instruccion = "Esta solicitud está cerrada. Su resultado no modifica ni cancela la visita original. Consulta su estado actual para decidir si corresponde registrar el resultado, cancelarla o proponer una nueva fecha."
            else:
                instruccion = "Esta solicitud está cerrada. Si necesitas coordinar otra fecha, inicia una nueva propuesta desde la ficha del cliente."
            body.append(html.Small(instruccion, className="solar-nota-auxiliar d-block"))
        elif remota:
            instruccion = {"Conectividad restablecida": "Comprueba la recuperación de la comunicación mediante telemetría.",
                           "Persiste el problema": "Evalúa la evidencia técnica y, si corresponde, coordina una nueva atención."}.get(estado, "Consulta el historial de esta gestión remota.")
            body.append(html.Small(instruccion, className="solar-nota-auxiliar d-block"))
        else:
            body.append(html.Small("Consulta el historial de esta solicitud.", className="solar-nota-auxiliar d-block"))
        if simulacion:
            disponible = simulacion['estado']=='disponible'
            body.append(html.Div([
                html.H6('Escenario de simulación', className='solar-op-heading'),
                html.Div([
                    html.P('Existe una falla WiFi sintética pendiente.' if disponible else simulacion['texto']),
                    action('simular-conectividad', first, 'Simular restablecimiento de conectividad', 'success', outline=True) if disponible else None,
                    html.Small('Solo modifica emisiones sintéticas futuras. No cambia el historial ni acredita una reparación real.', className='solar-nota-auxiliar d-block mt-2'),
                ], className='solar-op-explain')
            ], className='solar-op-panel'))
        return "Resultado de la gestión", body
    if kind == "config-jornada":
        dia, j = (int(first), parts[1]) if first != "new" else (0,"Mañana")
        with connection() as con:
            habilitada, ini, fin, maximum = configuracion_semanal(con,dia,j)
        horas = opciones_hora_semanal(j)
        return "Configurar disponibilidad semanal", [
            html.Div([
                html.Small("Esta configuración se aplica todas las semanas al día y jornada seleccionados.", className="solar-nota-auxiliar d-block"),
                html.Div([
                    field("j-dia", "Día de la semana", str(dia), options=[{"label":v,"value":str(i)} for i,v in enumerate(("Lunes","Martes","Miércoles","Jueves","Viernes","Sábado","Domingo"))], searchable=False),
                    html.Div([
                        dbc.Label("Jornada", className="small fw-semibold"),
                        dbc.RadioItems(id={"type":"field","name":"config-jornada"},
                            options=[{"label":"AM","value":"Mañana"},{"label":"PM","value":"Tarde"}], value=j,
                            inline=True, className="prisma-av-segment", inputClassName="btn-check", labelClassName="btn btn-outline-secondary"),
                    ], className="mb-2"),
                ], className="prisma-av-form-grid"),
                dbc.Checklist(id={"type":"field","name":"j-activa"},
                    options=[{"label":"Habilitar jornada para recibir visitas","value":"Sí"}],
                    value=["Sí"] if habilitada else [], className="prisma-av-check"),
                html.Div([
                    html.Div([
                        field("j-inicio", "Hora de inicio", ini, options=horas, searchable=True),
                        field("j-fin", "Hora de término", fin, options=horas, searchable=True),
                    ], className="prisma-av-form-grid"),
                    html.Small(id="config-jornada-limite", className="solar-nota-auxiliar d-block"),
                    html.Small("Opciones cada 15 min. Para otro horario, escribe HH:MM en el selector y elige la coincidencia.", className="solar-nota-auxiliar d-block"),
                ], id="config-jornada-horarios", hidden=not habilitada),
                html.Div([
                    html.Div([
                        field("j-max", "Máximo de visitas", maximum, options=[{"label":str(i),"value":i} for i in range(1,11)], searchable=False),
                    ], id="config-jornada-maximo", hidden=not habilitada, className="prisma-av-max"),
                    html.Div(id="config-jornada-capacidad", className="prisma-av-capacity"),
                ], className="prisma-av-capacity-row"),
                html.Small("Las visitas confirmadas conservan su horario. No se guardarán cambios que alteren sus compromisos.", className="solar-nota-auxiliar d-block"),
                html.Div([action("restablecer-jornada", "new", "Restablecer valores", "secondary", outline=True), action("guardar-jornada", "new", "Guardar", "success")], className="prisma-av-form-actions"),
            ], className="prisma-av-form"),
        ]
    if kind == "bloquear-jornada":
        return "Bloqueos y feriados", [
            html.Div([
                html.Div([
                    field("j-fecha", "Fecha", str(hoy()), "date"),
                    field("jornada", "Jornada", "Día completo", options=opciones_jornadas(["Día completo", *VENTANAS]), searchable=False),
                ], className="prisma-av-form-grid"),
                html.Div([
                    field("j-bloqueo", "Acción", "Bloquear", options=options(["Bloquear", "Desbloquear", "Habilitar feriado", "Restablecer feriado"]), searchable=False),
                ], className="prisma-av-block-action"),
                html.Small("Habilitar feriado levanta únicamente el bloqueo por feriado nacional para la fecha y jornada elegidas; no anula otros bloqueos. Usar solo si corresponde legal y operativamente.", className="solar-nota-auxiliar d-block"),
                html.Div([action("guardar-bloqueo", "new", "Guardar", "success")], className="prisma-av-form-actions"),
            ], className="prisma-av-form"),
        ]
    return None


def accion_jornada(con, kind, key, f):
    esquema(con)
    if kind == 'simular-conectividad':
        from services.recuperacion_simulada import simular_restablecimiento_remoto
        simular_restablecimiento_remoto(con,int(key))
        return {'kind':'resultado-solicitud','key':str(key)}, 'Restablecimiento sintético iniciado. Se verificará la recuperación con nuevas mediciones.'
    if kind == "editar-solicitud":
        editar_solicitud(
            con,
            int(key),
            f.get("j-fecha"),
            f.get("jornada"),
            f.get("j-duracion"),
            f.get("j-motivo"),
            f["j-canal"],
            justificacion=f.get("j-excepcion"),
        )
        return {
            "kind": "respuesta-jornada",
            "key": key,
        }, "Solicitud actualizada. Comunica los cambios al cliente."
    if kind == "cancelar-solicitud":
        cancelar_solicitud(con, int(key), f.get("j-nota"))
        return {
            "kind": "resultado-solicitud",
            "key": key,
        }, "Solicitud cancelada; se conserva el historial."
    if kind == "ampliar-visita":
        vid, ids = key.split("|", 1)
        sid = ampliar_visita(
            con, vid, ids.split(","), f.get("j-duracion"), f["j-canal"], justificacion=f.get("j-excepcion")
        )
        return (
            {"kind": "respuesta-jornada", "key": str(sid)},
            "Ampliación preparada. La visita original se conserva hasta recibir aceptación.",
        )
    if kind == "crear-remota":
        sid = iniciar(
            con,
            f["j-cliente"],
            key.split(","),
            True,
            None,
            None,
            None,
            "",
            f["j-canal"],
        )
        return {
            "kind": "respuesta-jornada",
            "key": str(sid),
        }, "Gestión remota preparada; no reserva una visita."
    if kind == "crear-jornada":
        aid, old = key.split("|")
        cid = f.get("jp-cliente", f.get("j-cliente"))
        if not cid:
            raise ValueError("Selecciona un cliente.")
        if old:
            r = con.execute(
                "SELECT id_cliente FROM agenda WHERE id_visita=?", (old,)
            ).fetchone()
            if not r or r[0] != cid:
                raise ValueError("No se puede cambiar el cliente de una visita.")
        sid = iniciar(
            con,
            cid,
            aid.split(",") if aid else [],
            False,
            f.get("jp-fecha", f.get("j-fecha")),
            f.get("jp-jornada", f.get("jornada")),
            f.get("jp-duracion", f.get("j-duracion")),
            f.get("j-motivo") or "Visita técnica",
            f["j-canal"],
            old or None,
            justificacion=f.get("j-excepcion"),
            motivo_manual=bool(f.get("j-motivo") and f["j-motivo"] != f.get("j-motivo-original", "Visita técnica") and not aid),
        )
        return {
            "kind": "respuesta-jornada",
            "key": str(sid),
        }, "Solicitud guardada. Pendiente de contacto."
    if kind == "registrar-envio":
        registrar_envio(
            con,
            int(key),
            f.get("com-destino"),
            f.get("com-asunto"),
            f.get("com-mensaje"),
        )
        return {
            "kind": "respuesta-jornada",
            "key": str(key),
        }, "Envío registrado por el técnico; pendiente de respuesta."
    if kind == "resolver-jornada":
        if not f.get("j-respuesta"):
            raise ValueError("Selecciona la respuesta del cliente.")
        canal_visual=f.get("j-canal-visual") or solicitud_pendiente(con,int(key))["canal"]
        if canal_visual=="Correo" and not f.get("j-canal-respuesta"):
            raise ValueError("Selecciona el medio por el que respondió el cliente.")
        vid = resolver(
            con,
            int(key),
            f["j-respuesta"],
            f.get("j-nota"),
            canal_contacto=f.get("j-canal-respuesta") or canal_visual,
            destino_confirmacion=f.get("j-confirmacion-destino") if f["j-respuesta"]=="Aceptada" else None,
        )
        if f["j-respuesta"] == "Solicita otra fecha o jornada":
            return {"kind":"editar-solicitud","key":key}, "Resultado registrado. Propón una nueva ventana de atención."
        if f["j-respuesta"] == "Sin respuesta":
            return {"kind":"respuesta-jornada","key":key}, "Intento registrado. La solicitud sigue pendiente."
        return {"kind": "resultado-solicitud", "key": key}, "Respuesta registrada." + (
            " Visita confirmada." if vid else ""
        )
    if kind in ("guardar-jornada", "restablecer-jornada"):
        guardar_configuracion_semanal(con, f["j-dia"], f["config-jornada"],
            jornada_habilitada_formulario(f.get("j-activa")), f.get("j-inicio"), f.get("j-fin"), f.get("j-max"),
            restablecer=kind=="restablecer-jornada")
        return None, "Configuración por defecto restablecida." if kind=="restablecer-jornada" else "Disponibilidad guardada."
    if kind == "guardar-bloqueo":
        cambiar_bloqueo(con, f["j-fecha"], f["jornada"], f["j-bloqueo"])
        return None, "Bloqueo actualizado."
    raise ValueError("Acción desconocida.")


# ---------- Vista y callbacks de página ----------

def registrar_callbacks_pagina(app):
    # Los selectores son exclusivos del modal semanal; cargar datos al cambiar día/jornada.
    @app.callback(
        Output({"type":"field","name":"j-activa"}, "value"),
        Output({"type":"field","name":"j-inicio"}, "value"),
        Output({"type":"field","name":"j-fin"}, "value"),
        Output({"type":"field","name":"j-max"}, "value"),
        Output({"type":"field","name":"j-inicio"}, "options"),
        Output({"type":"field","name":"j-fin"}, "options"),
        Input({"type":"field","name":"j-dia"}, "value"),
        Input({"type":"field","name":"config-jornada"}, "value"),
    )
    def cargar_configuracion(dia, jornada):
        if dia is None or jornada not in VENTANAS: return (no_update,)*6
        with connection() as con:
            activa, ini, fin, maxv = configuracion_semanal(con,int(dia),jornada)
        horas = opciones_hora_semanal(jornada)
        return ["Sí"] if activa else [], ini, fin, maxv, horas, horas

    @app.callback(
        Output("config-jornada-limite", "children"),
        Output("config-jornada-capacidad", "children"),
        Output("config-jornada-horarios", "hidden"),
        Output("config-jornada-maximo", "hidden"),
        Input({"type":"field","name":"config-jornada"}, "value"),
        Input({"type":"field","name":"j-activa"}, "value"),
        Input({"type":"field","name":"j-inicio"}, "value"),
        Input({"type":"field","name":"j-fin"}, "value"),
        Input({"type":"field","name":"j-max"}, "value"),
    )
    def resumen_configuracion(j, activa, ini, fin, maxv):
        limite = "La Jornada AM debe terminar a más tardar a las 13:00." if j=="Mañana" else "La Jornada PM debe comenzar a partir de las 14:00."
        if not jornada_habilitada_formulario(activa):
            return limite, "Jornada no habilitada para el agendamiento habitual.", True, True
        try:
            a,b=map(minutes,(ini,fin))
            valido=a<b and (b<=780 if j=="Mañana" else a>=840) and maxv is not None and 1<=float(maxv)<=10 and int(maxv)==float(maxv)
        except (ValueError,TypeError): valido=False
        if not valido: return limite, html.Span("Horario o máximo de visitas incompatible. Revisa los valores.", className="text-danger"), False, False
        return limite, [html.Strong(f"{b-a} min · Máximo {int(maxv)} visitas"), html.Small("Sujeto a duración, traslados y margen operativo.", className="solar-nota-auxiliar d-block")], False, False

    # La señal de Gmail cambia después de confirmar la transacción SQLite.
    # ALL permite que no exista ningún listado cuando se está en otra vista.
    listado_id = {"type": "agenda-solicitudes-listado", "key": ALL}

    @app.callback(
        Output(listado_id, "children"),
        Input("gmail-version", "data"),
        Input(listado_id, "id"),
    )
    def refrescar_solicitudes(version, listados):
        # También releer al montar la pestaña, por si Gmail respondió mientras
        # el usuario estaba consultando otra sección. No tocar los modales.
        if not listados:
            return []
        contenido = solicitudes()
        return [contenido for _ in listados]


def page_agenda(section="cal", fecha_inicial=None, clave_navegacion=None, modo_inicial="Mes"):
    from uuid import uuid4
    clave = clave_navegacion or str(uuid4())
    section = "cal" if section == "confirmed" else section
    fecha_inicial = str(to_date(fecha_inicial) or hoy())
    return [dcc.Store(id="agenda-nav-context", data=dict(clave=clave,fecha=fecha_inicial,modo=modo_inicial,section=section)),
        title("Agenda", "Coordina ventanas de atención y capacidad de trabajo."), dcc.Tabs(id="agenda-tabs", value=section, persistence=clave, persistence_type="memory", children=[
        dcc.Tab(label="Calendario", value="cal", children=page_calendar(fecha_inicial, clave, modo_inicial)),
        dcc.Tab(label="Solicitudes", value="contacts", children=html.Div(
            solicitudes(), id={"type": "agenda-solicitudes-listado", "key": "principal"}
        )),
        dcc.Tab(label="Disponibilidad", value="availability", children=disponibilidad()),
    ])]
