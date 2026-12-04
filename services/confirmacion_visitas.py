"""Bandeja de salida de confirmaciones: una por solicitud aceptada, no retroactiva."""
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from html import escape
import re
import time
import logging
from database import connection, get_client
from services.fechas import hoy, to_date
from services.capacidad_jornadas import ventana
from services.tiempo_agenda import estado_jornada
from services.plantillas_correo_solar import REMITENTE

LOG = logging.getLogger(__name__)


def esquema_confirmaciones(con):
    con.execute('''CREATE TABLE IF NOT EXISTS gmail_confirmaciones (
        sid INTEGER PRIMARY KEY, vid TEXT NOT NULL, destino TEXT NOT NULL,
        fecha TEXT NOT NULL, jornada TEXT NOT NULL, inicio TEXT NOT NULL,
        fin TEXT NOT NULL, motivo TEXT NOT NULL, duracion INTEGER NOT NULL,
        asunto TEXT NOT NULL, texto TEXT NOT NULL, html TEXT NOT NULL,
        message_id TEXT NOT NULL, estado TEXT NOT NULL, detalle TEXT NOT NULL,
        creada_utc INTEGER NOT NULL, proximo_utc INTEGER NOT NULL,
        enviada_utc INTEGER)''')


def _correo_valido(d):
    return bool(re.fullmatch(r'[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+', d)
                and not d.endswith(('.invalid', '.test', '.example', '.localhost'))
                and d != REMITENTE.lower())


def _fecha_larga(d):
    dias = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
    meses = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
    return f'{dias[d.weekday()].capitalize()} {d.day} de {meses[d.month-1]} de {d.year}'


def plantilla_confirmacion(c, r, inicio, fin):
    fecha = _fecha_larga(to_date(r['fecha']))
    direccion = ' '.join(str(c.get(k) or '').strip() for k in ('calle', 'numero_sintetico')).strip()
    direccion = ', '.join(x for x in (direccion, c.get('comuna')) if x) or 'Dirección registrada en ficha'
    datos = [('Fecha', fecha), ('Jornada', f"{r['jornada']} · {inicio}–{fin}"),
             ('Dirección de referencia', direccion), ('Motivo', r['motivo']), ('Referencia', r['visita'])]
    asunto = 'Solar Manager | Visita técnica confirmada'
    intro = f"Hola, {c['nombre_completo']}: su visita técnica ha quedado confirmada en nuestra agenda."
    preparacion = 'Por favor, facilite el acceso a la instalación y al inversor, y mantenga despejada la zona de trabajo. No manipule equipos eléctricos ni suba a la cubierta.'
    ventana_texto = 'La visita se realizará dentro de la jornada indicada; no corresponde a una hora exacta de llegada.'
    cierre = 'Si necesita cambiar la fecha, responda a este correo para contactar al equipo técnico. No necesita confirmar nuevamente.'
    texto = '\n\n'.join([intro, '\n'.join(f'{k}: {v}' for k,v in datos), ventana_texto, preparacion, cierre, 'Equipo Solar Manager', 'Demostración académica · datos sintéticos.'])
    filas = ''.join(f'<tr><td style="padding:8px 12px;color:#48645A;font-size:13px">{escape(str(k))}</td><td style="padding:8px 12px;font-weight:bold">{escape(str(v))}</td></tr>' for k,v in datos)
    html = f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head><body style="margin:0;background:#EFF3F1;color:#273A35;font-family:Arial,sans-serif;font-size:16px;line-height:1.5"><table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr><td align="center" style="padding:18px 8px"><table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;background:#fff;border:1px solid #D8E2DD;border-radius:12px;overflow:hidden"><tr><td style="background:#164D3D;color:#fff;padding:23px 26px"><div style="font-size:23px;font-weight:bold"><span style="color:#F1C45A">&#9728;</span> Solar Manager</div><div style="font-size:13px;color:#D7E9DF">GESTIÓN FOTOVOLTAICA</div></td></tr><tr><td style="padding:24px 26px"><div style="color:#176F53;font-weight:bold">&#10003; VISITA CONFIRMADA</div><h1 style="font-size:24px;color:#164D3D">Su visita está agendada</h1><p>{escape(intro)}</p><table role="presentation" width="100%" style="background:#E7F0EB;border-radius:8px" cellspacing="0" cellpadding="0">{filas}</table><p style="font-size:14px;color:#48645A">{escape(ventana_texto)}</p><h2 style="font-size:18px;color:#164D3D">Antes de nuestra visita</h2><p>{escape(preparacion)}</p><p>{escape(cierre)}</p><p>Gracias por su colaboración.<br><strong>Equipo Solar Manager</strong></p></td></tr><tr><td style="background:#F7F9F7;padding:16px 26px;color:#60716A;font-size:12px">Solar Manager · Gestión fotovoltaica<br>{escape(REMITENTE)}<br>Demostración académica · datos sintéticos.</td></tr></table></td></tr></table></body></html>'''
    return asunto, texto, html


def encolar_confirmacion(con, sid, destino_respuesta=None):
    """Se ejecuta en la misma transacción que la aceptación. No hace I/O externo."""
    esquema_confirmaciones(con)
    r = con.execute('SELECT * FROM jornada_solicitudes WHERE id=?', (sid,)).fetchone()
    if not r or r['estado'] != 'Aceptada' or not r['visita'] or r['jornada'] == 'Remota':
        return False
    v = con.execute('SELECT * FROM agenda WHERE id_visita=?', (r['visita'],)).fetchone()
    if not v or v['estado'] != 'Confirmada':
        return False
    # Nunca enviar automáticamente a direcciones sintéticas de ficha. Reutilizar
    # exclusivamente el destinatario explícito de una comunicación de esta solicitud.
    d = str(destino_respuesta or '').strip().lower()
    if not d and con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='gmail_envios'").fetchone():
        e = con.execute("""SELECT e.destino FROM gmail_envios e WHERE e.sid=?
            AND (e.estado='Enviado' OR (e.estado='Invalidado' AND EXISTS
                 (SELECT 1 FROM gmail_respuestas q WHERE q.token=e.token)))
            ORDER BY e.creada_utc DESC,e.rowid DESC LIMIT 1""", (sid,)).fetchone()
        d = str(e[0]).strip().lower() if e else ''
    if not _correo_valido(d):
        return False
    _, inicio, fin, _ = ventana(con, to_date(r['fecha']), r['jornada'])
    c = get_client(r['cid'], con)
    asunto, texto, html = plantilla_confirmacion(c, r, inicio, fin)
    ahora = int(time.time())
    cur = con.execute('''INSERT OR IGNORE INTO gmail_confirmaciones
        (sid,vid,destino,fecha,jornada,inicio,fin,motivo,duracion,asunto,texto,html,message_id,estado,detalle,creada_utc,proximo_utc)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (sid,r['visita'],d,r['fecha'],r['jornada'],inicio,fin,r['motivo'],r['duracion'],asunto,texto,html,
         make_msgid(domain='gmail.com'),'Pendiente','',ahora,ahora))
    return bool(cur.rowcount)


def estado_confirmacion(con, sid):
    esquema_confirmaciones(con)
    r = con.execute('SELECT estado, detalle FROM gmail_confirmaciones WHERE sid=?', (sid,)).fetchone()
    if not r:
        return 'Sin correo automático registrado para esta solicitud.'
    estados = {'Pendiente':'Correo de confirmación pendiente de envío.', 'Enviando':'Correo de confirmación en proceso; si persiste, revisar Enviados de Gmail.', 'Enviado':'Correo de confirmación enviado.', 'Incierto':'Envío no verificable. Revisa Enviados de Gmail; no se reenviará automáticamente.', 'Omitido':'Correo de confirmación omitido: la visita cambió o dejó de estar vigente.'}
    return estados.get(r['estado'], r['estado']) + (' Se reintentará la conexión.' if r['estado']=='Pendiente' and r['detalle'] else '')


def procesar_confirmaciones(password, smtp, limite=5):
    """Worker único. Reclama antes de SMTP; no repite un envío de resultado incierto."""
    for _ in range(limite):
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            esquema_confirmaciones(con)
            r = con.execute("SELECT * FROM gmail_confirmaciones WHERE estado='Pendiente' AND proximo_utc<=? ORDER BY creada_utc,sid LIMIT 1", (int(time.time()),)).fetchone()
            if not r:
                return
            v = con.execute('SELECT * FROM agenda WHERE id_visita=?', (r['vid'],)).fetchone()
            actual = con.execute('SELECT * FROM jornada_solicitudes WHERE id=?', (r['sid'],)).fetchone()
            j = con.execute('SELECT jornada FROM jornada_visitas WHERE vid=?', (r['vid'],)).fetchone()
            ventana_actual = ventana(con,to_date(r['fecha']),r['jornada'])[1:3]
            vigente = (v and actual and j and actual['estado']=='Aceptada' and actual['visita']==r['vid']
                       and v['estado']=='Confirmada' and v['fecha']==r['fecha'] and v['hora']==r['inicio']
                       and v['motivo']==r['motivo'] and v['duracion_min']==r['duracion'] and j[0]==r['jornada']
                       and tuple(ventana_actual)==(r['inicio'],r['fin']) and to_date(r['fecha'])>=hoy()
                       and estado_jornada(to_date(r['fecha']),r['inicio'],r['fin'],True) in ('Próxima','En curso'))
            if not vigente:
                con.execute("UPDATE gmail_confirmaciones SET estado='Omitido' WHERE sid=?",(r['sid'],))
                continue
            con.execute("UPDATE gmail_confirmaciones SET estado='Enviando' WHERE sid=?",(r['sid'],))
        msg = EmailMessage()
        msg['From'] = formataddr(('Solar Manager', REMITENTE))
        msg['To'] = r['destino']; msg['Subject'] = r['asunto']; msg['Message-ID'] = r['message_id']; msg['Reply-To'] = REMITENTE
        msg.set_content(r['texto']); msg.add_alternative(r['html'], subtype='html')
        intento = False; enviado = False; error = ''
        try:
            with smtp(password) as s:
                s.login(REMITENTE,password)
                intento = True
                if s.send_message(msg):
                    raise RuntimeError('Destinatario rechazado')
                enviado = True
        except Exception as exc:
            error = type(exc).__name__
            LOG.warning('Confirmación Gmail %s: %s', r['sid'], error)
        with connection() as con:
            estado = 'Enviado' if enviado else ('Incierto' if intento else 'Pendiente')
            con.execute('UPDATE gmail_confirmaciones SET estado=?,detalle=?,proximo_utc=?,enviada_utc=? WHERE sid=? AND estado=\'Enviando\'',
                        (estado,error,int(time.time())+60,int(time.time()) if enviado else None,r['sid']))
