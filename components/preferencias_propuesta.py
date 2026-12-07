"""Vista y callbacks exclusivos del formulario de nueva propuesta."""
from services.nomenclatura_jornadas import preferencia_visible, jornada_visible
from services.capacidad_jornadas import ventana, opciones_fecha

from dash import html, dcc, callback, Input, Output, State, no_update, ctx
from database import connection, get_client
from components.comunes import aviso_operativo
from services.capacidad_jornadas import duracion_cliente
from services.capacidad_jornadas import evaluar_jornada, sugerir_jornada


def fid(name):
    return {"type": "date-field" if name == "jp-fecha" else "field", "name": name}


DIAS_SEMANA = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")


def contenido_preferencias(con, cid, fecha, jornada, duracion, anterior=None):
    oculto = {"display": "none"}
    if not cid:
        return (
            html.Small(
                "Selecciona un cliente para consultar su disponibilidad.",
                className="muted",
            ),
            "",
            oculto,
        )
    c = get_client(cid, con)
    ok, detalle = evaluar_jornada(con, c, fecha, jornada, duracion, anterior)
    items = [
        html.Div(
            [
                html.Strong("Disponibilidad habitual: "),
                preferencia_visible(c.get("disponibilidad_cliente") or "A coordinar"),
            ]
        ),
        html.Div(
            [
                html.Strong("Canal preferido: "),
                c.get("canal_preferido") or "Sin preferencia registrada",
            ]
        ),
        html.Div(detalle, className="text-success mt-1") if ok else aviso_operativo(detalle),
    ]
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
                className="muted d-block mt-1",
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
                html.Div(
                    [
                        html.Span(
                            texto, id="propuesta-sugerencia-texto", className="muted"
                        ),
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
                    className="mt-1 flex-wrap align-items-baseline gap-2",
                    style=estilo,
                ),
            ],
            className="small border rounded p-2 mb-2",
            style={"backgroundColor": "#f3f7f4"},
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
