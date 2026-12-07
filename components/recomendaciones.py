from services.capacidad_jornadas import etiqueta_visita
from services.prioridad_operativa import clase_atencion, casos_operativos, ordenar_grupos, contexto_operativo, situacion, estado_historico, alertas_activas_clasificadas, categoria_operativa, ESTADOS_ACTIVOS
"""Recomendaciones orientadas a acciones, con revisión individual de alertas."""

from dash import dcc, html
import pandas as pd
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from database import read, connection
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
from services.fechas import hoy, fecha_visible
from services.gestion_recomendaciones import (
    casos,
    detectar,
    criterio_actual,
)

from dash import Input
from dash import Output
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


def accion_situacion(op, consejo, historico=False):
    """Texto orientativo según la gestión actual; no cambia el estado del caso."""
    if historico:
        return 'Consulta histórica; no requiere una nueva gestión desde este caso.'
    estado = op['estado']
    if estado == 'Solicitud pendiente':
        solicitud = next(iter(op['pendientes']), {})
        return ('Revisar la respuesta del cliente y continuar la gestión de la solicitud.'
                if solicitud.get('enviado') else 'Completar el contacto y registrar el envío de la propuesta.')
    return {
        'Intervención programada': 'Preparar la intervención programada.',
        'Pendiente de registrar resultado': 'Registrar el resultado de la intervención.',
        'En seguimiento energético': ('Comprobar la recuperación de la comunicación antes de decidir otra intervención.' if op.get('seguimiento_solicitud') else 'Verificar la evolución energética antes de decidir otra intervención.'),
        'Cliente solicita contacto': 'Contactar al cliente y continuar la gestión de la solicitud.',
        'Propuesta rechazada': 'Revisar el motivo del rechazo y acordar una nueva fecha si corresponde.',
        'Propuesta postergada': 'Acordar una nueva fecha de atención con el cliente.',
        'Visita existente: revisar alcance': 'Revisar los casos vinculados y coordinar la ampliación del alcance si corresponde.',
    }.get(estado, consejo)


def _estado_operativo_visible(estado, historico=False):
    tono = ('historico' if historico else {
        'Intervención programada': 'confirmed',
        'Confirmada': 'confirmed',
        'Agendada': 'confirmed',
        'Pendiente de registrar resultado': 'pending',
        'Solicitud pendiente': 'pending',
        'Cliente solicita contacto': 'pending',
        'Por gestionar': 'pending',
        'Propuesta rechazada': 'recoordinar',
        'Propuesta postergada': 'recoordinar',
        'Visita existente: revisar alcance': 'recoordinar',
        'En seguimiento energético': 'seguimiento',
    }.get(estado, 'historico'))
    return html.Span(estado, className='visit-state solar-op-state visit-state-' + tono)


def _avance_seguimiento(g, contexto, op):
    """Mostrar únicamente evidencia de seguimiento vinculada a cada alerta."""
    if op['estado'] != 'En seguimiento energético' or len(contexto) < 4:
        return []
    avances = []
    for r in g.itertuples():
        evidencia = contexto[3].get(str(r.id_alerta))
        if r.gestion != 'En seguimiento' or not evidencia or evidencia.get('dias') is None:
            continue
        dias = max(0, min(3, int(evidencia['dias'])))
        etiqueta = f'{dias}/3 días completos'
        avances.append(html.Div([
            html.Small(r.tipo_alerta, className='solar-nota-auxiliar') if len(g) > 1 else None,
            html.Div([
                html.Progress(value=str(dias), max="3", **{'aria-label': 'Seguimiento de ' + r.tipo_alerta + ': ' + etiqueta}),
                html.Strong(etiqueta),
            ], className='solar-op-progress'),
            html.Small('El caso pasará al Historial al verificar tres días completos, comunicación reciente y ausencia de alerta vigente.' if evidencia.get('remota') else 'Evidencia de seguimiento diario; no acredita por sí sola una reparación.', className='solar-nota-auxiliar'),
        ], className='solar-op-followup'))
    return avances


def page_recommendations(category="todas", status="cola-pendientes", active_only=False):
    categories = [{"label": label, "value": value} for label, value in CATEGORIAS if value in ("todas", "tecnico", "preventivo")]
    # Conservar los accesos filtrados desde Inicio.
    legacy = {
        "Interrupción de generación": "Interrupción de generación",
        "Sin comunicación": "Sin comunicación",
        "Bajo rendimiento": "Bajo rendimiento",
        "Mantención vencida": "Mantención vencida",
        "Mantención próxima": "Mantención próxima",
    }
    categories.extend({"label": v, "value": v} for v in legacy)
    if category in legacy:
        pass
    elif category in dict((v, l) for l, v in CATEGORIAS) and category not in [x["value"] for x in categories]:
        categories.append({"label": dict((v, l) for l, v in CATEGORIAS)[category], "value": category})
    elif category not in [x["value"] for x in categories]:
        category = "todas"
    return [
        dbc.RadioItems(
            id="rec-status",
            options=[
                {"label": "Todos activos", "value": "cola-activos"},
                {"label": "Pendientes", "value": "cola-pendientes"},
                {"label": "Agendados", "value": "cola-agendados"},
                {"label": "En seguimiento", "value": "cola-seguimiento"},
                {"label": "Historial", "value": "cola-historial"},
            ],
            value=status if status in (*ESTADOS_ACTIVOS, "cola-activos", "cola-historial") else "cola-pendientes",
            inline=True,
        ),
        panel(
            [
                dcc.Store(id="rec-active-only", data=bool(active_only)),
                html.Div(id="rec-status-help", className="muted small mb-3"),
                html.Div([
                    html.Div([
                        dbc.Label("Tipo de atención", html_for="rec-type"),
                        dcc.Dropdown(id="rec-type", options=categories, value=category, searchable=False, clearable=False),
                    ]),
                    html.Div([
                        dbc.Label("Ordenar por", html_for="rec-order"),
                        dcc.Dropdown(
                            id="rec-order",
                            options=[
                                {"label": "Tipo de atención e impacto", "value": "tecnico"},
                                {"label": "Déficit energético registrado", "value": "energia"},
                                {"label": "Vencimiento preventivo", "value": "preventivo"},
                            ],
                            value="tecnico",
                            persistence=True, persistence_type="memory",
                            searchable=False, clearable=False,
                        ),
                    ]),
                    html.Div([
                        dbc.Label("Por página", html_for="rec-size"),
                        dcc.Dropdown(
                            id="rec-size",
                            options=[{"label": str(n), "value": n} for n in (5, 10, 20, 50)],
                            value=5,
                            persistence=True, persistence_type="memory",
                            searchable=False, clearable=False,
                        ),
                    ]),
                ], className="prisma-rec-filtros"),
                html.Div(id="rec-content"),
                dbc.Pagination(
                    id="rec-page",
                    active_page=1,
                    max_value=1,
                    first_last=True,
                    previous_next=True,
                    className="mt-3 mb-0",
                ),
            ], extra="prisma-rec-panel"
        ),
    ]


def _criterios_atencion(criterion):
    """Ayuda informativa; no altera las reglas de orden ni de gestión."""
    notas = []
    if criterion == 'tecnico':
        notas.append(html.P(
            'Orden operativo propuesto: interrupción registrada, pérdida comprobada, '
            'verificación remota y preventivas. La falta de comunicación requiere '
            'contacto pronto; no demuestra pérdida de generación. Dentro de cada grupo '
            'se prioriza el déficit registrado.', className='mb-2'))
    else:
        notas.append(html.P(
            'La falta de comunicación requiere contacto; no demuestra pérdida de generación.',
            className='mb-2'))
    notas.append(html.P(
        'Agendados incluye visitas confirmadas y visitas pendientes de registrar resultado. '
        'Las propuestas sin confirmar permanecen en Pendientes.', className='mb-0'))
    return html.Details([
        html.Summary('Criterios de atención'),
        html.Div(notas, className='prisma-rec-criterios-texto'),
    ], className='prisma-rec-criterios')


def recommendations_content(criterion, status, category="todas", page=1, size=5, search=None, active_only=False):
    contexto = contexto_operativo()
    if status == 'cola-activos' or (active_only and status in ESTADOS_ACTIVOS):
        a = alertas_activas_clasificadas(criterion, contexto)
        if status != 'cola-activos':
            a = a[a.cola_operativa.eq(status)]
    else:
        a = casos_operativos(criterion, status, contexto=contexto).copy()
        a['cola_operativa'] = status
    # Los accesos de Inicio filtran casos exactos; la cola normal conserva
    # los problemas asociados para coordinar una atención conjunta.
    exacto = active_only or status == 'cola-activos'
    if exacto and category == 'tecnico':
        a = a[a.origen.eq('Monitoreo energético')]
    elif exacto and category == 'preventivo':
        a = a[a.tipo_alerta.isin(PREVENTIVAS)]
    elif exacto and category not in dict((v,l) for l,v in CATEGORIAS):
        a = a[a.tipo_alerta.eq(category)]
    groups = []
    for (iid, cola), g in a.groupby(['id_instalacion', 'cola_operativa'], sort=False):
        action_type, advice = accion_integrada(set(g.tipo_alerta))
        if category in ('urgente', 'remota', 'evaluar', 'mantencion', 'conjunta') and category != action_type:
            continue
        if not exacto:
            if category == 'tecnico' and not g.origen.eq('Monitoreo energético').any():
                continue
            if category == 'preventivo' and not g.tipo_alerta.isin(PREVENTIVAS).any():
                continue
            if category not in dict((v,l) for l,v in CATEGORIAS) and category not in set(g.tipo_alerta):
                continue
        groups.append((iid,g,action_type,advice))
    if not groups:
        return [html.Div([_criterios_atencion(criterion)], className="prisma-rec-resultados"), empty("No hay recomendaciones para esta vista.")], 1, 1
    groups = ordenar_grupos(groups, criterion)
    size = int(size) if str(size) in ("5", "10", "20", "50") else 5
    pages = max(1, (len(groups)+size-1)//size)
    page = max(1,min(int(page or 1),pages))
    rows = []
    retorno = f"{category}~{status}~{'activos' if active_only else 'general'}"
    for iid,g,_,advice in groups[(page-1)*size:page*size]:
        r=g.iloc[0]
        _,tipo,razon=clase_atencion(g.tipo_alerta)
        op=situacion(g,contexto)
        historico = status == 'cola-historial'
        estado_visible = ' / '.join(dict.fromkeys(estado_historico(x, contexto) for _, x in g.iterrows())) if historico else op['estado']
        consejo_actual = accion_situacion(op, razon, historico)
        rows.append([
            html.Div([link_cliente(r.id_cliente,r.nombre_completo,'cola-'+str(iid)+'-'+str(r.cola_operativa)),html.Small(r.comuna,className='d-block muted')]),
            html.Div([html.Strong(tipo, className='prisma-tipo-atencion prisma-tipo-' + {'Interrupción':'urgente','Pérdida comprobada':'perdida','Verificación remota':'remota'}.get(tipo,'preventiva')),html.Small(' / '.join(dict.fromkeys(g.tipo_alerta)),className='d-block muted')]),
            html.Div([html.Strong(fmt(r.deficit_7d,1,' kWh') if r.dias_validos else 'Sin datos'),html.Small(f'{r.dias_validos}/7 días con datos',className='d-block muted')]),
            html.Div([html.Strong(estado_visible), html.Small(consejo_actual,className='solar-nota-auxiliar'),
                      html.Small(op['antecedente'],className='solar-nota-auxiliar') if op['antecedente'] and not historico else None]),
            opener('caso-integrado',f"{r.id_cliente}|{retorno}|{','.join(g.id_alerta.astype(str))}",'Revisar caso',color='success',outline=True),
        ])
    return [
        html.Div([
            html.P(f"{len(set(iid for iid,_,_,_ in groups))} instalaciones · {sum(len(g) for _,g,_,_ in groups)} casos · página {page} de {pages}" + (" · incluye asociados" if not exacto and category != "todas" else ""),className='muted mb-0 prisma-rec-conteo'),
            _criterios_atencion(criterion),
        ], className="prisma-rec-resultados"),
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
        evidencias.append([x.tipo_alerta,x.descripcion,fecha_visible(x.fecha_deteccion),f'{x.estado} / {gestion}',opener('evidencia-alerta',x.id_alerta,'Ver evidencia',outline=True)])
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
    visits=[]
    for v,cover in op['visitas']:
        if historico and not cover:
            continue
        estado_visita_visible = v.estado_temporal
        horario = etiqueta_visita(v.id_visita,v.hora,v.fecha)
        if estado_visita_visible == 'Pendiente de registrar resultado':
            horario += ' · Finalizada'
        visits.append(html.Div([
            html.Div([
                html.Div([html.Strong(fecha_visible(v.fecha)), html.Small(horario,className='d-block muted')]),
                _estado_operativo_visible(estado_visita_visible) if len(op['visitas']) > 1 or estado_visita_visible != op['estado'] else None,
            ], className='solar-op-visit-head'),
            html.Div([
                html.Div([html.Span(v.motivo),html.Small(f'{len(cover)}/{len(op["todos"])} casos vinculados',className='solar-nota-auxiliar')]),
                opener('visita-detalle',f'{v.id_visita}|caso','Ver visita',outline=True),
            ],className='solar-op-visit-foot'),
        ],className='solar-op-visit'))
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
        html.Div([html.H6('Diagnóstico operativo',className='solar-op-heading'),html.Div([html.Div([html.Small('Tipo de atención'),html.H6(tipo)]),html.Div([html.Small('Déficit registrado · 7 días'),html.Strong(fmt(r.deficit_7d,1,' kWh') if r.dias_validos else 'Sin datos')]),html.Div([html.Small('Disponibilidad de datos'),html.Strong(f'{r.dias_validos}/7 días')])],className='solar-op-metrics'),html.P('Antecedentes de la gestión histórica.' if historico else 'Evaluar la recuperación con evidencia, sin confundir el retiro del episodio con una reparación comprobada.' if op['estado']=='En seguimiento energético' else razon, className='solar-op-explain') if historico or op['estado'] in ('Por gestionar','En seguimiento energético') else None],className='solar-op-panel'),
        html.H6('Evidencia técnica',className='solar-op-section'),table(['Problema','Evidencia','Detección','Estado técnico / gestión','Detalle'],evidencias),
        html.Div([html.H6('Acción recomendada'),html.P(accion_situacion(op, advice, historico))],className='solar-op-advice'),
        html.Div([html.H6('Situación operativa'),_estado_operativo_visible(' / '.join(dict.fromkeys(estado_historico(x, contexto) for _,x in g.iterrows())) if historico else op['estado'], historico)],className='solar-op-status'),
        html.P(op['antecedente'],className='mb-2') if op['antecedente'] and not historico else None,
        *(_avance_seguimiento(g, contexto, op) if not historico else []),
        opener('resultado-solicitud',op['ultima']['id'],'Ver gestión anterior',outline=True) if op['ultima'] else html.Div(),
        opener('resultado-solicitud',op['seguimiento_solicitud']['id'],'Ver gestión de seguimiento' if not historico else 'Ver gestión registrada',outline=True) if op['seguimiento_solicitud'] and (op['estado']=='En seguimiento energético' or historico) else html.Div(),*visits,
        html.Div(actions,className='d-flex flex-wrap gap-2 mt-3'),
    ]


def exploration_panel():
    loss, days = criterio_actual()
    return panel([
        html.H5("Evaluación del detector", className="prisma-det-titulo"),
        html.P("Compara dos criterios de bajo rendimiento sobre el mismo historial.", className="prisma-det-intro"),
        html.Div("Simulación de solo lectura: no modifica el detector operativo, las recomendaciones, la agenda ni las notificaciones.", className="solar-nota-auxiliar"),
        html.Div([
            html.Div([
                dbc.Label("Pérdida tolerada alternativa", html_for="expl-loss"),
                dcc.Dropdown(id="expl-loss", options=[{"label": f"{v:g} %", "value": v} for v in sorted(set(range(5, 41, 5)) | {loss})], value=loss, clearable=False, searchable=False),
            ], className="prisma-det-control"),
            html.Div([
                dbc.Label("Días consecutivos alternativos", html_for="expl-days"),
                dcc.Dropdown(id="expl-days", options=[{"label": f"{v} días", "value": v} for v in sorted({2, 3, 5, 7, days})], value=days, clearable=False, searchable=False),
            ], className="prisma-det-control"),
            html.Div([
                dbc.Label("Período de comparación", html_for="expl-period"),
                dcc.Dropdown(
                    id="expl-period",
                    options=[
                        {"label": "Todo el historial", "value": "all"},
                        {"label": "Últimos 180 días", "value": "180"},
                        {"label": "Últimos 90 días", "value": "90"},
                        {"label": "Últimos 30 días", "value": "30"},
                    ],
                    value="all",
                    clearable=False,
                    searchable=False,
                ),
            ], className="prisma-det-control"),
        ], className="prisma-det-grid"),
        html.Div(id="expl-content", className="prisma-det-contenido"),
        html.Div(dbc.Button("Restablecer", id="expl-reset", color="secondary", outline=True, n_clicks=0, disabled=True), className="prisma-det-acciones"),
        html.Details([
            html.Summary("Método y limitaciones"),
            html.P("Se usa el mismo historial de días completos de las instalaciones activas y la misma función de detección para ambos criterios. Solo se compara bajo rendimiento; interrupción y falta de comunicación no cambian."),
            html.P("Puedes limitar la comparación al historial completo o a una ventana reciente. Esto ayuda a distinguir el comportamiento histórico general de la situación más próxima al cierre."),
            html.P("Se exige producción positiva inferior al porcentaje correspondiente de la esperada, con al menos 1 kWh esperado al día. Una discontinuidad, un día sin datos o no elegible interrumpe la secuencia."),
            html.P("Los casos al cierre son episodios que llegan hasta el último día del período analizado. No equivalen necesariamente a recomendaciones abiertas. El déficit es la suma de las diferencias positivas entre energía esperada y observada durante esos episodios."),
            html.P("Un caso que deja de detectarse no demuestra recuperación; más casos tampoco implican mayor precisión. Para evaluar falsos positivos y negativos se necesita una referencia independiente."),
            html.P("El criterio inicial de 15 % y 3 días es un supuesto operativo, no un estándar universal."),
        ], className="prisma-det-metodo solar-nota-auxiliar"),
    ], "prisma-det")


def _expl_num(value):
    return f"{float(value):g}".replace(".", ",")


def _expl_criterio_card(label, loss, days, note, proposed=False):
    return html.Div([
        html.Div(label, className="prisma-det-card-label"),
        html.Div([html.Strong(f"{_expl_num(loss)} %"), html.Span(f" / {int(days)} días")], className="prisma-det-valor"),
        html.Div(note, className="solar-nota-auxiliar"),
    ], className="prisma-det-card" + (" prisma-det-propuesto" if proposed else ""))


def _expl_sin_cambios(loss, days, current_loss, current_days):
    return float(loss) == float(current_loss) and int(days) == int(current_days)


def _expl_filtrar_periodo(m, period):
    m = m.copy()
    m["fecha"] = pd.to_datetime(m.fecha).dt.normalize()
    if m.empty or not period or str(period) == "all":
        return m
    dias = int(period)
    cierre = m.fecha.max()
    inicio = cierre - pd.Timedelta(days=dias - 1)
    return m[m.fecha.ge(inicio)]


def _expl_episodios_detalle(ep, m):
    if ep.empty:
        vacio = pd.DataFrame(columns=["id_instalacion", "episodios", "dias", "deficit", "primera_deteccion", "ultima_deteccion", "primer_inicio", "ultimo_inicio"])
        return vacio, {}, 0.0, 0
    registros = []
    casos_cierre = {}
    cierre = m.fecha.max()
    for r in ep.itertuples():
        g = m[m.id_instalacion.eq(r.id_instalacion) & m.fecha.between(r.inicio, r.fin)]
        deficit = float((g.energia_esperada_kwh - g.energia_observada_kwh).clip(lower=0).sum())
        dias = int((r.fin - r.inicio).days) + 1
        registros.append({
            "id_instalacion": r.id_instalacion,
            "inicio": r.inicio,
            "fin": r.fin,
            "deteccion": r.deteccion,
            "dias": dias,
            "deficit": deficit,
        })
        if r.fin == cierre:
            casos_cierre[r.id_instalacion] = (r.inicio, r.deteccion, deficit)
    det = pd.DataFrame(registros)
    agg = det.groupby("id_instalacion", as_index=False).agg(
        episodios=("id_instalacion", "size"),
        dias=("dias", "sum"),
        deficit=("deficit", "sum"),
        primera_deteccion=("deteccion", "min"),
        ultima_deteccion=("deteccion", "max"),
        primer_inicio=("inicio", "min"),
        ultimo_inicio=("inicio", "max"),
    )
    total_deficit = float(det.deficit.sum())
    total_dias = int(det.dias.sum())
    return agg, casos_cierre, total_deficit, total_dias


def _expl_cambios_historicos(a_hist, b_hist):
    a_map = {r.id_instalacion: (int(r.episodios), int(r.dias), round(float(r.deficit), 4), r.primera_deteccion, r.ultima_deteccion, r.primer_inicio, r.ultimo_inicio) for r in a_hist.itertuples()}
    b_map = {r.id_instalacion: (int(r.episodios), int(r.dias), round(float(r.deficit), 4), r.primera_deteccion, r.ultima_deteccion, r.primer_inicio, r.ultimo_inicio) for r in b_hist.itertuples()}
    added = b_map.keys() - a_map.keys()
    removed = a_map.keys() - b_map.keys()
    revised = {iid for iid in (a_map.keys() & b_map.keys()) if a_map[iid] != b_map[iid]}
    unchanged = (a_map.keys() & b_map.keys()) - revised
    return a_map, b_map, added, removed, revised, unchanged


def _expl_build_sensitivity(m, days, current_loss, current_days, alternative_loss, old, new):
    # La curva usa los días alternativos. El punto operativo usa sus propios días.
    losses = sorted(set(range(5, 41, 5)) | {float(current_loss), float(alternative_loss)})
    filas = []
    for loss in losses:
        if float(loss) == float(alternative_loss):
            dias_total, cierre_total = new["dias_total"], len(new["cierre"])
        elif float(loss) == float(current_loss) and int(days) == int(current_days):
            dias_total, cierre_total = old["dias_total"], len(old["cierre"])
        else:
            ep = detectar(m, loss, days)
            ep = ep[ep.tipo_alerta.eq("Bajo rendimiento")]
            _, casos_cierre, _, dias_total = _expl_episodios_detalle(ep, m)
            cierre_total = len(casos_cierre)
        filas.append({"loss": loss, "dias": int(dias_total), "cierre": int(cierre_total)})

    fig = go.Figure()
    for key, label, color, axis, dash in [
        ("dias", "Días acumulados en episodios", "#397e83", "y", "solid"),
        ("cierre", "Casos al cierre", "#426BBA", "y2", "dash"),
    ]:
        fig.add_trace(go.Scatter(
            x=[f["loss"] for f in filas], y=[f[key] for f in filas],
            mode="lines+markers", name=label, yaxis=axis,
            line=dict(color=color, width=2, dash=dash), marker=dict(size=6),
            hovertemplate="Pérdida tolerada: %{x:g} %<br>" + label + ": %{y}<br>" + f"Mínimo: {days} días consecutivos<extra></extra>",
        ))

    iguales = _expl_sin_cambios(alternative_loss, days, current_loss, current_days)
    criterios = [("Operativo y alternativo" if iguales else "Operativo", current_loss, current_days, old, "#243a54", "circle-open")]
    if not iguales:
        criterios.append(("Alternativo", alternative_loss, days, new, "#B58332", "diamond"))
    for nombre, loss, n, datos, color, symbol in criterios:
        for label, valor, axis in [
            ("Días acumulados en episodios", datos["dias_total"], "y"),
            ("Casos al cierre", len(datos["cierre"]), "y2"),
        ]:
            fig.add_trace(go.Scatter(
                x=[float(loss)], y=[valor], mode="markers", yaxis=axis,
                name=f"{nombre}: {_expl_num(loss)} % / {int(n)} días",
                legendgroup=nombre, showlegend=axis == "y",
                marker=dict(color=color, symbol=symbol, size=14 if symbol == "circle-open" else 10, line=dict(color=color, width=2)),
                hovertemplate=f"{nombre}<br>Pérdida tolerada: {_expl_num(loss)} %<br>Mínimo: {int(n)} días consecutivos<br>{label}: %{{y}}<extra></extra>",
                hoverlabel=dict(bgcolor=color, font=dict(color="white")),
            ))
        # Si los umbrales coinciden, basta una sola referencia vertical.
        if nombre != "Alternativo" or float(loss) != float(current_loss):
            fig.add_vline(x=float(loss), line_dash="dot", line_width=1.5, line_color=color)
    fig.update_layout(
        margin=dict(l=55, r=55, t=65, b=45), height=340,
        template="plotly_white", separators=",.",
        font=dict(family="Segoe UI, Arial, sans-serif", size=13),
        xaxis=dict(title="Pérdida tolerada (%)", tickmode="array", tickvals=losses, automargin=True),
        yaxis=dict(title="Días acumulados", rangemode="tozero", automargin=True),
        yaxis2=dict(title="Casos al cierre", overlaying="y", side="right", rangemode="tozero", automargin=True, showgrid=False),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        hovermode="closest",
    )
    return dcc.Graph(
        figure=fig, config={"displayModeBar": False},
        className="prisma-det-grafico", responsive=True,
        style={"height": "360px", "minHeight": "360px", "width": "100%", "minWidth": 0},
    )


def _expl_comparar(m, current_loss, current_days, loss, days):
    """Comparación pura: solo datos; no utiliza alertas ni estados de gestión."""
    m = m.copy()
    m["fecha"] = pd.to_datetime(m.fecha).dt.normalize()
    if m.empty:
        return None
    m["deficit"] = (m.energia_esperada_kwh - m.energia_observada_kwh).clip(lower=0)

    def evaluar(p, d):
        ep = detectar(m, p, d)
        ep = ep[ep.tipo_alerta.eq("Bajo rendimiento")].copy()
        hist, cierre, deficit_total, dias_total = _expl_episodios_detalle(ep, m)
        return {
            "episodios": ep,
            "hist": hist,
            "cierre": cierre,
            "deficit_total": deficit_total,
            "dias_total": dias_total,
            "n_episodios": int(len(ep)),
            "n_inst_hist": int(hist.id_instalacion.nunique()) if not hist.empty else 0,
        }

    old = evaluar(current_loss, current_days)
    new = old if _expl_sin_cambios(loss, days, current_loss, current_days) else evaluar(loss, days)
    return m.fecha.min(), m.fecha.max(), old, new


def exploration_content(loss, days, period):
    if loss is None or days is None or period is None:
        return html.P("Selecciona los parámetros para comparar.", className="solar-nota-auxiliar")
    with connection() as con:
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN")
        current_loss, current_days = criterio_actual(con)
        clients = read("clientes", con)
        clients = clients[~clients.estado_cliente.eq("Inactivo")].set_index("id_instalacion")
        m = read("monitoreo", con)
    m = m[m.id_instalacion.isin(clients.index)]
    m = _expl_filtrar_periodo(m, period)
    data = _expl_comparar(m, current_loss, current_days, loss, days)
    result = [html.Div([
        _expl_criterio_card("Criterio operativo", current_loss, current_days, "Actualmente vigente"),
        _expl_criterio_card("Criterio alternativo", loss, days, "Solo para esta evaluación", proposed=True),
    ], className="prisma-det-grid")]
    if data is None:
        return result + [empty("No hay historial disponible para comparar.")]
    start, end, old, new = data
    if start is pd.NaT or end is pd.NaT:
        return result + [empty("No hay historial disponible para comparar.")]

    hist_a, hist_b = old["hist"], new["hist"]
    cierre_a, cierre_b = old["cierre"], new["cierre"]
    hist_map_a, hist_map_b, hist_added, hist_removed, hist_revised, hist_unchanged = _expl_cambios_historicos(hist_a, hist_b)
    close_added, close_removed = cierre_b.keys() - cierre_a.keys(), cierre_a.keys() - cierre_b.keys()
    close_revised = {iid for iid in (cierre_a.keys() & cierre_b.keys()) if cierre_a[iid][:2] != cierre_b[iid][:2]}
    close_unchanged = (cierre_a.keys() & cierre_b.keys()) - close_revised

    def fdef(v):
        return fmt(float(v), 1, " kWh")

    metrics_hist = [
        ["Episodios históricos", old["n_episodios"], new["n_episodios"]],
        ["Instalaciones con episodios históricos", old["n_inst_hist"], new["n_inst_hist"]],
        ["Días acumulados en episodios", old["dias_total"], new["dias_total"]],
        ["Déficit acumulado en episodios", fdef(old["deficit_total"]), fdef(new["deficit_total"])],
    ]
    metrics_close = [
        ["Casos al cierre del período", len(cierre_a), len(cierre_b)],
        ["Déficit asociado a casos al cierre", fdef(sum(v[2] for v in cierre_a.values())), fdef(sum(v[2] for v in cierre_b.values()))],
    ]

    result.extend([
        html.Div(f"Toda la cartera activa · {m.id_instalacion.nunique()} instalaciones con registros · {fecha_visible(start)} – {fecha_visible(end)}", className="solar-nota-auxiliar"),
        html.H6("Sensibilidad histórica", className="prisma-det-subtitulo"),
        _expl_build_sensitivity(m, int(days), current_loss, current_days, loss, old, new),
        html.Div(f"Curvas calculadas con un mínimo de {int(days)} días consecutivos. Cambiar la pérdida tolerada mueve el marcador alternativo; cambiar los días recalcula las curvas." + (" El marcador operativo usa sus propios días consecutivos y puede quedar fuera de las curvas." if int(days) != int(current_days) else " Ambos criterios usan el mismo mínimo de días."), className="solar-nota-auxiliar"),
        html.H6("Perspectiva 1 · Historial del período", className="prisma-det-subtitulo"),
        table(["Indicador", "Operativo", "Alternativo"], metrics_hist),
        html.Div("Días acumulados: suma de las duraciones de todos los episodios, por instalación. Dos instalaciones afectadas durante cinco días suman diez días. Déficit: suma de las pérdidas positivas de energía (kWh) en esos episodios; no son pérdidas nuevas provocadas por cambiar el criterio.", className="solar-nota-auxiliar"),
        html.Div([
            html.Div([html.Div(label, className="prisma-det-card-label"), html.Strong(str(count), className="prisma-det-conteo")], className="prisma-det-card")
            for label, count in [
                ("Instalaciones adicionales en el historial", len(hist_added)),
                ("Instalaciones que dejarían de tener episodios", len(hist_removed)),
                ("Historial modificado", len(hist_revised)),
                ("Sin cambios", len(hist_unchanged)),
            ]
        ], className="prisma-det-impacto"),
    ])

    def detalle_hist(row):
        if row is None:
            return "Sin episodios"
        episodios, dias_total, deficit, primera, ultima, primer_inicio, ultimo_inicio = row
        return html.Div([
            html.Div(f"Episodios: {episodios}"),
            html.Div(f"Días acumulados: {dias_total}"),
            html.Div(f"Déficit acumulado: {fdef(deficit)}"),
            html.Div(f"Primer episodio · inicio: {fecha_visible(primer_inicio)}"),
            html.Div(f"Primera detección: {fecha_visible(primera)}"),
            html.Div(f"Último episodio · inicio: {fecha_visible(ultimo_inicio)}") if episodios > 1 else None,
            html.Div(f"Última detección: {fecha_visible(ultima)}") if episodios > 1 else None,
        ])

    rows_hist = []
    for label, keys in [("Adicional en historial", hist_added), ("Dejaría de aparecer", hist_removed), ("Historial modificado", hist_revised)]:
        for i, iid in enumerate(sorted(keys)):
            c = clients.loc[iid]
            rows_hist.append([link_cliente(c.id_cliente, c.nombre_completo, f"hist-{label}-{i}"), label, detalle_hist(hist_map_a.get(iid)), detalle_hist(hist_map_b.get(iid))])
    result.append(html.H6("Detalle de cambios en el historial", className="prisma-det-subtitulo"))
    result.append(html.Div("Inicio: primer día bajo el umbral de un episodio. Detección: día en que se cumple el mínimo de días consecutivos exigido. Se muestran los episodios primero y último del período.", className="solar-nota-auxiliar"))
    result.append(table(["Cliente", "Cambio", "Operativo", "Alternativo"], rows_hist) if rows_hist else empty("No hay cambios en el historial con esta comparación."))

    result.extend([
        html.H6("Perspectiva 2 · Situación al cierre", className="prisma-det-subtitulo"),
        table(["Indicador", "Operativo", "Alternativo"], metrics_close),
        html.Div("Incluye únicamente episodios que alcanzan el último día del período. No equivale al número de recomendaciones pendientes.", className="solar-nota-auxiliar"),
        html.Div([
            html.Div([html.Div(label, className="prisma-det-card-label"), html.Strong(str(count), className="prisma-det-conteo")], className="prisma-det-card")
            for label, count in [
                ("Casos adicionales", len(close_added)),
                ("Dejarían de detectarse", len(close_removed)),
                ("Fechas de episodio modificadas", len(close_revised)),
                ("Sin cambios", len(close_unchanged)),
            ]
        ], className="prisma-det-impacto"),
        html.H6("Detalle de cambios al cierre", className="prisma-det-subtitulo"),
    ])

    def detalle_cierre(r):
        if r is None:
            return "No detectado"
        return html.Div([html.Div(f"Inicio del episodio: {fecha_visible(r[0])}"), html.Div(f"Fecha de detección: {fecha_visible(r[1])}"), html.Div(f"Déficit acumulado: {fdef(r[2])}")])

    rows_close = []
    for label, keys in [("Adicional", close_added), ("Dejaría de detectarse", close_removed), ("Fechas modificadas", close_revised)]:
        for i, iid in enumerate(sorted(keys)):
            c = clients.loc[iid]
            rows_close.append([link_cliente(c.id_cliente, c.nombre_completo, f"close-{label}-{i}"), label, detalle_cierre(cierre_a.get(iid)), detalle_cierre(cierre_b.get(iid))])
    result.append(table(["Cliente", "Cambio", "Operativo", "Alternativo"], rows_close) if rows_close else empty("No hay cambios en los casos al cierre."))
    result.append(html.P("La perspectiva histórica permite ver cambios acumulados durante el período seleccionado. La perspectiva al cierre muestra solo los episodios que siguen activos al final del período. Ambas son útiles y pueden contar historias distintas.", className="solar-nota-auxiliar"))
    return result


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
        Input("rec-active-only", "data"),
    )
    def filter_recommendations(criterion, status, category, page, size, active_only):
        if ctx.triggered_id != "rec-page":
            page = 1
        return recommendations_content(criterion, status, category, page, size, active_only=active_only)

    @app.callback(Output("rec-status-help", "children"), Input("rec-status", "value"), Input("rec-active-only", "data"))
    def descripcion_estado(status, active_only):
        texto = {
            'cola-activos': 'Todos los problemas activos, tengan o no una visita confirmada.',
            'cola-pendientes': 'Casos por gestionar o coordinar, incluidas propuestas aún sin confirmar.',
            'cola-agendados': 'Casos con visita vinculada, incluso si falta registrar su resultado.',
            'cola-seguimiento': 'Casos cuya recuperación o conectividad se está verificando.',
            'cola-historial': 'Casos no vigentes, descartados, atendidos o de fichas archivadas.',
        }.get(status, '')
        return texto + (' · Solo alertas activas (acceso desde Inicio).' if active_only and status in ESTADOS_ACTIVOS else '')

    @app.callback(
        Output("expl-content", "children"),
        Output("expl-reset", "disabled"),
        Input("expl-loss", "value"),
        Input("expl-days", "value"),
        Input("expl-period", "value"),
    )
    def filter_exploration(loss, days, period):
        same = (
            loss is not None and days is not None and period == "all"
            and _expl_sin_cambios(loss, days, *criterio_actual())
        )
        return exploration_content(loss, days, period), same

    @app.callback(
        Output("expl-loss", "value"),
        Output("expl-days", "value"),
        Output("expl-period", "value"),
        Input("expl-reset", "n_clicks"),
        prevent_initial_call=True,
    )
    def reset_exploration(n):
        if not n:
            return no_update, no_update, no_update
        loss, days = criterio_actual()
        return loss, days, "all"
