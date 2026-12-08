"""Agenda operativa: jornadas, visitas y acceso a la orden de trabajo."""
from services.nomenclatura_jornadas import jornada_visible
from datetime import timedelta
from urllib.parse import urlencode
import calendar

from dash import html
import dash_bootstrap_components as dbc
from database import connection, get_client
from services.fechas import hoy, to_date, modo_reloj, fecha_visible, evidencia_fecha_visible
from services.tiempo_agenda import ahora, estado_visita, permite_registrar
from services.capacidad_jornadas import esquema, capacidad, ventana, VENTANAS, jornada_hora
from services.perfiles import direccion
from services.feriados_chile import nombre_feriado, restriccion_feriado
from components.comunes import opener, link_cliente, link_direccion, empty

from dash import Input
from dash import Output
from dash import ctx
from dash import dcc
from dash import no_update
from components.comunes import options, selector_fecha
from components.comunes import panel
from components.comunes import title

MESES = ['', 'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']
ABIERTAS = ('Confirmada', 'Agendada')


def visitas_dia(con, fecha):
    esquema(con)
    return [dict(r) for r in con.execute('''SELECT a.*, c.nombre_completo, c.comuna, c.calle, c.numero_sintetico,
        j.jornada AS ventana_registrada FROM agenda a
        JOIN clientes c USING(id_cliente) LEFT JOIN jornada_visitas j ON j.vid=a.id_visita
        WHERE substr(a.fecha,1,10)=? ORDER BY a.hora,a.id_visita''', (str(fecha),))]


def grupo_visita(v):
    return v['ventana_registrada'] or jornada_hora(v['hora'])


def texto_ventana(con, v):
    if not v['ventana_registrada']:
        return f"{v['hora']} · horario anterior"
    from services.capacidad_jornadas import horario_visita
    inicio, fin = horario_visita(con, v['id_visita'], v['fecha'], v['ventana_registrada'])
    return jornada_visible(v['ventana_registrada'],inicio=inicio,fin=fin)


def enlace_pdf(v):
    return html.A('Descargar PDF', href='/solar-pauta.pdf?' + urlencode(dict(
        cid=v['id_cliente'], origen='visita', referencia=v['id_visita'])),
        download=f"Pauta_{v['id_instalacion']}_{v['id_visita']}.pdf", className='btn btn-outline-success btn-sm')


def fila_visita(con, v, scope, *, solo_consulta=False):
    vid = v['id_visita']
    estado = estado_visita(con,v)
    return html.Div([
        html.Div([html.Span(v['nombre_completo'], className='solar-consulta-cliente') if solo_consulta else link_cliente(v['id_cliente'], v['nombre_completo'], f'agenda-{scope}-{vid}'),
                  html.Span(estado, className='agenda-estado', **{'data-visit-state': estado})], className='agenda-visit-heading'),
        html.Div(direccion(v['calle'], v['numero_sintetico'], v['comuna']) if solo_consulta else link_direccion(v['id_instalacion'], direccion(v['calle'], v['numero_sintetico'], v['comuna']), f'agenda-{scope}-{vid}'), className='small muted'),
        html.Div(v['motivo'], className='agenda-motivo'),
        html.Small(f"{texto_ventana(con,v)} · {v['duracion_min']} min estimados", className='muted'),
        html.Div([opener('visita-detalle', f'{vid}|{scope}', 'Ver visita', 'success', outline=True), enlace_pdf(v)],
                 className='d-flex flex-wrap gap-2 mt-2') if not solo_consulta else None,
    ], className='agenda-visit-card' + (' agenda-visit-cancelled' if v['estado']=='Cancelada' else ''))


def detalle_jornada(fecha, scope='modal', *, solo_consulta=False):
    d = to_date(fecha) or hoy()
    with connection() as con:
        rows = visitas_dia(con, d)
        cards = []
        t = ahora()
        for j in VENTANAS:
            x = capacidad(con,d,j)
            active = [v for v in rows if grupo_visita(v)==j and v['estado']!='Cancelada']
            used = x['total']-x['libre']
            percent = min(100, max(0, 100*used/x['total'])) if x['total']>0 else 0
            from services.tiempo_agenda import estado_jornada
            puede = estado_jornada(d,x['inicio'],x['fin'],True,momento=t)=='Próxima' and x['n'] < x['max_visitas'] and x['libre']>0 and x['ruta_factible']
            temporal=x['temporal']
            pendientes=sum(estado_visita(con,v,momento=t)=='Pendiente de registrar resultado' for v in active)
            # Presentación únicamente: conservar la validación y el cálculo del servicio.
            exceso=max(0,-x['libre'])
            llena=x['n'] >= x['max_visitas'] or x['libre'] <= 0 or not x['ruta_factible']
            ajustada=not llena and (x['libre'] <= 30 or percent >= 85)
            nivel='full' if llena else 'tight' if ajustada else 'normal'
            if temporal=='Bloqueada' and puede:
                aviso='Solo propuesta manual justificada.'
            elif temporal != 'Próxima':
                aviso='Consulta y registro de resultados.' if temporal=='Finalizada' else 'No admite nuevas reservas.'
            else:
                aviso=None
            etiqueta_capacidad=('Sobrecarga estimada' if exceso else
                'Límite de visitas alcanzado' if x['n'] >= x['max_visitas'] else
                'Sin capacidad disponible' if llena else 'Capacidad ajustada' if ajustada else None)
            cards.append(html.Div([
                html.Div([
                    html.H5(jornada_visible(j,inicio=x['inicio'],fin=x['fin']),className='prisma-shift-title'),
                    html.Span(temporal,className='agenda-temporal '+{'Próxima':'agenda-next','En curso':'agenda-running','Finalizada':'agenda-finished','Bloqueada':'agenda-blocked'}[temporal]),
                ],className='prisma-shift-header'),
                html.Div([
                    html.Div([
                        html.Div([
                            html.Span(f"{x['n']}/{x['max_visitas']} visitas",className='prisma-shift-count'),
                            html.Span(('No admite reservas' if temporal != 'Próxima' else f"{max(0,x['libre'])} min libres estimados" if x['ruta_factible'] else 'Recorrido no factible') if solo_consulta else (f"{max(0,x['libre'])} min libres estimados" if x['ruta_factible'] else 'Recorrido no factible'),className='prisma-shift-free' + (' solar-consulta-cerrada' if solo_consulta and temporal != 'Próxima' else '')),
                        ],className='prisma-shift-metrics'),
                        html.Div([
                            html.Div(style={'width':f'{percent:.3f}%'}),
                        ],className='prisma-shift-track',role='progressbar',**{'aria-label':'Minutos comprometidos','aria-valuemin':0,'aria-valuemax':100,'aria-valuenow':round(percent),'aria-valuetext':f"{used} de {x['total']} minutos comprometidos"}),
                        html.Div(f"Comprometidos: {used}/{x['total']} min",className='prisma-shift-used'),
                        html.Div(f"Intervención {x['trabajo']} · Traslado {x['traslado']} · Margen {x['margen']} · Espera {x['espera']} min",className='prisma-shift-breakdown'),
                        html.Div(etiqueta_capacidad,className='prisma-shift-warning') if etiqueta_capacidad else None,
                        html.Div(x['motivo_ruta'],className='prisma-shift-note') if x['motivo_ruta'] else None,
                        html.Small('Orden estimado: Base → ' + ' → '.join(next((v['nombre_completo'] for v in rows if v['id_cliente']==k),k) for k in x['orden']) + ' → Base',className='solar-nota-auxiliar') if not solo_consulta and x['orden'] and x['ruta_factible'] else None,
                        html.Div(x['motivo_bloqueo'],className='prisma-shift-note') if x['motivo_bloqueo'] else None,
                        html.Div(aviso,className='prisma-shift-note') if aviso and (not solo_consulta or temporal not in ('Finalizada', 'Bloqueada')) else None,
                        html.Div(f'{pendientes} visita(s) pendiente(s) de registrar resultado',className='prisma-shift-pending') if pendientes else None,
                        html.Div(f'Sobrecarga estimada: {exceso} min. Revisar compromisos; no se cancelan automáticamente.',className='prisma-shift-warning') if exceso else None,
                    ],className='prisma-shift-summary',**{'data-capacity-level':nivel}),
                    html.Div([
                        html.H6('Visitas de la jornada',className='prisma-shift-list-title'),
                        *([fila_visita(con,v,scope,solo_consulta=solo_consulta) for v in active] or [html.Div('Sin visitas registradas.',className='prisma-shift-empty')]),
                    ],className='prisma-shift-list'),
                    html.Div(opener('schedule',f'day|{d}|{j}|90|{scope}','Proponer visita',outline=True,disabled=not puede),className='prisma-shift-action') if not solo_consulta else None,
                ],className='prisma-shift-body'),
            ], className='agenda-shift prisma-day-shift'+(' agenda-shift-finished' if temporal=='Finalizada' else '')))
        cancelled=[v for v in rows if v['estado']=='Cancelada']
        history = [html.Details([
            html.Summary([html.Span('Visitas canceladas'),html.Span(f'{len(cancelled)} registro(s)',className='prisma-history-count')]),
            html.Div([fila_visita(con,v,scope,solo_consulta=solo_consulta) for v in cancelled],className='prisma-history-body'),
        ],className='prisma-day-history')] if cancelled else []
    return [html.Div([
        html.Small(f'Hora de Chile: {fecha_visible(t)} · {t:%H:%M}' if modo_reloj()=='real' else f'Fecha de demostración: {fecha_visible(hoy())} (sin reloj intradiario real)',className='prisma-day-clock') if not solo_consulta else None,
        html.Div(cards,className='agenda-shifts'),
        *history,
        html.Small('Capacidad estimada: incluye intervención, traslados, margen y esperas cuando corresponden.' if solo_consulta else 'La capacidad es estimada e incluye intervención, traslados y margen. Se valida cada propuesta según su duración, coordenadas y horas comprometidas. No representa rutas viales reales.',className='prisma-day-footnote'),
    ],className='prisma-day-detail' + (' solar-consulta-dia' if solo_consulta else ''))]


def day_rows(d):
    """Compatibilidad con accesos anteriores."""
    return detalle_jornada(d,'legacy')


def detalle_visita(vid):
    with connection() as con:
        r=con.execute('SELECT fecha FROM agenda WHERE id_visita=?',(vid,)).fetchone()
        if not r:
            raise ValueError('Visita no encontrada.')
        v=next(x for x in visitas_dia(con,to_date(r['fecha'])) if x['id_visita']==vid)
        c=get_client(v['id_cliente'],con)
        horario=texto_ventana(con,v)
        estado=estado_visita(con,v)
        registrar=permite_registrar(con,v)
        from database import notas_manuales
        notas=notas_manuales(con,vid=vid)
        from services.confirmacion_visitas import confirmacion_vigente, estado_confirmacion
        confirmacion=confirmacion_vigente(con,vid) if v['estado']=='Confirmada' else None
        estado_correo=estado_confirmacion(con,confirmacion['r']['id']) if confirmacion else None
    from services.generacion_pautas import pauta
    p=pauta(v['id_cliente'],'visita',vid)
    estado_clase = {
        'Realizada': 'done', 'Cancelada': 'cancelled',
        'Pendiente de registrar resultado': 'pending',
        'Confirmada': 'confirmed', 'Agendada': 'confirmed',
    }.get(estado, 'neutral')
    def dato(etiqueta, valor):
        return html.Div([html.Div(etiqueta, className='visit-label'),
                         html.Div(valor, className='visit-value')])
    acciones_documentos = [opener('pauta-tecnica', f"{v['id_cliente']}|visita|{vid}", 'Ver pauta técnica', outline=True, className='visit-primary'), enlace_pdf(v)]
    bloque_documentos = html.Div(acciones_documentos, className='visit-actions')
    body = [
        html.Div([
            html.Div([
                html.Small(vid, className='visit-label'),
                html.H5(link_cliente(v['id_cliente'], v['nombre_completo'], f'visit-detail-{vid}'), className='visit-name'),
                link_direccion(v['id_instalacion'], p['direccion'], f'visit-detail-{vid}'),
            ]),
            html.Span(estado, className=f'visit-state visit-state-{estado_clase}'),
        ], className='visit-heading'),
        html.Div([
            dato('Fecha de visita', fecha_visible(v['fecha'])),
            dato('Horario / jornada', horario),
            dato('Duración estimada', f"{v['duracion_min']} min"),
        ], className='visit-summary'),
        html.Section([html.H6('Motivo original de la intervención'), html.P(v['motivo'])], className='visit-section'),
        html.Section([
            html.H6('Evidencia que motivó la visita'),
            html.Div(html.Ul([html.Li(f"{a['tipo_alerta']} · {evidencia_fecha_visible(a['descripcion'])}") for a in p['alertas']])
                     if p['alertas'] else html.P('Sin alertas vinculadas. Verifica el alcance antes de intervenir.', className='muted'),
                     className='visit-evidence'),
        ], className='visit-section'),
        html.Section([
            html.H6('Preparación'),
            html.Div([dato('Dificultad de acceso', c.get('dificultad_acceso') or 'Sin dato'),
                      dato('Equipamiento', c.get('equipamiento') or 'Consultar ficha')], className='visit-preparation'),
        ], className='visit-section visit-preparation-section'),
        bloque_documentos,
    ]
    if notas:
        from components.comunes import commits_manuales
        body.insert(-1,html.Section([html.H6("Observaciones registradas"),commits_manuales(notas)],className="visit-section"))
    if v['estado'] in ABIERTAS:
        actions=[]
        if registrar:
            actions.append(opener('maintenance',f"{v['id_cliente']}|{vid}",'Registrar intervención','success'))
        else:
            body.append(html.Small('El registro de intervención estará disponible cuando comience la ventana o el horario de la visita.',className='muted d-block mb-2'))
        actions.extend([opener('reschedule',vid,'Reagendar',outline=True),opener('cancel',vid,'Cancelar visita','danger',outline=True)])
        body.append(html.Div(actions,className='d-flex flex-wrap gap-2'))
    if v['estado']=='Realizada' and v.get('id_mantenimiento'):
        with connection() as con:
            from services.registro_intervenciones import migrar_registro
            migrar_registro(con)
            existe=con.execute('SELECT 1 FROM detalle_intervenciones WHERE mid=?',(v['id_mantenimiento'],)).fetchone()
        if existe: acciones_documentos.append(opener('detalle-intervencion',v['id_mantenimiento'],'Ver intervención registrada','success',outline=True))
    if confirmacion:
        conf=confirmacion['conf']
        if not conf or conf['estado'] in ('Enviado','Omitido'):
            acciones_documentos.append(opener('confirmacion-visita',vid,'Reenviar confirmación' if conf and conf['estado']=='Enviado' else 'Enviar confirmación',outline=True,className='visit-primary-outline'))
        body.insert(body.index(bloque_documentos)+1,html.Small(estado_correo,className='muted d-block mb-2'))
    bloque_documentos.children = acciones_documentos
    return 'Detalle de visita', [html.Div(body, className='visit-executive')]


def clase_evento(estado):
    return {"Cancelada": " cancelled", "Pendiente de registrar resultado": " agenda-event-pending", "Realizada": " agenda-event-done"}.get(estado, " agenda-event-confirmed")


def vista_calendario(mode, anchor):
    d=to_date(anchor) or hoy()
    if mode=='Día':
        return [html.H5(fecha_visible(d)),*detalle_jornada(d,'pagina')]
    first=d-timedelta(days=d.weekday())
    weeks=[[first+timedelta(days=i) for i in range(7)]] if mode=='Semana' else calendar.Calendar().monthdatescalendar(d.year,d.month)
    grid=[html.Div([html.Div(x,className='weekday') for x in ['Lun','Mar','Mié','Jue','Vie','Sáb','Dom']],className='calendar-grid')]
    with connection() as con:
        esquema(con)
        for week in weeks:
            cells=[]
            for day in week:
                rows=visitas_dia(con,day)
                blocked={r[0] for r in con.execute('SELECT jornada FROM jornada_bloqueos WHERE fecha=?',(str(day),))}
                feriado = nombre_feriado(day)
                feriado_bloqueos = {j for j in VENTANAS if restriccion_feriado(con, day, j, hoy())}
                entries=[]
                if feriado:
                    entries.append(html.Div('Feriado: '+feriado, className='day-blocked', title=feriado))
                if blocked:
                    text='Día bloqueado' if blocked==set(VENTANAS) else 'Bloqueado: '+' / '.join(jornada_visible(j,compacto=True) for j in VENTANAS if j in blocked)
                    entries.append(html.Div(text,className='day-blocked'))
                # Las visitas no son enlaces de cliente: abren el detalle operativo.
                ordered=sorted(rows,key=lambda v:(v['estado']=='Cancelada',v['hora']))
                for v in ordered[:3]:
                    prefix=jornada_visible(v['ventana_registrada'],compacto=True) if v['ventana_registrada'] else f"{v['hora']} (anterior)"
                    entries.append(html.Button([html.Span(prefix,className='agenda-event-window'),html.Span(v['nombre_completo'],className='agenda-event-name')],
                        id={'type':'open-modal','kind':'visita-detalle','key':f"{v['id_visita']}|calendario"},n_clicks=0,type='button',
                        className='day-event agenda-event-button'+clase_evento(estado_visita(con,v)),title=f"{texto_ventana(con,v)} · {v['nombre_completo']} · {estado_visita(con,v)}"))
                if len(rows)>3:
                    entries.append(html.Small(f'+{len(rows)-3} visitas',className='agenda-more'))
                cells.append(html.Div([html.Button(str(day.day),id={'type':'open-modal','kind':'day','key':str(day)},n_clicks=0,type='button',className='calendar-day-link agenda-day-target',title=f'Abrir jornada {fecha_visible(day)}'),*entries],
                    className='day-cell agenda-day-cell'+(' other-month' if mode=='Mes' and day.month!=d.month else '')+(' current-day' if day==hoy() else '')+(' fully-blocked' if (blocked | feriado_bloqueos)==set(VENTANAS) else '')+(' agenda-past-day' if day<hoy() else '')))
            grid.append(html.Div(cells,className='calendar-grid'))
    return [html.H5(f'{MESES[d.month]} {d.year}' if mode=='Mes' else f'Semana del {fecha_visible(weeks[0][0])} al {fecha_visible(weeks[0][-1])}'),*grid]


# ---------- Vista y callbacks de página ----------

def calendar_content(mode, anchor):
    from components.calendario import vista_calendario
    return vista_calendario(mode, anchor)

def page_calendar(fecha_inicial=None, clave_navegacion=None, modo_inicial="Mes"):
    persistencia = clave_navegacion or False
    return [
        title(
            "Calendario",
            "Selecciona un día para ver sus jornadas o una visita para preparar la intervención.",
        ),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            dcc.RadioItems(
                                id="calendar-mode",
                                options=options(["Mes", "Semana", "Día"]),
                                value=modo_inicial,
                                persistence=persistencia,
                                persistence_type="memory",
                                inline=True,
                                inputStyle={"marginRight": "5px"},
                                labelStyle={"marginRight": "15px"},
                            ),
                            md=5,
                        ),
                        dbc.Col(
                            selector_fecha(
                                id="calendar-anchor",
                                date=to_date(fecha_inicial) or hoy(),
                                persistence=persistencia,
                                persistence_type="memory",
                            ),
                            md=4,
                        ),
                        dbc.Col(
                            html.Div([
                                dbc.Button("Hoy", id="calendar-today", color="secondary", outline=True, size="sm"),
                                dbc.Button("Mañana", id="calendar-tomorrow", color="success", outline=True, size="sm"),
                            ], className="d-flex gap-2"),
                            md=3,
                        ),
                    ],
                    className="g-2 mb-3",
                ),
                dcc.Interval(id="agenda-pulso",interval=60000,n_intervals=0),
                html.Div(id="calendar-content"),
            ]
        ),
    ]


def registrar_callbacks_pagina(app):
    @app.callback(
        Output("calendar-content", "children"),
        Input("calendar-mode", "value"),
        Input("calendar-anchor", "date"),
        Input("agenda-pulso", "n_intervals"),
    )
    def filter_calendar(mode, anchor, pulso):
        return calendar_content(mode, anchor)

    @app.callback(
        Output("calendar-anchor", "date"),
        Output("calendar-mode", "value"),
        Input("calendar-today", "n_clicks"),
        Input("calendar-tomorrow", "n_clicks"),
        prevent_initial_call=True,
    )
    def calendar_today(n, tomorrow):
        if ctx.triggered_id == "calendar-tomorrow" and tomorrow:
            return str(hoy()+timedelta(days=1)), "Día"
        return (str(hoy()), "Día") if ctx.triggered_id == "calendar-today" and n else (no_update, no_update)
