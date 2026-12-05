from services.capacidad_jornadas import etiqueta_visita
from services.prioridad_operativa import clase_atencion, casos_operativos, ordenar_grupos, contexto_operativo, situacion, estado_historico
"""Recomendaciones orientadas a acciones, con revisión individual de alertas."""

from dash import dcc, html
import pandas as pd
import dash_bootstrap_components as dbc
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
from services.perfiles import direccion
from services.formatos import fmt
from services.fechas import hoy
from services.gestion_recomendaciones import (
    casos,
    detectar,
    criterio_actual,
    vista_previa,
)

from dash import Input
from dash import Output
from dash import State
from services.gestion_recomendaciones import aplicar_criterio
from dash import ctx
from dash import no_update

CATEGORIAS = [
    ("Todas", "todas"),
    ("Problemas técnicos", "tecnico"),
    ("Casos preventivos", "preventivo"),
    ("Revisión urgente", "urgente"),
    ("Verificación remota", "remota"),
    ("Evaluar intervención", "evaluar"),
    ("Mantención preventiva", "mantencion"),
    ("Intervención conjunta", "conjunta"),
]
PREVENTIVAS = {"Mantención vencida", "Mantención próxima"}


def accion_integrada(tipos):
    tipos = set(tipos)
    preventiva = bool(tipos & PREVENTIVAS)
    if "Interrupción de generación" in tipos:
        return "urgente", "Coordinar una revisión técnica urgente." + (
            " Evaluar también la mantención preventiva." if preventiva else ""
        )
    if "Sin comunicación" in tipos:
        return (
            "remota",
            "Verificar conectividad con el cliente antes de decidir una visita."
            + (" Revisar también la mantención pendiente." if preventiva else ""),
        )
    if "Bajo rendimiento" in tipos and preventiva:
        return (
            "conjunta",
            "Evaluar una intervención conjunta: mantención preventiva e inspección del rendimiento.",
        )
    if "Bajo rendimiento" in tipos:
        return (
            "evaluar",
            "Revisar la evolución del rendimiento y evaluar una intervención anticipada.",
        )
    return "mantencion", "Coordinar la mantención preventiva."


def page_recommendations(category="todas"):
    categories = [{"label": label, "value": value} for label, value in CATEGORIAS if value in ("todas", "tecnico", "preventivo")]
    # Conservar los accesos filtrados desde Inicio.
    legacy = {
        "Interrupción de generación": "Interrupción de generación",
        "Sin comunicación": "Sin comunicación",
        "Bajo rendimiento": "Bajo rendimiento",
        "Mantención vencida": "Mantención vencida",
        "Mantención próxima": "Mantención próxima",
    }
    if category in legacy:
        categories.append({"label": legacy[category], "value": category})
    elif category in dict((v, l) for l, v in CATEGORIAS) and category not in [x["value"] for x in categories]:
        categories.append({"label": dict((v, l) for l, v in CATEGORIAS)[category], "value": category})
    elif category not in [x["value"] for x in categories]:
        category = "todas"
    return [
        title(
            "Recomendaciones",
            "Consulta qué necesita atención, qué está agendado y qué requiere seguimiento.",
        ),
        panel(
            [
                dbc.RadioItems(
                    id="rec-status",
                    options=[
                        {"label": "Pendientes", "value": "cola-pendientes"},
                        {"label": "Agendados", "value": "cola-agendados"},
                        {"label": "En seguimiento", "value": "cola-seguimiento"},
                        {"label": "Historial", "value": "cola-historial"},
                    ],
                    value="cola-pendientes",
                    inline=True,
                    labelStyle={"marginRight": "20px"},
                ),
                html.Small("Agendados incluye visitas confirmadas y visitas pendientes de registrar resultado. Las propuestas sin confirmar permanecen en Pendientes.", className="muted d-block mt-2"),
                dbc.Row([
                    dbc.Col([dbc.Label("Tipo de atención"), dcc.Dropdown(id="rec-type", options=categories, value=category, searchable=False, clearable=False)], md=6),
                    dbc.Col([dbc.Label("Buscar cliente"), dbc.Input(id="rec-search", type="search", placeholder="Nombre, apellido o comuna", debounce=True, persistence=True, persistence_type="memory")], md=6),
                ], className="g-2 mt-2"),
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                dbc.Label("Ordenar por"),
                                dcc.Dropdown(
                                    id="rec-order",
                                    options=[
                                        {
                                            "label": "Tipo de atención e impacto",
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
                                    persistence=True, persistence_type="memory",
                                    searchable=False,
                                    clearable=False,
                                ),
                            ],
                            md=6,
                        ),
                        dbc.Col(
                            [
                                dbc.Label("Instalaciones por página"),
                                dcc.Dropdown(
                                    id="rec-size",
                                    options=[
                                        {"label": str(n), "value": n}
                                        for n in (5, 10, 20, 50)
                                    ],
                                    value=5,
                                    persistence=True, persistence_type="memory",
                                    searchable=False,
                                    clearable=False,
                                ),
                            ],
                            md=3,
                        ),
                    ],
                    className="g-2 mt-2 mb-3",
                ),
                html.Div(id="rec-content"),
                dbc.Pagination(
                    id="rec-page",
                    active_page=1,
                    max_value=1,
                    first_last=True,
                    previous_next=True,
                    className="mt-3 mb-0",
                ),
            ]
        ),
    ]


def recommendations_content(criterion, status, category="todas", page=1, size=5, search=None):
    contexto = contexto_operativo()
    a = casos_operativos(criterion, status, contexto=contexto)
    if a.empty:
        return empty("No hay recomendaciones en esta vista."), 1, 1
    if search and str(search).strip():
        import unicodedata
        def normal(x):
            return ''.join(c for c in unicodedata.normalize('NFD',str(x).casefold()) if not unicodedata.combining(c))
        query=normal(search).split()
        a=a[a.apply(lambda r: all(q in normal(f"{r.nombre_completo} {r.comuna}") for q in query),axis=1)]
    groups = []
    for iid, g in a.groupby("id_instalacion", sort=False):
        tipos = set(g.tipo_alerta)
        action_type, advice = accion_integrada(tipos)
        if category == "tecnico":
            match = g.origen.eq("Monitoreo energético").any()
        elif category == "preventivo":
            match = bool(tipos & PREVENTIVAS)
        elif category in dict((v,l) for l,v in CATEGORIAS):
            match = category == "todas" or category == action_type
        else:
            match = category in tipos
        if match:
            groups.append((iid,g,action_type,advice))
    if not groups:
        return empty("No hay recomendaciones para esta vista."), 1, 1
    groups = ordenar_grupos(groups, criterion)
    size = int(size) if str(size) in ("5", "10", "20", "50") else 5
    pages = max(1, (len(groups)+size-1)//size)
    page = max(1,min(int(page or 1),pages))
    rows = []
    for iid,g,_,advice in groups[(page-1)*size:page*size]:
        r=g.iloc[0]
        _,tipo,razon=clase_atencion(g.tipo_alerta)
        op=situacion(g,contexto)
        rows.append([
            html.Div([link_cliente(r.id_cliente,r.nombre_completo,'cola-'+iid),html.Small(r.comuna,className='d-block muted')]),
            html.Div([html.Strong(tipo,style={'color': {'Interrupción':'#b83d35','Pérdida comprobada':'#925a12','Verificación remota':'#365a76'}.get(tipo,'#43574e')}),html.Small(' / '.join(dict.fromkeys(g.tipo_alerta)),className='d-block muted')]),
            html.Div([html.Strong(fmt(r.deficit_7d,1,' kWh') if r.dias_validos else 'Sin datos'),html.Small(f'{r.dias_validos}/7 días con datos',className='d-block muted')]),
            html.Div([html.Strong(' / '.join(dict.fromkeys(estado_historico(x, contexto) for _, x in g.iterrows())) if status=='cola-historial' else op['estado']),html.Small(op['antecedente'],className='d-block muted') if op['antecedente'] and status!='cola-historial' else html.Small('Consulta histórica' if status=='cola-historial' else razon,className='d-block muted')]),
            opener('caso-integrado',f"{r.id_cliente}|{category}|{','.join(g.id_alerta.astype(str))}",'Revisar caso',color='success',outline=True),
        ])
    return [
        html.P(f"{len(groups)} instalaciones · {sum(len(g) for _,g,_,_ in groups)} casos (incluye asociados) · página {page} de {pages}" + (f" · {sum(int(g.origen.eq('Monitoreo energético').sum()) for _,g,_,_ in groups)} problemas técnicos" if category=="tecnico" else f" · {sum(int(g.tipo_alerta.isin(PREVENTIVAS).sum()) for _,g,_,_ in groups)} preventivos" if category=="preventivo" else ""),className='muted mb-2'),
        html.Small('Orden operativo propuesto: interrupción registrada, pérdida comprobada, verificación remota y preventivas. La falta de comunicación requiere contacto pronto; no demuestra pérdida de generación. Dentro de cada grupo se prioriza el déficit registrado.',className='muted d-block mb-2') if criterion=='tecnico' else html.Div(),
        table(['Cliente','Tipo de atención / problemas','Déficit · 7 días','Gestión y criterio','Acción'],rows),
    ], page, pages


def vista_caso_integrado(key):
    cid, category, ids = key.split('|',2)
    a=pd.concat([casos_operativos(estado='todas'),casos(gestion='historial_operativo')]).drop_duplicates('id_alerta')
    g=a[a.id_cliente.eq(cid)&a.id_alerta.isin(ids.split(','))]
    if g.empty:
        return 'Caso no disponible', empty('El caso ya no está disponible. Vuelve al listado.')
    r=g.iloc[0]; iid=r.id_instalacion
    contexto = contexto_operativo()
    from services.prioridad_operativa import categoria_operativa
    historico = all(categoria_operativa(x, contexto)=='cola-historial' for _,x in g.iterrows())
    _,advice=accion_integrada(g.tipo_alerta)
    _,tipo,razon=clase_atencion(g.tipo_alerta)
    op=situacion(g,contexto)
    evidencias=[]
    for x in g.itertuples():
        gestion = 'Por recoordinar' if str(x.id_alerta) in op['reintentos'] else x.gestion
        evidencias.append([x.tipo_alerta,x.descripcion,pd.Timestamp(x.fecha_deteccion).strftime('%d/%m/%Y'),f'{x.estado} / {gestion}',opener('evidencia-alerta',x.id_alerta,'Ver evidencia',outline=True)])
    actions=[opener('analisis-caso',f'{cid}|{category}|{ids}','Análisis energético',color='success',outline=True),opener('pauta-tecnica',f'{cid}|rec|{ids}','Ver pauta técnica',outline=True)]
    if r.get('estado_cliente') == 'Inactivo':
        actions=actions[1:]
    activos=g[g.estado.eq('Activa') & ~g.gestion.isin(['Descartada','Atendida'])] if not historico else g.iloc[0:0]
    if op['pendientes'] and not activos.empty:
        actions.append(opener('respuesta-jornada',op['pendientes'][0]['id'],'Continuar solicitud',color='success'))
    elif op['todos'] <= op['cubiertos']:
        pass
    elif not op['visitas'] and not activos.empty and op['estado']!='En seguimiento energético':
        actions.append(opener('contact',f"{cid}|Correo||recomendaciones|{','.join(activos.id_alerta.astype(str))}",'Proponer nueva fecha' if op['ultima'] else 'Coordinar atención',color='success'))
    visits=[html.Div([html.Span(f"{pd.Timestamp(v.fecha):%d/%m/%Y} · {etiqueta_visita(v.id_visita,v.hora)} · {v.motivo} — {len(cover)}/{len(op['todos'])} casos vinculados"), opener('visita-detalle',f'{v.id_visita}|caso','Ver visita',outline=True,className='ms-2')],className='mb-2') for v,cover in op['visitas'] if cover or not historico]
    if visits and not historico and not op['todos'] <= op['cubiertos']:
        visits.append(html.Small('Hay una visita cuyo alcance no incluye todos estos casos. Revisa la duración y confirma la ampliación con el cliente.',className='text-warning d-block'))
        if not op['pendientes'] and not activos.empty:
            for v,cover in op['visitas']:
                missing=set(activos.id_alerta.astype(str))-cover
                if missing and v.estado_temporal!='Pendiente de registrar resultado':
                    visits.append(opener('ampliar-visita',f"{v.id_visita}|{','.join(sorted(missing))}",'Ampliar alcance de visita','success',className='mt-2'))
    return 'Revisar instalación',[
        html.H4(link_cliente(cid,r.nombre_completo,'caso-integrado')),
        link_direccion(iid,direccion(r.calle,r.numero_sintetico,r.comuna),'caso-integrado'),
        html.Div([html.H6('Diagnóstico operativo',className='solar-op-heading'),html.Div([html.Div([html.Small('Tipo de atención'),html.H6(tipo)]),html.Div([html.Small('Déficit registrado · 7 días'),html.Strong(fmt(r.deficit_7d,1,' kWh') if r.dias_validos else 'Sin datos')]),html.Div([html.Small('Disponibilidad de datos'),html.Strong(f'{r.dias_validos}/7 días')])],className='solar-op-metrics'),html.P('Antecedentes del caso cerrado.' if historico else razon if op['estado']!='En seguimiento energético' else 'Evaluar la recuperación con evidencia, sin confundir el retiro del episodio con una reparación comprobada.',className='solar-op-explain')],className='solar-op-panel'),
        html.H6('Evidencia técnica',className='solar-op-section'),table(['Problema','Evidencia','Detección','Estado técnico / gestión','Detalle'],evidencias),
        html.Div([html.H6('Acción recomendada'),html.P('Consulta histórica; no requiere una nueva gestión desde este caso.' if historico else 'Verificar la evolución energética antes de decidir otra intervención.' if op['estado']=='En seguimiento energético' else advice)],className='solar-op-advice'),
        html.Div([html.H6('Situación operativa'),html.P(' / '.join(dict.fromkeys(estado_historico(x, contexto) for _,x in g.iterrows())) if historico else op['estado'])],className='solar-op-status'),
        html.P(op['antecedente'],className='muted') if op['antecedente'] else html.Div(),
        opener('resultado-solicitud',op['ultima']['id'],'Ver gestión anterior',outline=True) if op['ultima'] else html.Div(),*visits,
        html.Div(actions,className='d-flex flex-wrap gap-2 mt-3'),
    ]


def exploration_panel():
    loss, days = criterio_actual()
    return panel(
        [
            html.H5("Configuración avanzada del detector"),
            html.P(
                "Cambia la sensibilidad de la detección de bajo rendimiento. Los criterios de interrupción y pérdida de comunicación no cambian.",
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
                                value=loss,
                                marks={5: "5%", 15: "15%", 25: "25%", 40: "40%"},
                            ),
                        ],
                        md=6,
                    ),
                    dbc.Col(
                        [
                            dbc.Label("Duración mínima"),
                            dcc.RadioItems(
                                id="expl-days",
                                options=[
                                    {"label": f"{i} días", "value": i}
                                    for i in [2, 3, 5, 7]
                                ],
                                value=days,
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
            dbc.Button(
                "Aplicar criterio a recomendaciones",
                id="expl-apply",
                color="success",
                n_clicks=0,
            ),
            dcc.ConfirmDialog(
                id="expl-confirm",
                message="¿Aplicar el criterio a los casos activos de bajo rendimiento? Se conservará el historial de decisiones.",
            ),
            html.Div(id="expl-feedback", className="mt-2"),
        ],
        "mt-3",
    )


def exploration_content(loss, days):
    current_loss, current_days = criterio_actual()
    result = [
        html.P(
            f"Criterio vigente: {current_loss:g}% de pérdida / {current_days} días consecutivos."
        ),
        html.P(
            f"Con el criterio propuesto se detectará bajo rendimiento cuando la producción sea positiva pero inferior al {100 - float(loss):g}% de la esperada durante {days} días consecutivos con energía esperada de al menos 1 kWh."
        ),
        html.Small(
            "El criterio inicial (15%, 3 días) es un supuesto operativo; su calibración aún debe evaluarse.",
            className="muted d-block mb-3",
        ),
    ]
    if float(loss) == current_loss and int(days) == current_days:
        return result + [
            html.P(
                "No has modificado el criterio vigente. No hay cambios que aplicar.",
                className="muted",
            )
        ]
    old, new = vista_previa(loss, days)
    clients = read("clientes").set_index("id_instalacion")
    added, removed = new.keys() - old.keys(), old.keys() - new.keys()
    rows = []
    for label, keys in [
        ("Incorporado / revisado", added),
        ("Retirado por criterio", removed),
    ]:
        for i, key in enumerate(sorted(keys)):
            iid, start, det = key
            if iid not in clients.index:
                continue
            c = clients.loc[iid]
            rows.append(
                [
                    link_cliente(
                        c.id_cliente, c.nombre_completo, f"preview-{label}-{i}"
                    ),
                    label,
                    start,
                    det,
                ]
            )
    return result + [
        html.H6("Consecuencias al cierre del historial"),
        html.P(
            f"{len(added)} incorporados o revisados · {len(removed)} retirados · {len(new.keys() & old.keys())} sin cambios."
        ),
        table(["Cliente", "Cambio", "Inicio", "Detección"], rows)
        if rows
        else empty("El cambio no afecta los casos vigentes."),
        html.Small(
            "Retirar un caso por cambio de criterio no demuestra recuperación energética.",
            className="muted d-block mb-3",
        ),
    ]


# ---------- Vista y callbacks de página ----------

def registrar_callbacks_pagina(app):
    @app.callback(
        Output("rec-content", "children"),
        Output("rec-page", "active_page"),
        Output("rec-page", "max_value"),
        Input("rec-order", "value"),
        Input("rec-status", "value"),
        Input("rec-type", "value"),
        Input("rec-page", "active_page"),
        Input("rec-size", "value"),
        Input("rec-search", "value"),
    )
    def filter_recommendations(criterion, status, category, page, size, search):
        if ctx.triggered_id != "rec-page":
            page = 1
        return recommendations_content(criterion, status, category, page, size, search)

    @app.callback(
        Output("expl-content", "children"),
        Input("expl-loss", "value"),
        Input("expl-days", "value"),
        Input("expl-feedback", "children"),
    )
    def filter_exploration(loss, days, feedback):
        return exploration_content(loss, days)

    @app.callback(
        Output("expl-confirm", "displayed"),
        Input("expl-apply", "n_clicks"),
        prevent_initial_call=True,
    )
    def confirm_criterion(n):
        return bool(n)

    @app.callback(
        Output("expl-feedback", "children"),
        Input("expl-confirm", "submit_n_clicks"),
        State("expl-loss", "value"),
        State("expl-days", "value"),
        prevent_initial_call=True,
    )
    def save_criterion(n, loss, days):
        if not n:
            return no_update
        try:
            added, removed = aplicar_criterio(loss, days)
            return dbc.Alert(
                f"Criterio guardado. {added} incorporados, {removed} retirados. Consulta Recomendaciones.",
                color="success",
            )
        except Exception as e:
            return dbc.Alert(str(e), color="danger")
