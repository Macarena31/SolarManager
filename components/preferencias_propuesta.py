"""Vista y callbacks exclusivos del formulario de nueva propuesta."""
from services.nomenclatura_jornadas import preferencia_visible, jornada_visible
from services.capacidad_jornadas import ventana, opciones_fecha

from dash import html, dcc, callback, Input, Output, State, no_update, ctx
import dash_bootstrap_components as dbc
from database import connection, get_client
from components.comunes import aviso_operativo
from services.capacidad_jornadas import duracion_cliente
from services.capacidad_jornadas import evaluar_jornada, sugerir_jornada, capacidad, esquema, VENTANAS
from services.fechas import to_date, fecha_visible, hoy
from components.calendario import detalle_jornada


def fid(name):
    return {"type": "date-field" if name == "jp-fecha" else "field", "name": name}


DIAS_SEMANA = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")


def contenido_preferencias(con, cid, fecha, jornada, duracion, anterior=None):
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
    ok, detalle = evaluar_jornada(con, c, fecha, jornada, duracion, anterior)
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
    if not ok and fecha:
        alternativa = sugerir_jornada(
            con, c, fecha, duracion, jornada, anterior, dias=14
        )
        if alternativa:
            from services.fechas import to_date

            d, j = alternativa
            dia = to_date(d)
            _, inicio, fin, _ = ventana(con, dia, j)
            texto = f"Sugerencia: {DIAS_SEMANA[dia.weekday()]} {dia:%d/%m/%Y} · {jornada_visible(j,inicio=inicio,fin=fin)}"
            return items, texto, {"display": "flex"}
        items.append(
            html.Small(
                "Sin alternativa compatible en los próximos 14 días desde la fecha elegida.",
                className="solar-nota-auxiliar solar-propuesta-nota",
            )
        )
    return items, "", oculto


def bloque_preferencias(
    con, cid, fecha, jornada, duracion, anterior=None, conservar_jornada=False
):
    contenido, texto, estilo = contenido_preferencias(
        con, cid, fecha, jornada, duracion, anterior
    )
    return [
        dcc.Store(
            id="propuesta-preferencias-contexto",
            data={
                "cid": cid,
                "anterior": anterior,
                "conservar_jornada": conservar_jornada,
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
                                className="btn btn-link btn-sm text-success p-0 align-baseline",
                                style={"fontSize": "inherit"},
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
        dbc.Modal(
            [dbc.ModalHeader(dbc.ModalTitle("Agenda del día"), className="solar-consulta-agenda-header"),
             dbc.ModalBody(className="solar-consulta-agenda-body")],
            id="propuesta-agenda-modal", is_open=False, size="lg",
            scrollable=True, centered=True, backdrop="static", keyboard=False,
        ),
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
    prevent_initial_call=True,
)
def cambiar_cliente_propuesta(cid, clicks, fecha, jornada, duracion_actual, contexto):
    contexto = contexto or {}
    if ctx.triggered_id == "propuesta-aplicar-sugerencia":
        if not clicks or not cid or not fecha:
            return (no_update,) * 4
        with connection() as con:
            c = get_client(cid, con)
            opcion = sugerir_jornada(
                con,
                c,
                fecha,
                duracion_actual,
                jornada,
                contexto.get("anterior"),
                dias=14,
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
                con, c, fecha, duracion, jornada, contexto.get("anterior")
            )
        )
    return no_update, opcion[1] if opcion else no_update, duracion, actualizado


@callback(
    Output("propuesta-preferencias-vista", "children"),
    Output("propuesta-sugerencia-texto", "children"),
    Output("propuesta-sugerencia-fila", "style"),
    Input(fid("jp-cliente"), "value"),
    Input(fid("jp-fecha"), "date"),
    Input(fid("jp-jornada"), "value"),
    Input(fid("jp-duracion"), "value"),
    State("propuesta-preferencias-contexto", "data"),
)
def actualizar_preferencias_propuesta(cid, fecha, jornada, duracion, contexto):
    with connection() as con:
        anterior = (contexto or {}).get("anterior")
        return contenido_preferencias(con, cid, fecha, jornada, duracion, anterior)


@callback(Output(fid("jp-jornada"), "options"), Input(fid("jp-fecha"), "date"))
def opciones_jornada_propuesta(fecha):
    with connection() as con:
        return opciones_fecha(con, fecha)


@callback(
    Output("propuesta-agenda-modal", "is_open"),
    Output("propuesta-agenda-modal", "children"),
    Input("propuesta-consultar-agenda", "n_clicks"),
    State(fid("jp-fecha"), "date"),
    State(fid("jp-jornada"), "value"),
    State(fid("jp-cliente"), "value"),
    State(fid("jp-duracion"), "value"),
    State("propuesta-preferencias-contexto", "data"),
    prevent_initial_call=True,
)
def consultar_agenda_propuesta(clicks, fecha, jornada, cid, duracion, contexto):
    """Consulta local: no cambia contexto, revisión ni campos de la propuesta."""
    if not clicks:
        return no_update, no_update
    d = to_date(fecha)
    if d is None:
        titulo, contenido = "Agenda del día", [html.P("Selecciona una fecha válida en la propuesta.")]
    else:
        titulo = "Agenda · " + fecha_visible(d)
        contenido = [html.Small("Consulta de solo lectura. Cierra esta ventana para continuar la propuesta.", className="solar-nota-auxiliar solar-consulta-intro"),
                     *detalle_jornada(d, scope="consulta-propuesta", solo_consulta=True)]
        if cid and jornada in VENTANAS:
            with connection() as con:
                esquema(con)
                anterior = (contexto or {}).get("anterior")
                cliente = get_client(cid, con)
                ok, detalle = evaluar_jornada(con, cliente, d, jornada, duracion, anterior)
                partes = [html.H6("Impacto de la propuesta · " + jornada_visible(jornada), className="solar-op-heading"),
                          html.Div(detalle, className="solar-propuesta-resultado text-success" if ok else "solar-propuesta-resultado text-warning")]
                try:
                    n = int(duracion) if duracion is not None else duracion_cliente(cliente)
                    if not 30 <= n <= 480:
                        raise ValueError("Duración fuera del rango permitido (30–480 min).")
                    actual = capacidad(con, d, jornada, exclude=anterior)
                    # Solo para cuantificar capacidad: no autoriza excepciones ni modifica datos.
                    proy = capacidad(con, d, jornada, cid, n, anterior,
                                    excepciones=("preferencia_jornada", "preferencia_dia"))
                    usados = proy["total"] - proy["libre"]
                    partes.append(html.Div([
                        html.Div([html.Small("Capacidad requerida"), html.Strong(f"{usados}/{proy['total']} min")]),
                        html.Div([html.Small("Traslado adicional"), html.Strong(f"{proy['traslado']-actual['traslado']} min")]),
                        html.Div([html.Small("Exceso estimado" if proy['libre'] < 0 else "Saldo estimado"), html.Strong(f"{abs(proy['libre'])} min")]),
                    ], className="solar-op-metrics"))
                    partes.append(html.Small(f"Visitas proyectadas: {proy['n']}/{proy['max_visitas']}. Intervenciones {proy['trabajo']} · Traslados {proy['traslado']} · Margen {proy['margen']} min. "
                                            + ("La visita anterior se excluye del cálculo proyectado. " if anterior else "")
                                            + "El cálculo no autoriza excepciones ni reserva capacidad.", className="solar-nota-auxiliar solar-op-explain"))
                except (ValueError, TypeError) as exc:
                    partes.append(html.Small(str(exc), className="solar-nota-auxiliar solar-op-explain"))
                contenido.append(html.Div(partes, className="solar-op-panel"))
    return True, [dbc.ModalHeader(dbc.ModalTitle(titulo), close_button=True, className="solar-consulta-agenda-header"),
                  dbc.ModalBody(contenido, className="solar-consulta-agenda-body")]
