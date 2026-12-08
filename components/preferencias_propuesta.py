"""Vista y callbacks exclusivos del formulario de nueva propuesta."""
from services.nomenclatura_jornadas import preferencia_visible, jornada_visible
from services.capacidad_jornadas import ventana, opciones_fecha

from dash import html, dcc, callback, Input, Output, State, no_update, ctx
from database import connection, get_client
from components.comunes import aviso_operativo
from services.capacidad_jornadas import duracion_cliente
from services.capacidad_jornadas import evaluar_jornada, sugerir_jornada, optimizar_jornadas, capacidad, esquema, VENTANAS
from services.fechas import to_date, fecha_visible, hoy
from components.calendario import detalle_jornada


def fid(name):
    return {"type": "date-field" if name == "jp-fecha" else "field", "name": name}


DIAS_SEMANA = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")


def inicio_busqueda(fecha, fecha_base):
    """La selección manual no desplaza el horizonte de la recomendación."""
    return max(to_date(fecha_base) or to_date(fecha) or hoy(), hoy())


def duracion_valida(valor):
    """Un campo vacío o incompleto no debe sugerir con una duración diferente."""
    try:
        return valor is not None and not isinstance(valor, bool) and int(valor) == float(valor) and 30 <= int(valor) <= 480
    except (TypeError, ValueError, OverflowError):
        return False


def contenido_preferencias(con, cid, fecha, jornada, duracion, anterior=None, *, fecha_base=None, jornada_base=None, motivo=None):
    oculto = {"display": "none"}
    if not cid:
        return (
            html.Small(
                "Selecciona un cliente para consultar su disponibilidad.",
                className="solar-nota-auxiliar",
            ),
            "",
            oculto,
        )
    c = get_client(cid, con)
    ok, detalle = (evaluar_jornada(con, c, fecha, jornada, duracion, anterior)
                   if duracion_valida(duracion) else (False, "Ingresa una duración válida entre 30 y 480 minutos."))
    items = [
        html.Div([
            html.Div([
                html.Strong("Disponibilidad habitual: "),
                preferencia_visible(c.get("disponibilidad_cliente") or "A coordinar"),
            ]),
            html.Div([
                html.Strong("Canal preferido: "),
                c.get("canal_preferido") or "Sin preferencia registrada",
            ]),
        ], className="solar-propuesta-contexto"),
        html.Div(detalle, className="text-success solar-propuesta-resultado") if ok else aviso_operativo(detalle),
    ]
    # Una preventiva parcial no cuantifica por sí sola el tiempo restante.
    parcial = con.execute(
        "SELECT fecha, tipo_mantenimiento FROM mantenimientos "
        "WHERE id_cliente=? AND fecha<=? AND tipo_mantenimiento IN ('Preventivo','Preventiva parcial') "
        "ORDER BY fecha DESC, id_mantenimiento DESC LIMIT 1",
        (cid, str(hoy())),
    ).fetchone()
    if parcial and parcial["tipo_mantenimiento"] == "Preventiva parcial":
        items.append(html.Small(
            f"Última intervención preventiva parcial: {fecha_visible(parcial['fecha'])}. "
            "La duración orientativa corresponde a una preventiva completa; ajusta los minutos si conoces el trabajo restante.",
            className="solar-nota-auxiliar solar-propuesta-nota",
        ))
    if duracion_valida(duracion):
        resultado = optimizar_jornadas(con, c, inicio_busqueda(fecha, fecha_base), duracion,
                                        jornada_base or jornada, anterior, dias=14, motivo=motivo)
        if resultado:
            m = resultado['mejor']
            actual = str(to_date(fecha)) == m['fecha'] and jornada == m['jornada']
            items.append(html.Div([
                html.Div([
                    html.Strong('Ventana recomendada', className='solar-propuesta-recom-titulo'),
                    html.Span('Seleccionada' if actual else 'Opcional', className='solar-nota-auxiliar'),
                ], className='solar-propuesta-recom-head'),
                html.Div([
                    html.Strong(fecha_visible(m['fecha']), className='text-success'),
                    html.Span(jornada_visible(m['jornada'], inicio=m['inicio'], fin=m['fin'])),
                ], className='solar-propuesta-recom-fecha'),
                html.Small('Según disponibilidad, ubicación y prioridad. Puedes elegir otra fecha.', className='solar-nota-auxiliar'),
            ], className='solar-propuesta-recom'))
            return items, '', ({'display':'flex'} if not actual else oculto)
        items.append(html.Small('No se encontró una ventana compatible en los próximos 14 días del horizonte de búsqueda. Puedes consultar la agenda y elegir otra fecha.', className='solar-nota-auxiliar solar-propuesta-nota'))
    return items, "", oculto


def bloque_preferencias(
    con, cid, fecha, jornada, duracion, anterior=None, conservar_jornada=False, *, fecha_base=None, jornada_base=None, motivo=None
):
    contenido, texto, estilo = contenido_preferencias(
        con, cid, fecha, jornada, duracion, anterior, fecha_base=fecha_base, jornada_base=jornada_base, motivo=motivo
    )
    return [
        dcc.Store(
            id="propuesta-preferencias-contexto",
            data={
                "cid": cid,
                "anterior": anterior,
                "conservar_jornada": conservar_jornada,
                "fecha_base": str(fecha_base or fecha) if fecha else None,
                "jornada_base": jornada_base or jornada,
            },
        ),
        html.Div(
            [
                html.Div(contenido, id="propuesta-preferencias-vista"),
                html.Div([
                    html.Div(
                        [
                            html.Span(texto, id="propuesta-sugerencia-texto"),
                            html.Button(
                                "Usar",
                                id="propuesta-aplicar-sugerencia",
                                n_clicks=0,
                                type="button",
                                className="btn btn-outline-success btn-sm",
                                title="Aplicar la fecha y jornada sugeridas",
                                **{"aria-label": "Aplicar la fecha y jornada sugeridas"},
                            ),
                        ],
                        id="propuesta-sugerencia-fila",
                        className="solar-propuesta-sugerencia flex-wrap align-items-baseline gap-2",
                        style=estilo,
                    ),
                    html.Button(
                        "Consultar agenda",
                        id="propuesta-consultar-agenda", n_clicks=0, type="button",
                        className="btn btn-outline-success btn-sm solar-propuesta-consulta",
                        title="Consultar agenda del día seleccionado",
                    ),
                ], className="solar-propuesta-acciones"),
            ],
            className="solar-propuesta-panel",
        ),
        html.Aside([
            html.Div([
                html.Span("Agenda del día", id="propuesta-agenda-titulo", className="solar-consulta-agenda-titulo"),
                html.Button("×", id="propuesta-agenda-cerrar", type="button", n_clicks=0,
                            className="solar-modal-x solar-consulta-cerrar", title="Cerrar consulta",
                            **{"aria-label": "Cerrar consulta de agenda"}),
            ], className="solar-consulta-agenda-header", tabIndex=0,
               **{"aria-label": "Mover consulta de agenda con las flechas del teclado"}),
            html.Div(id="propuesta-agenda-contenido", className="solar-consulta-agenda-body"),
        ], id="propuesta-agenda-modal", hidden=True, className="solar-consulta-flotante",
           **{"aria-labelledby": "propuesta-agenda-titulo"}),
    ]


@callback(
    Output(fid("jp-fecha"), "date"),
    Output(fid("jp-jornada"), "value"),
    Output(fid("jp-duracion"), "value"),
    Output("propuesta-preferencias-contexto", "data"),
    Input(fid("jp-cliente"), "value"),
    Input("propuesta-aplicar-sugerencia", "n_clicks"),
    State(fid("jp-fecha"), "date"),
    State(fid("jp-jornada"), "value"),
    State(fid("jp-duracion"), "value"),
    State("propuesta-preferencias-contexto", "data"),
    State(fid("j-motivo"), "value"),
    prevent_initial_call=True,
)
def cambiar_cliente_propuesta(cid, clicks, fecha, jornada, duracion_actual, contexto, motivo):
    contexto = contexto or {}
    if ctx.triggered_id == "propuesta-aplicar-sugerencia":
        if not clicks or not cid or not duracion_valida(duracion_actual):
            return (no_update,) * 4
        with connection() as con:
            c = get_client(cid, con)
            opcion = sugerir_jornada(
                con,
                c,
                inicio_busqueda(fecha, contexto.get("fecha_base")),
                duracion_actual,
                contexto.get("jornada_base") or jornada,
                contexto.get("anterior"),
                dias=14, motivo=motivo,
            )
        if not opcion:
            return (no_update,) * 4
        return opcion[0], opcion[1], no_update, no_update
    if cid == contexto.get("cid"):
        return (no_update,) * 4
    actualizado = {**contexto, "cid": cid}
    if not cid:
        return no_update, no_update, None, actualizado
    with connection() as con:
        c = get_client(cid, con)
        duracion = duracion_cliente(c)
        opcion = (
            None
            if contexto.get("conservar_jornada")
            else sugerir_jornada(
                con, c, inicio_busqueda(fecha, contexto.get("fecha_base")), duracion,
                contexto.get("jornada_base") or jornada, contexto.get("anterior"), dias=14, motivo=motivo
            )
        )
    return (opcion[0] if opcion else no_update, opcion[1] if opcion else no_update,
            duracion, actualizado)


@callback(
    Output("propuesta-preferencias-vista", "children"),
    Output("propuesta-sugerencia-texto", "children"),
    Output("propuesta-sugerencia-fila", "style"),
    Input(fid("jp-cliente"), "value"),
    Input(fid("jp-fecha"), "date"),
    Input(fid("jp-jornada"), "value"),
    Input(fid("jp-duracion"), "value"),
    Input(fid("j-motivo"), "value"),
    Input("propuesta-preferencias-contexto", "data"),
)
def actualizar_preferencias_propuesta(cid, fecha, jornada, duracion, motivo, contexto):
    with connection() as con:
        anterior = (contexto or {}).get("anterior")
        return contenido_preferencias(con, cid, fecha, jornada, duracion, anterior, fecha_base=(contexto or {}).get("fecha_base"), jornada_base=(contexto or {}).get("jornada_base"), motivo=motivo)


@callback(Output(fid("jp-jornada"), "options"), Input(fid("jp-fecha"), "date"))
def opciones_jornada_propuesta(fecha):
    with connection() as con:
        return opciones_fecha(con, fecha)


@callback(
    Output("propuesta-agenda-modal", "hidden"),
    Output("propuesta-agenda-titulo", "children"),
    Output("propuesta-agenda-contenido", "children"),
    Input("propuesta-consultar-agenda", "n_clicks"),
    Input("propuesta-agenda-cerrar", "n_clicks"),
    Input(fid("jp-fecha"), "date"),
    Input(fid("jp-jornada"), "value"),
    Input(fid("jp-cliente"), "value"),
    Input(fid("jp-duracion"), "value"),
    Input("propuesta-preferencias-contexto", "data"),
    State("propuesta-agenda-modal", "hidden"),
    prevent_initial_call=True,
)
def consultar_agenda_propuesta(clicks, cerrar, fecha, jornada, cid, duracion, contexto, oculto):
    """Panel no modal y de solo lectura, actualizado al editar la propuesta."""
    disparos = ctx.triggered_prop_ids
    if 'propuesta-agenda-cerrar.n_clicks' in disparos and cerrar:
        return True, no_update, no_update
    abrir = 'propuesta-consultar-agenda.n_clicks' in disparos and clicks
    if not abrir and oculto is not False:
        return (no_update,) * 3
    d = to_date(fecha)
    if d is None:
        titulo, contenido = "Agenda del día", [html.P("Selecciona una fecha válida en la propuesta.")]
    else:
        titulo = "Agenda · " + fecha_visible(d)
        contenido = [html.Small("Consulta rápida de capacidad y visitas de la jornada.", className="solar-nota-auxiliar solar-consulta-intro"),
                     *detalle_jornada(d, scope="consulta-propuesta", solo_consulta=True)]
        if cid and jornada in VENTANAS:
            with connection() as con:
                esquema(con)
                anterior = (contexto or {}).get("anterior")
                cliente = get_client(cid, con)
                ok, detalle = (evaluar_jornada(con, cliente, d, jornada, duracion, anterior)
                               if duracion_valida(duracion) else
                               (False, "Ingresa una duración válida entre 30 y 480 minutos."))
                actual = capacidad(con, d, jornada, exclude=anterior)
                finalizada = actual['temporal'] in ('Finalizada', 'En curso')
                if finalizada:
                    ok, detalle = False, 'Jornada ' + actual['temporal'].lower() + '. Selecciona otra fecha o jornada.'
                partes = [html.H6("Impacto de la propuesta · " + jornada_visible(jornada), className="solar-op-heading"),
                          html.Div(detalle if ok else "No compatible · " + detalle,
                                   className="solar-propuesta-resultado text-success" if ok else "solar-propuesta-resultado text-warning")]
                if duracion_valida(duracion) and not finalizada:
                    try:
                        n = int(duracion)
                        # Proyección informativa: no autoriza excepciones ni reserva capacidad.
                        proy = capacidad(con, d, jornada, cid, n, anterior,
                                        excepciones=("preferencia_jornada", "preferencia_dia"))
                        if proy["ruta_factible"]:
                            usados = proy["total"] - proy["libre"]
                            partes.append(html.Div([
                                html.Span(["Capacidad requerida: ", html.Strong(f"{usados}/{proy['total']} min")]),
                                html.Span(["Traslado adicional: ", html.Strong(f"{proy['traslado']-actual['traslado']} min")])
                                if actual["ruta_factible"] else None,
                            ], className="solar-consulta-impacto-datos solar-nota-auxiliar"))
                        elif proy["km"] is not None and proy["libre"] < 0:
                            partes.append(html.Small(f"Exceso estimado de referencia: {abs(proy['libre'])} min.",
                                                    className="solar-nota-auxiliar solar-consulta-impacto-nota"))
                        if not proy["ruta_factible"] and proy["motivo_ruta"] and proy["motivo_ruta"] != detalle:
                            partes.append(html.Small(proy["motivo_ruta"], className="solar-nota-auxiliar solar-consulta-impacto-nota"))
                    except (ValueError, TypeError) as exc:
                        if str(exc) != detalle:
                            partes.append(html.Small(str(exc), className="solar-nota-auxiliar solar-consulta-impacto-nota"))
                if anterior and not finalizada:
                    partes.append(html.Small("La visita original se excluye de la proyección.",
                                            className="solar-nota-auxiliar solar-consulta-impacto-nota"))
                contenido.append(html.Div(partes, className="solar-op-panel solar-consulta-impacto"))
        contenido.append(html.Small("Consulta informativa. No reserva capacidad ni autoriza excepciones.",
                                    className="solar-nota-auxiliar solar-consulta-pie"))
    return False, titulo, contenido
