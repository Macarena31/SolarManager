"""Vista y rutas locales de la pauta, compartidas por monitoreo, agenda y recomendaciones."""
from urllib.parse import urlencode, quote
from dash import html
import dash_bootstrap_components as dbc
from services.generacion_pautas import pauta
from services.fechas import fecha_visible, evidencia_fecha_visible
from services.conocimiento_tecnico import FUENTES
from config import ROOT


def vista_pauta(key):
    partes=key.split('|',2)
    if len(partes)!=3: raise ValueError('Referencia de pauta inválida.')
    cid,origen,referencia=partes
    p=pauta(cid,origen,referencia)
    c,i,v=p['cliente'],p['instalacion'],p['visita']
    def dato(label, value):
        return html.Div([html.Div(label, className='visit-label'), html.Div(value, className='visit-value')])
    body = [
        html.Div([html.Small(p['iid'], className='visit-label'), html.H5(c['nombre_completo'], className='visit-name'), html.Div(p['direccion'])]),
        html.Div([
            dato('Módulos fotovoltaicos', f"{i.get('cantidad_paneles','—')} paneles · {i.get('modelo_panel','—')}"),
            dato('Potencia DC', f"{i.get('potencia_dc_kwp','—')} kWp"),
            dato('Inversor', i.get('modelo_inversor','—')),
        ], className='visit-summary'),
        html.Section([html.H6('Preparación'), html.Div([dato('Dificultad de acceso', c.get('dificultad_acceso') or 'Sin dato'), dato('Observaciones de acceso', c.get('observaciones_acceso') or 'Sin observaciones')], className='visit-preparation')], className='visit-section'),
    ]
    if v:
        body.append(html.Section([html.H6('Visita vinculada'), html.P(f"Visita {v['id_visita']} · {fecha_visible(v['fecha'])} · {v['ventana']} · {v['motivo']}")], className='visit-section'))
    body += [html.Section([html.H6('Evidencia original de la visita' if v else 'Evidencia registrada'), html.Div(html.Ul([html.Li(f"{a['tipo_alerta']} · {fecha_visible(a['fecha_deteccion'])} · {evidencia_fecha_visible(a['descripcion'])}") for a in p['alertas']]) if p['alertas'] else html.P('Sin alertas vinculadas. Revisar antecedentes.'), className='visit-evidence')], className='visit-section'), html.Div('Orden propuesto por Solar Manager. No sustituye el manual específico ni los procedimientos de seguridad. Las posibles causas deben verificarse.', className='pauta-safety')]
    grupo=None
    for item in p['items']:
        if grupo!=item['grupo']: grupo=item['grupo']; body.append(html.H6(grupo,className='pauta-group'))
        ref=html.A(FUENTES[item['fuente']][0]+' · '+item['seccion'],href='/solar-manual/'+quote(item['fuente']),target='_blank') if item['fuente'] else 'Regla operativa Solar Manager'
        body.append(html.Div([html.Div(item['texto']),html.Small(ref,className='muted')],className='pauta-item'))
    if p['faltantes']: body.append(dbc.Alert([html.Strong('Documentación pendiente'),html.Ul([html.Li(x) for x in p['faltantes']],className='mb-0')],color='warning'))
    body += [html.Small('La pauta se genera con los antecedentes disponibles al consultarla. No guarda resultados de inspección; para ello utiliza el registro de mantención.',className='muted d-block mb-2'),html.A(
        'Descargar pauta PDF',
        href='/solar-pauta.pdf?' + urlencode(dict(cid=cid, origen=origen, referencia=referencia)),
        download=f"Pauta_{p['iid']}.pdf",
        className='btn btn-success',
    )]
    # El enlace está disponible antes de recorrer la pauta completa.
    download=body.pop()
    body.insert(0,html.Div(download,className='pauta-download'))
    return 'Pauta técnica',[html.Div(body,className='visit-executive pauta-executive')]


def registrar_rutas_pauta(app):
    from flask import abort, request, send_file, send_from_directory
    @app.server.route('/solar-pauta.pdf')
    def descargar_pauta():
        from services.exportacion_pauta_pdf import pdf_pauta
        try:
            p=pauta(request.args.get('cid',''),request.args.get('origen','vivo'),request.args.get('referencia',''))
        except (ValueError,KeyError): abort(404)
        return send_file(pdf_pauta(p),mimetype='application/pdf',as_attachment=True,download_name=f"Pauta_{p['iid']}.pdf",max_age=0)
    @app.server.route('/solar-manual/<fuente>')
    def abrir_manual(fuente):
        if fuente not in FUENTES: abort(404)
        return send_from_directory(ROOT/'ingenieria_datos'/'documentacion',FUENTES[fuente][1],mimetype='application/pdf')
