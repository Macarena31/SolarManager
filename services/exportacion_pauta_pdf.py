"""Orden de trabajo imprimible a partir de la pauta técnica de Solar Manager."""
from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    Flowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
    Spacer, Table, TableStyle,
)

from services.conocimiento_tecnico import FUENTES
from services.fechas import fecha_visible, evidencia_fecha_visible


VERDE = colors.HexColor('#174F43')
TINTA = colors.HexColor('#202D2A')
GRIS = colors.HexColor('#52645F')
LINEA = colors.HexColor('#B9C7C1')
CLARO = colors.HexColor('#EFF4F1')
MARGEN = 36
ANCHO = A4[0] - 2 * MARGEN - 12  # margen interno del frame ReportLab


class Casilla(Flowable):
    """Casilla vectorial vacía, apta para impresión en blanco y negro."""
    def __init__(self, lado=10):
        super().__init__()
        self.width = self.height = lado

    def draw(self):
        self.canv.setStrokeColor(TINTA)
        self.canv.setLineWidth(0.7)
        self.canv.rect(0, 0, self.width, self.height, stroke=1, fill=0)


def _valor(v, defecto='Sin dato'):
    return defecto if v is None or str(v).strip() in ('', 'nan', 'None') else str(v)


def _numero(v, dec=2):
    try:
        return f'{float(v):.{dec}f}'.replace('.', ',') if v is not None else 'Sin dato'
    except (ValueError, TypeError):
        return _valor(v)


def _fecha(v):
    try:
        return fecha_visible(v)
    except (ValueError, TypeError):
        return _valor(v)


def pdf_pauta(p):
    """Devuelve BytesIO; conserva la interfaz utilizada por la ruta Flask."""
    out = BytesIO()
    doc = SimpleDocTemplate(
        out, pagesize=A4, leftMargin=MARGEN, rightMargin=MARGEN,
        topMargin=58, bottomMargin=43, title='Solar Manager - Orden de trabajo',
        author='Solar Manager',
    )
    estilos = {
        'titulo': ParagraphStyle('titulo', fontName='Helvetica-Bold', fontSize=19, leading=22, textColor=VERDE, spaceAfter=4),
        'sub': ParagraphStyle('sub', fontName='Helvetica', fontSize=9, leading=12, textColor=GRIS, spaceAfter=6),
        'seccion': ParagraphStyle('seccion', fontName='Helvetica-Bold', fontSize=11, leading=14, textColor=VERDE, spaceBefore=9, spaceAfter=5, keepWithNext=True),
        'cuerpo': ParagraphStyle('cuerpo', fontName='Helvetica', fontSize=9, leading=11.5, textColor=TINTA),
        'mini': ParagraphStyle('mini', fontName='Helvetica', fontSize=7.6, leading=9.4, textColor=GRIS),
        'etiqueta': ParagraphStyle('etiqueta', fontName='Helvetica-Bold', fontSize=8.1, leading=10, textColor=GRIS),
        'cab': ParagraphStyle('cab', fontName='Helvetica-Bold', fontSize=8, leading=10, textColor=VERDE),
        'centro': ParagraphStyle('centro', fontName='Helvetica-Bold', fontSize=7.8, leading=9.5, alignment=1, textColor=VERDE),
    }
    def para(t, s='cuerpo'):
        return Paragraph(escape(str(t)), estilos[s])

    def campo(k, v):
        return [para(k, 'etiqueta'), Spacer(1, 2), para(v)]

    def tabla(rows, widths, header=False, extra=(), row_heights=None):
        t = Table(rows, colWidths=widths, repeatRows=1 if header else 0, rowHeights=row_heights, hAlign='LEFT')
        t.setStyle(TableStyle([
            ('GRID', (0,0), (-1,-1), .45, LINEA),
            ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ('LEFTPADDING', (0,0), (-1,-1), 7),
            ('RIGHTPADDING', (0,0), (-1,-1), 7),
            ('TOPPADDING', (0,0), (-1,-1), 5),
            ('BOTTOMPADDING', (0,0), (-1,-1), 5),
        ] + ([('BACKGROUND', (0,0), (-1,0), CLARO)] if header else []) + list(extra)))
        return t

    c, i, v = p['cliente'], p['instalacion'], p['visita']
    remota = bool(p['items']) and all(x['grupo'].startswith('1 · Verificación remota') for x in p['items'])
    titulo = 'Ficha de verificación remota' if remota else 'Orden de trabajo técnica'
    story = [para(titulo, 'titulo'), para(f"{p['iid']}  |  {p['cid']}  |  Emitida: {p['fecha']}", 'sub')]
    story.append(para('01  Identificación y preparación', 'seccion'))
    story.append(tabla([
        [campo('CLIENTE', c['nombre_completo']), campo('DIRECCIÓN', p['direccion'])],
        [campo('PROPIEDAD / ACCESO', f"{_valor(c.get('tipo_propiedad'))} · {_valor(c.get('pisos'))} piso(s) · {_valor(c.get('cubierta'))} · dificultad: {_valor(c.get('dificultad_acceso'))}"), campo('EQUIPAMIENTO / ACCESO', f"{_valor(c.get('equipamiento'))}. {_valor(c.get('observaciones_acceso'), 'Sin observaciones')}")],
        [campo('MÓDULOS FV', f"{_valor(i.get('cantidad_paneles'))} × {_valor(i.get('potencia_wp'))} Wp · {_valor(i.get('marca_panel'))} {_valor(i.get('modelo_panel'))}"), campo('INVERSOR / POTENCIA', f"{_valor(i.get('marca_inversor'))} {_valor(i.get('modelo_inversor'))} · AC {_numero(i.get('potencia_ac_kw'))} kW / DC {_numero(i.get('potencia_dc_kwp'),3)} kWp")],
        [campo('CONFIGURACIÓN REGISTRADA', f"Strings: {_valor(i.get('n_strings'))} · módulos/string: {_valor(i.get('paneles_por_string'))}"), campo('MONTAJE / ORIENTACIÓN', f"{_valor(i.get('tipo_montaje'))} · {_valor(i.get('orientacion'))} · inclinación {_valor(i.get('inclinacion_grados'))}°")],
        [campo('MÓDULO: VALORES NOMINALES DE REFERENCIA', f"Vmp {_numero(i.get('vmp_v'))} V · Imp {_numero(i.get('imp_a'))} A · Voc {_numero(i.get('voc_v'))} V · Isc {_numero(i.get('isc_a'))} A"), campo('RELACIÓN DC/AC', f"{_numero(i.get('ratio_dc_ac'),3)} · Valores de catálogo; no son límites de aceptación en terreno.")],
    ], [ANCHO/2]*2))
    if v:
        visita = f"{_valor(v.get('id_visita'))} · {_fecha(v.get('fecha'))} · {_valor(v.get('ventana'))} · {_valor(v.get('duracion_min'))} min · {_valor(v.get('estado'))}"
        motivo = _valor(v.get('motivo'))
    else:
        visita = 'Sin visita vinculada a esta pauta.'
        motivo = ' / '.join(dict.fromkeys(a['tipo_alerta'] for a in p['alertas'])) or 'Revisar antecedentes'
    story.append(Spacer(1,5))
    story.append(tabla([[campo('VISITA / ESTADO', visita), campo('MOTIVO', motivo)], [campo('TÉCNICO', '________________________________'), campo('FECHA Y HORA EFECTIVAS', '________________________________')]], [ANCHO/2]*2))
    story.append(para('02  Evidencia disponible', 'seccion'))
    arows = [[para('Evento / ID','cab'), para('Detección','cab'), para('Evidencia registrada','cab')]]
    for a in p['alertas']:
        arows.append([para(f"{a['tipo_alerta']} · {_valor(a.get('id_alerta'))}"), para(_fecha(a.get('fecha_deteccion'))), para(evidencia_fecha_visible(a['descripcion']))])
    if not p['alertas']:
        arows.append([para('Sin alertas vinculadas'), para('-'), para('Revisar motivo y antecedentes.')])
    story.append(tabla(arows,[ANCHO*.33,ANCHO*.16,ANCHO*.51],header=True))
    if p.get('telemetria'):
        from services.generacion_energetica import ZONA
        t = p['telemetria']
        stamp = datetime.fromtimestamp(t['instante_utc'],ZONA).strftime('%d/%m/%Y %H:%M:%S')
        obs, exp = t.get('potencia_observada_kw'), t.get('potencia_esperada_kw')
        story.append(Spacer(1,5))
        story.append(para(f"Última muestra emulada: {stamp} · {_valor(t.get('estado_comunicacion'))} · Observada {_numero(obs)} kW / esperada {_numero(exp)} kW",'mini'))
    else:
        story.append(Spacer(1,5))
        story.append(para('Sin muestra instantánea almacenada al emitir la pauta.','mini'))
    if p['faltantes']:
        story.append(para('Documentación pendiente / restricción', 'seccion'))
        story.append(tabla([[para(x)] for x in p['faltantes']],[ANCHO],extra=[('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#F7F3E7'))]))
    story.append(Spacer(1,7))
    story.append(para('Pauta operativa de Solar Manager: no constituye diagnóstico definitivo ni reemplaza el manual específico o los procedimientos de seguridad. Datos del escenario sintético.','mini'))

    def lista(grupos):
        for grupo, items in grupos:
            rows = [[para('Comprobación / referencia','cab'),para('C','centro'),para('H','centro'),para('N/A','centro'),para('N/R','centro'),para('Hallazgo / nota breve','cab')]]
            for item in items:
                ref = FUENTES[item['fuente']][0]+' · '+item['seccion'] if item['fuente'] else 'Regla operativa Solar Manager'
                rows.append([[para(item['texto']),Spacer(1,2),para(ref,'mini')],Casilla(),Casilla(),Casilla(),Casilla(),''])
            story.append(para(grupo,'seccion'))
            story.append(tabla(rows,[ANCHO-4*25-105,25,25,25,25,105],header=True,extra=[('ALIGN',(1,1),(4,-1),'CENTER'),('VALIGN',(1,1),(4,-1),'MIDDLE'),('LEFTPADDING',(1,0),(4,-1),2),('RIGHTPADDING',(1,0),(4,-1),2)]))

    grupos=[]
    for item in p['items']:
        if not grupos or grupos[-1][0]!=item['grupo']:
            grupos.append((item['grupo'],[]))
        grupos[-1][1].append(item)
    story.append(para('Preparación previa / observaciones de acceso', 'seccion'))
    story.append(tabla([[''],[''],['']],[ANCHO],row_heights=[27,27,27]))
    story.append(PageBreak())
    story.append(para('Registro de comprobaciones','titulo'))
    story.append(para('Marcar una casilla por fila: C = conforme · H = hallazgo · N/A = no aplica · N/R = no revisado.','sub'))
    lista(grupos)
    # Resultados en una hoja independiente: espacio suficiente para escribir, sin comprimir las pautas.
    story.append(PageBreak())
    story.append(para('Resultados y seguimiento','titulo'))
    if not remota:
        story.append(para('03  Mediciones comparables antes y después','seccion'))
        story.append(para('Registrar solo mediciones disponibles y condiciones de observación. No evaluar rendimiento cuando la irradiancia es insuficiente o faltan datos.','sub'))
        medidas=['Hora de medición','Irradiancia (W/m²)','Potencia observada (kW)','Potencia esperada (kW)','Rendimiento relativo (%)','Comunicación / código de alarma']
        story.append(tabla([[para('Variable','cab'),para('Antes','cab'),para('Después','cab')]]+[[para(x),'',''] for x in medidas],[ANCHO*.40,ANCHO*.30,ANCHO*.30],header=True,row_heights=[23]+[30]*len(medidas)))
    else:
        story.append(para('03  Registro de verificación remota','seccion'))
        story.append(tabla([[campo('CANAL Y HORA DE CONTACTO','____________________________'),campo('ÚLTIMA TRANSMISIÓN','____________________________')],[campo('RESPUESTA DEL CLIENTE','____________________________'),campo('ESTADO DE COMUNICACIÓN POSTERIOR','____________________________')]], [ANCHO/2]*2))
    story.append(para('04  Hallazgos y trabajo efectuado','seccion'))
    story.append(tabla([[para('Hallazgo / causa comprobada','cab'),para('Acción realizada / pendiente','cab')]]+[['',''] for _ in range(4)],[ANCHO/2]*2,header=True,row_heights=[23]+[32]*4))
    story.append(para('05  Resultado operativo','seccion'))
    opciones = ['Trabajo efectuado','Intervención parcial','No realizado','Requiere nueva visita','En seguimiento','Pendiente de verificar'] if not remota else ['Comunicación recuperada','Persiste el problema','Sin respuesta','Requiere visita','En seguimiento','Pendiente de verificar']
    rows=[]
    for a,b in zip(opciones[::2],opciones[1::2]):
        rows.append([Casilla(),para(a),Casilla(),para(b)])
    story.append(tabla(rows,[21,ANCHO/2-21,21,ANCHO/2-21],extra=[('VALIGN',(0,0),(-1,-1),'MIDDLE'),('ALIGN',(0,0),(0,-1),'CENTER'),('ALIGN',(2,0),(2,-1),'CENTER')]))
    story.append(Spacer(1,6))
    story.append(tabla([[campo('PRÓXIMA ACCIÓN / FECHA','________________________________'),campo('FIRMA O IDENTIFICACIÓN DEL TÉCNICO','________________________________')]], [ANCHO/2]*2))
    story.append(Spacer(1,7))
    story.append(para('Una mejora instantánea no demuestra recuperación sostenida. Registrar los resultados en Solar Manager; completar esta hoja no modifica SQLite.','mini'))

    def marco(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(VERDE)
        canvas.setFont('Helvetica-Bold', 11)
        canvas.drawString(MARGEN+6,A4[1]-32,'SOLAR MANAGER')
        canvas.setFillColor(GRIS)
        canvas.setFont('Helvetica', 8)
        canvas.drawRightString(A4[0]-MARGEN-6,A4[1]-32,f"{p['iid']}  |  {c['nombre_completo']}")
        canvas.setStrokeColor(LINEA)
        canvas.line(MARGEN+6,A4[1]-40,A4[0]-MARGEN-6,A4[1]-40)
        canvas.line(MARGEN+6,36,A4[0]-MARGEN-6,36)
        canvas.drawString(MARGEN+6,24,'Uso técnico · Escenario sintético')
        canvas.drawRightString(A4[0]-MARGEN-6,24,f'Página {doc.page}')
        canvas.restoreState()
    doc.build(story,onFirstPage=marco,onLaterPages=marco)
    out.seek(0)
    return out
