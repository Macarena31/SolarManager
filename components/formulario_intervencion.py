"""Formulario principal breve; información complementaria plegable."""
import json
from datetime import datetime
from dash import dcc, html
import dash_bootstrap_components as dbc
from database import connection, get_client
from services.fechas import hoy, to_date, modo_reloj
from services.tiempo_agenda import ZONA, permite_registrar
from services.registro_intervenciones import ACTIVIDADES, RESULTADOS, ESTADOS, clave_item, items_inspeccion, casos_vinculados, migrar_registro
from components.comunes import field, options, action, table, link_cliente


def formulario(cid,vid=None):
    with connection() as con:
        c=get_client(cid,con); d=hoy()
        if vid:
            v=con.execute('SELECT * FROM agenda WHERE id_visita=? AND id_cliente=?',(vid,cid)).fetchone()
            if not v or not permite_registrar(con,v): raise ValueError('El registro estará disponible desde el inicio de la visita y solo mientras esté pendiente.')
            d=to_date(v['fecha'])
        items=items_inspeccion(con,cid,vid)
        casos=casos_vinculados(con,vid)
        from services.recuperacion_simulada import opciones_recuperacion
        simulables=opciones_recuperacion(con,cid,casos,vid) if modo_reloj()=='real' else []
    detail=[]
    for item in items:
        k=clave_item(item)
        detail.append(html.Div([html.Small(item['grupo'],className='muted'),html.Div(item['texto']),field(k,'Resultado','No revisado',options=options(ESTADOS),searchable=False),field(k+'-nota','Hallazgo / observación (opcional)',typ='textarea',rows=1)],className='interv-item'))
    return 'Registrar intervención',[
        html.H5(link_cliente(cid,c['nombre_completo'],'intervencion')),
        html.P(f'Visita {vid} · {d:%d/%m/%Y}' if vid else 'Intervención sin visita vinculada'),
        html.Small('Problemas vinculados: '+ ' / '.join(x['tipo_alerta'] for x in casos),className='muted') if casos else None,
        field('maint-date','Fecha de intervención',str(d),'date',disabled=bool(vid),max=str(hoy())),
        dbc.Label('Actividades efectivamente realizadas',className='fw-semibold'),
        dcc.Checklist(id={'type':'field','name':'maint-activities'},options=options(ACTIVIDADES),value=[],className='solar-activities',labelStyle={'display':'block','padding':'3px 0'},inputStyle={'marginRight':'8px'}),
        field('maint-result','Resultado del trabajo',None,options=options(RESULTADOS),searchable=False,placeholder='Seleccionar resultado'),
        field('maint-observation','Observaciones (obligatorias si queda trabajo pendiente)',typ='textarea',rows=2),
        html.Details([html.Summary('Registrar detalle de inspección (opcional)',className='fw-semibold'),html.P('Completa solo los puntos que deseas conservar en el historial. No necesitas transcribir la pauta impresa completa.',className='muted small'),*detail],className='interv-extra'),
        html.Details([html.Summary('Recuperar mediciones antes y después (opcional)',className='fw-semibold'),html.P('Indica las horas reales de inicio y fin. Se recuperan automáticamente las muestras almacenadas hasta 5 minutos antes del inicio y hasta 5 minutos después del fin. Si no hay muestras no se inventan.',className='muted small'),dbc.Row([dbc.Col(field('maint-start','Hora real de inicio',None,'time'),md=6),dbc.Col(field('maint-end','Hora real de término',None,'time'),md=6)])],className='interv-extra'),
        html.Details([html.Summary('Emular recuperación energética (escenario sintético)',className='fw-semibold'),html.P('Solo para la demostración: selecciona las fallas que deseas simular como corregidas. Requiere marcar Reparación correctiva y trabajo completado o en seguimiento. No cambia el pasado ni da por resuelta la alerta.',className='muted small'),dcc.Checklist(id={'type':'field','name':'maint-simular'},options=options(simulables),value=[],labelStyle={'display':'block','padding':'3px 0'},inputStyle={'marginRight':'8px'})],className='interv-extra') if simulables else None,
        html.Small('La limpieza registrada en modo real modifica únicamente la suciedad simulada futura.',className='muted d-block') if modo_reloj()=='real' else None,
        html.Small('Guardar registra el trabajo, no certifica la recuperación energética. Solo una preventiva completada renueva su vencimiento.',className='muted d-block my-2'),
        action('maintenance',f'{cid}|{vid}' if vid else cid,'Guardar intervención','success')]


def detalle_registrado(mid):
    with connection() as con:
        migrar_registro(con)
        row=con.execute('SELECT * FROM detalle_intervenciones WHERE mid=?',(mid,)).fetchone()
        if not row: raise ValueError('No existe un registro complementario para esta intervención.')
        r=dict(row); c=get_client(r['cid'],con)
        from database import notas_manuales
        notas=notas_manuales(con,mantenimiento=mid)
        from services.recuperacion_simulada import ultimos_efectos
        efectos=[e for e in ultimos_efectos(c['id_instalacion'],con) if e['mid']==mid]
    from components.comunes import commits_manuales
    checklist=json.loads(r['inspeccion']); m=json.loads(r['mediciones']); acts=json.loads(r['actividades'])
    def medida(x,k):
        if not x or x.get(k) is None:return 'Sin dato'
        return f"{x[k]:.2f}" if isinstance(x[k],(int,float)) else str(x[k])
    def hora(x):return datetime.fromtimestamp(x['instante_utc'],ZONA).strftime('%d/%m/%Y %H:%M:%S') if x else 'Sin muestra'
    a,b=m.get('antes'),m.get('despues')
    return 'Intervención registrada', [html.Div([
        html.Div([html.Small(mid, className='visit-label'), html.H5(c['nombre_completo'], className='visit-name')]),
        html.Div([
            html.Div([html.Div('Visita vinculada', className='visit-label'), html.Div(r['vid'] or 'Sin visita vinculada', className='visit-value')]),
            html.Div([html.Div('Fecha de intervención', className='visit-label'), html.Div(f"{to_date(r['fecha']):%d/%m/%Y}", className='visit-value')]),
            html.Div([html.Div('Resultado', className='visit-label'), html.Div(r['resultado'], className='visit-value')]),
        ], className='visit-summary'),
        html.Div([
            html.Section([html.H6('Actividades'), html.Ul([html.Li(x) for x in acts])], className='visit-section'),
            html.Section([html.H6('Observaciones'), commits_manuales([n for n in notas if n['campo']=='Observación de intervención']) or html.P(r['observacion'] or 'Sin observaciones adicionales.')], className='visit-section'),
        ], className='record-grid'),
        html.Section([html.H6('Detalle de inspección'), table(['Comprobación','Resultado','Observación'],[[i['texto'],i['resultado'],commits_manuales([n for n in notas if n['campo']==i['texto']]) or i['nota'] or '—'] for i in checklist]) if checklist else html.P('No se registró detalle opcional.',className='muted')], className='visit-section record-section'),
        html.Section([html.H6('Mediciones recuperadas'), table(['Variable','Antes','Después'],[['Instante de muestra',hora(a),hora(b)],*[[label,medida(a,k),medida(b,k)] for label,k in [('Potencia observada (kW)','potencia_observada_kw'),('Potencia esperada (kW)','potencia_esperada_kw'),('Irradiancia (W/m²)','irradiancia_w_m2'),('Rendimiento relativo (%)','rendimiento_pct'),('Comunicación','estado_comunicacion')]]]) if m else html.P('No se indicaron horas reales para recuperar muestras.',className='muted')], className='visit-section record-section'),
        dbc.Alert([html.Strong('Cambios del escenario sintético'),html.Ul([html.Li(f"{e['tipo']} · desde {datetime.fromtimestamp(e['efecto_utc'],ZONA):%d/%m/%Y %H:%M:%S}") for e in efectos]),html.Small('Las nuevas muestras reflejarán estos cambios; el historial permanece intacto.')],color='info') if efectos else None,
        html.Div(html.Small('Las mediciones instantáneas no prueban recuperación sostenida.',className='muted'), className='visit-evidence') if (a or b) else None,
    ], className='visit-executive intervention-record')]
