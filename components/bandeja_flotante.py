"""Widget global; las operaciones de lectura no cambian la revisión de la página."""
from services.nomenclatura_jornadas import respuesta_visible
from datetime import datetime
import logging
import json
import sqlite3
from dash import html, dcc, Input, Output, State, ALL, ctx, no_update
from components.comunes import opener
from services.centro_notificaciones import bandeja
from services.generacion_energetica import ZONA

LOG=logging.getLogger(__name__)


def widget_notificaciones():
    return html.Div([
        dcc.Interval(id='notif-pulso',interval=15000,n_intervals=0),
        dcc.Store(id='notif-firma'),
        html.Div(id='notif-eventos',hidden=True),
        html.Div([
            html.Div('Nueva notificación',id='notif-toast-titulo',className='notif-toast-titulo'),
            html.Button('×',id='notif-toast-cerrar',type='button',title='Cerrar aviso',**{'aria-label':'Cerrar aviso'}),
            html.Div(id='notif-toast-cliente',className='notif-toast-cliente'),
            html.Div(id='notif-toast-detalle',className='notif-toast-detalle'),
            html.Button('Ver aviso',id='notif-toast-ver',type='button',className='notif-link'),
        ],id='notif-toast',hidden=True,role='status',**{'aria-live':'polite'}),
        html.Button([
            html.Span(className='notif-icono', **{'aria-hidden':'true'}),
            html.Span('0',id='notif-contador',className='notif-contador')],
            id='notif-burbuja',type='button',title='Notificaciones · clic para abrir, arrastrar para mover',
            **{'aria-label':'Notificaciones','aria-expanded':'false','aria-controls':'notif-panel'}),
        html.Div([
            html.Div([html.Div([html.Strong('Notificaciones'),html.Small('Solar Manager',className='d-block muted')]),
                html.Button('×',id='notif-cerrar',type='button',title='Cerrar notificaciones',**{'aria-label':'Cerrar notificaciones'})],className='notif-cabecera'),
            dcc.RadioItems(id='notif-filtro',options=[{'label':'No leídas','value':'no-leidas'},{'label':'Leídas','value':'leidas'},{'label':'Historial','value':'historial'}],value='no-leidas',inline=True,className='notif-filtro'),
            html.Div([html.Button('Marcar todas como leídas',id='notif-leer-todas',n_clicks=0,type='button',className='notif-link'), html.Button('Restablecer posición',id='notif-restablecer',type='button',className='notif-link')],className='notif-acciones'),
            html.Div(id='notif-estado',className='notif-estado',role='status'),
            html.Div(id='notif-lista',className='notif-lista'),
            html.Div('Las leídas pasan al historial a las 24 h. Archivar no resuelve un problema ni modifica una visita.',className='notif-pie')],id='notif-panel',hidden=True,role='region',**{'aria-label':'Bandeja de notificaciones'})
    ],id='notif-flotante')


def _fila(r):
    categorias={'tecnica':'Detector diario','vivo':'Señal en vivo','cliente':'Respuesta de cliente','recuperacion':'Recuperación verificada'}
    fecha=datetime.fromtimestamp(r['creada_utc'],ZONA).strftime('%d/%m %H:%M')
    activa=r['cerrada_utc'] is None and r['archivada_utc'] is None
    botones=[]
    if r.get('casos'):
        botones.append(opener('caso-integrado',f"{r['cid']}|tecnico|{','.join(r['casos'])}",'Revisar caso','success',outline=True,className='notif-ir'))
    elif r['categoria']=='vivo' and activa:
        botones.append(html.Button('Ver monitoreo',id={'type':'home-nav','key':'vivo-notif|'+r['cid']+'|'+r['clave']},n_clicks=0,type='button',className='btn btn-sm btn-outline-success notif-ir'))
    elif r['categoria']=='recuperacion' and r['referencia']:
        botones.append(opener('resultado-solicitud',r['referencia'],'Ver gestión','success',outline=True,className='notif-ir'))
    elif r['categoria']=='cliente' and r['referencia']:
        botones.append(opener('resultado-solicitud',r['referencia'],'Ver respuesta','success',outline=True,className='notif-ir'))
    if activa and r['leida_utc'] is None:
        botones.append(html.Button('Marcar leída',id={'type':'notif-leer','key':r['clave']},n_clicks=0,type='button',className='notif-link'))
    if activa:
        botones.append(html.Button('Archivar',id={'type':'notif-archivar','key':r['clave']},n_clicks=0,type='button',className='notif-link'))
    estado = ('Historial · '+(r['motivo_archivo'] or 'Episodio cerrado')) if not activa else ('Leída' if r['leida_utc'] is not None else 'Sin leer')
    return html.Div([
        html.Div([html.Span(categorias.get(r['categoria'],r['categoria'])),html.Span(fecha)],className='notif-meta'),
        html.Strong(r['titulo']),html.Div(r['nombre_completo'] or r['cid'],className='notif-cliente'),
        html.Small(respuesta_visible(r['detalle']) if r['categoria']=='cliente' else r['detalle'],className='d-block'),
        html.Small(estado,className='muted d-block mt-1'),
        html.Div(botones,className='d-flex flex-wrap align-items-center gap-2 mt-2')],className='notif-fila '+('notif-'+r['severidad'] if activa else 'notif-archivada')+(' notif-no-leida' if r['leida_utc'] is None and activa else ''),**{'data-notif-clave':r['clave']})


def registrar_centro_notificaciones(app):
    @app.callback(Output('notif-contador','children'),Output('notif-lista','children'),Output('notif-estado','children'),Output('notif-firma','data'),Output('notif-eventos','children'),
        Input('notif-pulso','n_intervals'),Input('revision','data'),Input('notif-filtro','value'),Input('notif-leer-todas','n_clicks'),Input({'type':'notif-leer','key':ALL},'n_clicks'),Input({'type':'notif-archivar','key':ALL},'n_clicks'),State('notif-firma','data'))
    def refrescar(n,revision,filtro,todas,clicks,archivos,firma):
        trigger=ctx.triggered_id
        marcar=None
        archivar=None
        if isinstance(trigger,dict):
            indice=4 if trigger['type']=='notif-leer' else 5
            if not any(x.get('id')==trigger and x.get('value',0) for x in ctx.inputs_list[indice]):
                return (no_update,)*5
            if indice==4:
                marcar=trigger['key']
            else:
                archivar=trigger['key']
        try:
            total,rows,aviso,eventos=bandeja(filtro=filtro,clave_leida=marcar,clave_archivada=archivar,leer_todas=trigger=='notif-leer-todas' and bool(todas),incluir_eventos=True)
        except sqlite3.Error:
            LOG.exception('No se pudo consultar la bandeja de notificaciones')
            return no_update,no_update,'No se pudo actualizar la bandeja. Se reintentará.',None,no_update
        eventos=[{**r,"detalle":respuesta_visible(r["detalle"])} if r["categoria"]=="cliente" else r for r in eventos]
        actual={'total':total,'rows':rows,'aviso':aviso,'filtro':filtro,'eventos':eventos}
        if actual==firma:
            return (no_update,)*5
        return (str(total) if total else "") if total<100 else '99+',[_fila(r) for r in rows] or html.P('Sin avisos en esta vista.',className='muted p-3'),aviso,actual,json.dumps(eventos,ensure_ascii=False)
