"""Panel transversal, no es una página ni una segunda agenda."""
import logging
import sqlite3
from dash import ALL, Input, Output, State, ctx, dcc, html, no_update
from components.comunes import opener
from database import connection
from services.mi_trabajo import TABS, estado_sesion, consulta, historial_vacio

LOG = logging.getLogger(__name__)

def acceso_mi_trabajo():
    return html.Div(html.Button([
        html.Span(className='nav-symbol orbita-icon-maleta', **{'aria-hidden':'true'}),
        html.Span('Mi trabajo',className='orbita-nav-text')],
        id='mi-trabajo-toggle', n_clicks=0, type='button', title='Mi trabajo',
        **{'aria-label':'Mi trabajo','aria-controls':'mi-trabajo-panel','aria-expanded':'false'}),
        className='mi-trabajo-acceso')


def panel_mi_trabajo():
    return html.Div([
        dcc.Store(id='mi-trabajo-sesion', storage_type='session', data=historial_vacio()),
        html.Aside([
            html.Header([html.Div([html.H4('Mi trabajo',id='mi-trabajo-titulo'),
                html.Small('Retoma tus actividades',className='solar-nota-auxiliar')]),
                html.Button('×',id='mi-trabajo-cerrar',n_clicks=0,type='button',title='Cerrar',
                            **{'aria-label':'Cerrar Mi trabajo'})],className='mi-trabajo-cabecera'),
            html.Div(id='mi-trabajo-contenido',className='mi-trabajo-contenido'),
        ],id='mi-trabajo-panel',hidden=True,**{'aria-labelledby':'mi-trabajo-titulo'})])


def _gestion(r, continuar=False):
    return html.Div([html.Div([html.Strong(r['nombre']), html.Small(r['estado'],className='mi-trabajo-meta'),
        html.Small(r['detalle'],className='mi-trabajo-meta')],className='mi-trabajo-datos'),
        opener(r['kind'],r['key']+'|mi-trabajo','Continuar' if continuar else r['accion'],
               'success',outline=True,className='mi-trabajo-accion')],className='mi-trabajo-fila')


def _reciente(r):
    if r.get('kind') == 'visita-detalle':
        return opener('visita-detalle',r['key']+'|mi-trabajo-reciente',[
            html.Div([html.Strong(r['nombre']),
                html.Small('Visita · '+r['detalle'],className='mi-trabajo-meta'),
                html.Small(r['estado']+' · '+r['key'],className='mi-trabajo-meta')]),
            html.Span('›',className='mi-trabajo-flecha',**{'aria-hidden':'true'})],
            'link',className='mi-trabajo-reciente')
    if r.get('kind') in ('respuesta-jornada', 'resultado-solicitud'):
        return opener(r['kind'],r['key']+'|mi-trabajo-reciente',[
            html.Div([html.Strong(r['nombre']),html.Small(r['detalle'],className='mi-trabajo-meta'),
                html.Small(r['estado']+' · Solicitud '+r['key'],className='mi-trabajo-meta')]),
            html.Span('›',className='mi-trabajo-flecha',**{'aria-hidden':'true'})],
            'link',className='mi-trabajo-reciente')
    return opener('client',r['cid']+'|mi-trabajo|'+r['tab'],[
        html.Div([html.Strong(r['nombre']),html.Small(' · '.join(filter(None,[r['comuna'],TABS[r['tab']], 'Archivada' if r['archivada'] else ''])),className='mi-trabajo-meta')]),
        html.Span('›',className='mi-trabajo-flecha',**{'aria-hidden':'true'})],
        'link',className='mi-trabajo-reciente')


def registrar_mi_trabajo(app):
    @app.callback(Output('mi-trabajo-panel','hidden'),Output('mi-trabajo-toggle','aria-expanded'),
        Input('mi-trabajo-toggle','n_clicks'),Input('mi-trabajo-cerrar','n_clicks'),
        Input('modal-context','data'),State('mi-trabajo-panel','hidden'),prevent_initial_call=True)
    def mostrar(toggle,cerrar,contexto,hidden):
        trigger=ctx.triggered_id
        if trigger=='mi-trabajo-toggle' and toggle:
            hidden=not bool(hidden)
        elif trigger=='mi-trabajo-cerrar' and cerrar or trigger=='modal-context' and contexto:
            hidden=True
        else:
            return no_update,no_update
        return hidden,str(not hidden).lower()

    @app.callback(Output('mi-trabajo-sesion','data'),Input('modal-context','data'),
        Input({'type':'client-tabs','cid':ALL},'active_tab'),
        Input({'type':'mi-trabajo-limpiar','key':ALL},'n_clicks'),
        State({'type':'client-tabs','cid':ALL},'id'),State('mi-trabajo-sesion','data'),prevent_initial_call=True)
    def recordar(contexto,tabs,limpiar,ids,anterior):
        trigger = ctx.triggered_id
        if isinstance(trigger, dict) and trigger.get('type') == 'mi-trabajo-limpiar':
            return historial_vacio() if any(limpiar or []) else no_update
        nuevo=estado_sesion(anterior,contexto,ids,tabs)
        return no_update if nuevo==anterior else nuevo

    @app.callback(Output('mi-trabajo-contenido','children'),Input('mi-trabajo-panel','hidden'),
        Input('mi-trabajo-sesion','data'),Input('revision','data'),Input('gmail-version','data'),
        Input('pulso-operativo','n_intervals'))
    def refrescar(hidden,sesion,revision,gmail,pulso):
        if hidden:
            return no_update
        try:
            with connection() as con:
                recientes,pendientes,continuar=consulta(con,sesion)
        except (sqlite3.Error,ValueError,TypeError):
            LOG.exception('No se pudo consultar Mi trabajo')
            return html.P('No se pudo actualizar la consulta. Vuelve a abrir el panel.',className='muted')
        secciones=[]
        if continuar:
            secciones.append(html.Section([html.H5('Continuar trabajando'),_gestion(continuar,True)],className='mi-trabajo-seccion'))
        fichas = [r for r in recientes if 'cid' in r]
        visitas = [r for r in recientes if r.get('kind') == 'visita-detalle']
        gestiones = [r for r in recientes if r.get('kind') in ('respuesta-jornada','resultado-solicitud')]
        vistas = []
        if visitas:
            vistas.extend([html.Small('Visitas consultadas',className='mi-trabajo-meta'), *[_reciente(r) for r in visitas]])
        if fichas:
            vistas.extend([html.Small('Fichas de clientes',className='mi-trabajo-meta'), *[_reciente(r) for r in fichas]])
        if gestiones:
            vistas.extend([html.Small('Gestiones de contacto',className='mi-trabajo-meta'), *[_reciente(r) for r in gestiones]])
        limpiar = html.Button('Limpiar historial', id={'type':'mi-trabajo-limpiar','key':'recientes'},
            n_clicks=0,type='button',className='mi-trabajo-limpiar',
            title='Elimina solo el historial de navegación de esta sesión; no los registros de trabajo.') if vistas else None
        secciones.extend([
            html.Section([html.Div([html.H5('Vistos recientemente'),limpiar],className='mi-trabajo-titulo-fila'),
                *(vistas or [html.P('Todavía no has consultado fichas, visitas ni gestiones en esta sesión.',className='mi-trabajo-vacio')])],className='mi-trabajo-seccion'),
            html.Section([html.H5('Gestiones pendientes'),
                html.Small('Solicitudes abiertas y resultados por registrar.',className='solar-nota-auxiliar'),
                *([_gestion(r) for r in pendientes] or [html.P('No hay otras gestiones pendientes.' if continuar else 'No hay gestiones pendientes.',className='mi-trabajo-vacio')])],className='mi-trabajo-seccion')])
        return secciones
