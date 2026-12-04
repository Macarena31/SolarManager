"""Vista y rutas locales de la pauta, compartidas por monitoreo, agenda y recomendaciones."""
from urllib.parse import urlencode, quote
from dash import html
import dash_bootstrap_components as dbc
from services.generacion_pautas import pauta
from services.conocimiento_tecnico import FUENTES
from config import ROOT


def vista_pauta(key):
    partes=key.split('|',2)
    if len(partes)!=3: raise ValueError('Referencia de pauta inválida.')
    cid,origen,referencia=partes
    p=pauta(cid,origen,referencia)
    c,i,v=p['cliente'],p['instalacion'],p['visita']
    body=[html.H5(c['nombre_completo']),html.P(f"{p['iid']} · {p['direccion']}"),html.P(f"{i.get('cantidad_paneles','—')} paneles {i.get('modelo_panel','—')} · {i.get('potencia_dc_kwp','—')} kWp · Inversor {i.get('modelo_inversor','—')}"),html.P('Acceso: '+str(c.get('dificultad_acceso') or 'Sin dato')+' · '+str(c.get('observaciones_acceso') or 'Sin observaciones'))]
    if v: body.append(html.P(f"Visita {v['id_visita']} · {v['fecha']} · {v['ventana']} · {v['motivo']}"))
    body += [html.H6('Evidencia registrada'),html.Ul([html.Li(f"{a['tipo_alerta']} · {a['fecha_deteccion']} · {a['descripcion']}") for a in p['alertas']]) if p['alertas'] else html.P('Sin alertas vinculadas. Revisar antecedentes.'),dbc.Alert('Orden propuesto por Solar Manager. No sustituye el manual específico ni los procedimientos de seguridad. Las posibles causas deben verificarse.',color='light')]
    grupo=None
    for item in p['items']:
        if grupo!=item['grupo']: grupo=item['grupo']; body.append(html.H6(grupo,className='mt-3'))
        ref=html.A(FUENTES[item['fuente']][0]+' · '+item['seccion'],href='/solar-manual/'+quote(item['fuente']),target='_blank') if item['fuente'] else 'Regla operativa Solar Manager'
        body.append(html.Div([html.Div(item['texto']),html.Small(ref,className='muted')],className='border rounded p-2 mb-2'))
    if p['faltantes']: body.append(dbc.Alert([html.Strong('Documentación pendiente'),html.Ul([html.Li(x) for x in p['faltantes']],className='mb-0')],color='warning'))
    body += [html.Small('La pauta se genera con los antecedentes disponibles al consultarla. No guarda resultados de inspección; para ello utiliza el registro de mantención.',className='muted d-block mb-2'),html.A(
        'Descargar pauta PDF',
        href='/solar-pauta.pdf?' + urlencode(dict(cid=cid, origen=origen, referencia=referencia)),
        download=f"Pauta_{p['iid']}.pdf",
        className='btn btn-success',
    )]
    # El enlace está disponible antes de recorrer la pauta completa.
    download=body.pop()
    body.insert(0,html.Div(download,className='mb-3'))
    return 'Pauta técnica',body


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
