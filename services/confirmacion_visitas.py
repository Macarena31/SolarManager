"""Bandeja de salida de confirmaciones: una por solicitud aceptada, no retroactiva."""
from services.nomenclatura_jornadas import jornada_visible
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from html import escape
import re
import json
import time
import logging
from database import connection, get_client, event
from services.fechas import hoy, to_date
from services.capacidad_jornadas import ventana
from services.tiempo_agenda import estado_jornada
from services.plantillas_correo_solar import REMITENTE, renderizar, direccion_publica, mensaje_mime
from datetime import datetime, timedelta, time as hora_local
from zoneinfo import ZoneInfo
from services.capacidad_jornadas import esquema, jornada_hora
from services.agenda import minutes, hhmm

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


def datos_visita_anterior(con, vid):
    esquema(con)
    v=con.execute('SELECT * FROM agenda WHERE id_visita=?',(vid,)).fetchone()
    if not v: return None
    j=con.execute('SELECT jornada FROM jornada_visitas WHERE vid=?',(vid,)).fetchone()
    if j:
        from services.capacidad_jornadas import horario_visita
        ini,fin=horario_visita(con,vid,v['fecha'],j[0])
        return dict(fecha=v['fecha'],jornada=j[0],inicio=ini,fin=fin)
    # Visita histórica con hora exacta: no atribuirle una jornada inexistente.
    return dict(fecha=v['fecha'],jornada='Horario anterior',inicio=v['hora'],fin=hhmm(minutes(v['hora'])+int(v['duracion_min'])))


def plantilla_confirmacion(c, r, inicio, fin, anterior=None, *, preview=False):
    cambio=bool(anterior and (to_date(anterior['fecha'])!=to_date(r['fecha']) or anterior['jornada']!=r['jornada'] or anterior['inicio']!=inicio))
    return renderizar('C06' if cambio else 'C02', nombre=c['nombre_completo'],motivo=r['motivo'],fecha=r['fecha'],jornada=r['jornada'],inicio=inicio,fin=fin,direccion=direccion_publica(c),anterior=anterior,ampliacion=bool(anterior and not cambio),preview=preview)


def encolar_confirmacion(con, sid, destino_respuesta=None, anterior=None):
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
            AND e.estado='Enviado'
            ORDER BY e.creada_utc DESC,e.rowid DESC LIMIT 1""", (sid,)).fetchone()
        d = str(e[0]).strip().lower() if e else ''
    if not _correo_valido(d):
        return False
    _, inicio, fin, _ = ventana(con, to_date(r['fecha']), r['jornada'])
    c = get_client(r['cid'], con)
    asunto, texto, html = plantilla_confirmacion(c, r, inicio, fin, anterior)
    ahora = int(time.time())
    cur = con.execute('''INSERT OR IGNORE INTO gmail_confirmaciones
        (sid,vid,destino,fecha,jornada,inicio,fin,motivo,duracion,asunto,texto,html,message_id,estado,detalle,creada_utc,proximo_utc)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (sid,r['visita'],d,r['fecha'],r['jornada'],inicio,fin,r['motivo'],r['duracion'],asunto,texto,html,
         make_msgid(domain='gmail.com'),'Pendiente','',ahora,ahora))
    if cur.rowcount:
        encolar_recordatorio(con, sid, v, r, c, d, inicio, fin, ahora)
    return bool(cur.rowcount)


def confirmacion_vigente(con, vid):
    """Datos de la última aceptación de la visita, nunca de una solicitud antigua."""
    esquema(con); esquema_confirmaciones(con)
    v=con.execute("SELECT * FROM agenda WHERE id_visita=? AND estado='Confirmada'",(vid,)).fetchone()
    r=con.execute("SELECT * FROM jornada_solicitudes WHERE visita=? AND estado='Aceptada' ORDER BY id DESC LIMIT 1",(vid,)).fetchone()
    j=con.execute('SELECT jornada FROM jornada_visitas WHERE vid=?',(vid,)).fetchone()
    if not v or not r or not j or r['jornada']!=j[0] or r['fecha']!=v['fecha'] or r['motivo']!=v['motivo'] or r['duracion']!=v['duracion_min']:
        return None
    _,ini,fin,_=ventana(con,to_date(v['fecha']),j[0])
    if v['hora']!=ini or estado_jornada(to_date(v['fecha']),ini,fin,True) not in ('Próxima','En curso'):
        return None
    conf=con.execute('SELECT * FROM gmail_confirmaciones WHERE sid=?',(r['id'],)).fetchone()
    c=get_client(r['cid'],con)
    anterior=json.loads(r['ventana_anterior']) if r['ventana_anterior'] else None
    if not anterior and r['anterior']:
        # Para registros previos a la migración, solo utilizar una ventana anterior
        # verificable en la confirmación de la aceptación inmediatamente precedente.
        prev=con.execute("SELECT id FROM jornada_solicitudes WHERE visita=? AND estado='Aceptada' AND id<? ORDER BY id DESC LIMIT 1",(vid,r['id'])).fetchone()
        if prev:
            a=con.execute('SELECT fecha,jornada,inicio,fin FROM gmail_confirmaciones WHERE sid=?',(prev[0],)).fetchone()
            if a: anterior=dict(a)
    return dict(v=v,r=r,c=c,inicio=ini,fin=fin,anterior=anterior,conf=conf)


def encolar_confirmacion_manual(con, vid, sid, destino, esperado):
    """Solicitud explícita de envío/reenvío. Debe ejecutarse con BEGIN IMMEDIATE."""
    datos=confirmacion_vigente(con,vid)
    if not datos or datos['r']['id']!=int(sid):
        raise ValueError('La visita cambió o ya no admite confirmación. Vuelve a abrir su detalle.')
    v,r,c,conf=(datos[k] for k in ('v','r','c','conf'))
    if (conf['message_id'] if conf else 'nuevo')!=esperado:
        raise ValueError('El estado del envío cambió. Vuelve a abrir su detalle.')
    if conf and conf['estado'] in ('Pendiente','Enviando','Incierto'):
        raise ValueError('Ya hay un envío pendiente o no verificable. Revisa su estado y Enviados de Gmail.')
    d=str(destino or '').strip().lower()
    if not _correo_valido(d): raise ValueError('Indica un correo autorizado válido.')
    if not conf:
        encolada=encolar_confirmacion(con,r['id'],d,datos['anterior'])
        if encolada:
            event(con,r['cid'],v['id_instalacion'],hoy(),'Comunicación','Envío de confirmación solicitado','Confirmación de visita puesta en cola de Gmail.',str(r['id']),sid=r['id'],vid=vid)
        return encolada
    # Reenvío explícito: conservar eventos anteriores en Bitácora, con un nuevo Message-ID.
    asunto,texto,html=plantilla_confirmacion(c,r,datos['inicio'],datos['fin'],datos['anterior'])
    ahora=int(time.time())
    con.execute("""UPDATE gmail_confirmaciones SET destino=?,inicio=?,fin=?,asunto=?,texto=?,html=?,message_id=?,estado='Pendiente',detalle='',creada_utc=?,proximo_utc=? WHERE sid=?""",
                (d,datos['inicio'],datos['fin'],asunto,texto,html,make_msgid(domain='gmail.com'),ahora,ahora,r['id']))
    esquema_avisos(con)
    # No duplicar avisos ya enviados. El destino explícito nuevo se usa solo para el aviso pendiente.
    con.execute("UPDATE gmail_avisos SET destino=? WHERE sid=? AND codigo='C03' AND estado='Pendiente'",(d,r['id']))
    encolar_recordatorio(con,r['id'],v,r,c,d,datos['inicio'],datos['fin'],ahora)
    event(con,r['cid'],v['id_instalacion'],hoy(),'Comunicación','Reenvío de confirmación solicitado',asunto,str(r['id']),sid=r['id'],vid=vid)
    return True


def estado_confirmacion(con, sid):
    esquema_confirmaciones(con)
    r = con.execute('SELECT estado, detalle FROM gmail_confirmaciones WHERE sid=?', (sid,)).fetchone()
    if not r:
        return 'Sin correo automático registrado para esta solicitud.'
    estados = {'Pendiente':'Correo de confirmación pendiente de envío.', 'Enviando':'Correo de confirmación en proceso; si persiste, revisar Enviados de Gmail.', 'Enviado':'Correo de confirmación enviado.', 'Incierto':'Envío no verificable. Revisa Enviados de Gmail; no se reenviará automáticamente.', 'Omitido':'Correo de confirmación omitido: la visita cambió o dejó de estar vigente.'}
    texto=estados.get(r['estado'], r['estado']) + (' Se reintentará la conexión.' if r['estado']=='Pendiente' and r['detalle'] else '')
    esquema_avisos(con)
    avisos=con.execute("SELECT codigo,estado FROM gmail_avisos WHERE sid=? ORDER BY codigo",(sid,)).fetchall()
    if avisos:
        texto += ' · ' + ' · '.join(('Recordatorio' if a['codigo']=='C03' else 'Cancelación') + ': ' + a['estado'] for a in avisos)
    return texto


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
            ultima=con.execute("SELECT MAX(id) FROM jornada_solicitudes WHERE visita=? AND estado='Aceptada'",(r['vid'],)).fetchone()[0]
            vigente = (ultima==r['sid'] and v and actual and j and actual['estado']=='Aceptada' and actual['visita']==r['vid']
                       and v['estado']=='Confirmada' and v['fecha']==r['fecha'] and v['hora']==r['inicio']
                       and v['motivo']==r['motivo'] and v['duracion_min']==r['duracion'] and j[0]==r['jornada']
                       and tuple(ventana_actual)==(r['inicio'],r['fin']) and to_date(r['fecha'])>=hoy()
                       and estado_jornada(to_date(r['fecha']),r['inicio'],r['fin'],True) in ('Próxima','En curso'))
            if not vigente:
                con.execute("UPDATE gmail_confirmaciones SET estado='Omitido' WHERE sid=?",(r['sid'],))
                continue
            con.execute("UPDATE gmail_confirmaciones SET estado='Enviando' WHERE sid=?",(r['sid'],))
        msg = mensaje_mime(r['destino'],r['asunto'],r['texto'],r['html'],r['message_id'])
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
            con.execute('UPDATE gmail_confirmaciones SET estado=?,detalle=?,proximo_utc=?,enviada_utc=COALESCE(?,enviada_utc) WHERE sid=? AND estado=\'Enviando\'',
                        (estado,error,int(time.time())+60,int(time.time()) if enviado else None,r['sid']))

            if enviado:
                event(con,v['id_cliente'],v['id_instalacion'],hoy(),'Comunicación','Correo de confirmación enviado',r['asunto'],str(r['sid']),sid=r['sid'],vid=r['vid'])


# Misma bandeja de salida/worker de Gmail; claves por evento, no por solicitud.
ZONA = ZoneInfo('America/Santiago')


def esquema_avisos(con):
    con.execute("""CREATE TABLE IF NOT EXISTS gmail_avisos (
        clave TEXT PRIMARY KEY, codigo TEXT NOT NULL, sid INTEGER, vid TEXT NOT NULL,
        destino TEXT NOT NULL, fecha TEXT NOT NULL, jornada TEXT NOT NULL,
        inicio TEXT NOT NULL, fin TEXT NOT NULL, asunto TEXT NOT NULL, texto TEXT NOT NULL,
        html TEXT NOT NULL, message_id TEXT NOT NULL, estado TEXT NOT NULL,
        detalle TEXT NOT NULL, proximo_utc INTEGER NOT NULL, vence_utc INTEGER,
        enviada_utc INTEGER)""")


def _encolar_aviso(con,codigo,sid,v,c,d,datos,due,vence=None):
    esquema_avisos(con)
    clave=f'{codigo}:{sid}:{v["id_visita"]}:{datos["fecha"]}:{datos["jornada"]}:{datos["inicio"]}'
    asunto,texto,html=renderizar(codigo,nombre=c['nombre_completo'],motivo=v['motivo'],direccion=direccion_publica(c),**datos)
    con.execute("""INSERT OR IGNORE INTO gmail_avisos
        (clave,codigo,sid,vid,destino,fecha,jornada,inicio,fin,asunto,texto,html,message_id,estado,detalle,proximo_utc,vence_utc)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'Pendiente','',?,?)""",
        (clave,codigo,sid,v['id_visita'],d,datos['fecha'],datos['jornada'],datos['inicio'],datos['fin'],asunto,texto,html,make_msgid(domain='gmail.com'),due,vence))


def encolar_recordatorio(con,sid,v,r,c,d,inicio,fin,ahora):
    fecha=to_date(r['fecha'])
    due=int(datetime.combine(fecha-timedelta(days=1),hora_local(11),ZONA).timestamp())
    vence=int(datetime.combine(fecha,hora_local.min,ZONA).timestamp())
    # No enviar recordatorios retroactivos ni duplicar una confirmación tardía.
    if ahora>=due: return
    _encolar_aviso(con,'C03',sid,v,c,d,dict(fecha=r['fecha'],jornada=r['jornada'],inicio=inicio,fin=fin),due,vence)


def encolar_cancelacion(con,v):
    """Capturar el destinatario autorizado y la ventana antes de liberar capacidad."""
    if v['estado']!='Confirmada': return False
    esquema_confirmaciones(con); esquema_avisos(con)
    datos=datos_visita_anterior(con,v['id_visita'])
    # Usar exclusivamente destinatario de la confirmación de esta versión de visita.
    conf=con.execute("""SELECT * FROM gmail_confirmaciones WHERE vid=? AND fecha=? AND jornada=? AND inicio=? AND estado IN ('Enviado','Pendiente','Enviando','Incierto') ORDER BY creada_utc DESC,sid DESC LIMIT 1""",(v['id_visita'],datos['fecha'],datos['jornada'],datos['inicio'])).fetchone()
    if not conf or not _correo_valido(conf['destino']): return False
    c=get_client(v['id_cliente'],con)
    _encolar_aviso(con,'C04',conf['sid'],v,c,conf['destino'],datos,int(time.time()))
    con.execute("UPDATE gmail_avisos SET estado='Omitido',detalle='Visita cancelada' WHERE vid=? AND codigo='C03' AND estado='Pendiente'",(v['id_visita'],))
    return True


def procesar_avisos(password,smtp,limite=5):
    for _ in range(limite):
        with connection() as con:
            con.execute('BEGIN IMMEDIATE'); esquema_confirmaciones(con); esquema_avisos(con)
            ahora=int(time.time())
            con.execute("UPDATE gmail_avisos SET estado='Omitido',detalle='Ventana de envío vencida' WHERE estado='Pendiente' AND vence_utc IS NOT NULL AND vence_utc<=?",(ahora,))
            r=con.execute("SELECT * FROM gmail_avisos WHERE estado='Pendiente' AND proximo_utc<=? ORDER BY proximo_utc,clave LIMIT 1",(ahora,)).fetchone()
            if not r: return
            v=con.execute('SELECT * FROM agenda WHERE id_visita=?',(r['vid'],)).fetchone()
            datos=datos_visita_anterior(con,r['vid']) if v else None
            misma=bool(datos and all(str(datos[k])==str(r[k]) for k in ('fecha','jornada','inicio','fin')))
            if r['codigo']=='C03':
                conf=con.execute('SELECT estado,enviada_utc FROM gmail_confirmaciones WHERE sid=?',(r['sid'],)).fetchone()
                # La confirmación debe haberse enviado; no recordar una visita reemplazada.
                ultima=con.execute("SELECT MAX(id) FROM jornada_solicitudes WHERE visita=? AND estado='Aceptada'",(r['vid'],)).fetchone()[0]
                vigente=misma and v['estado']=='Confirmada' and ultima==r['sid'] and conf and (conf[0]=='Enviado' or conf[1] is not None)
            else:
                vigente=bool(v and v['estado']=='Cancelada' and v['fecha']==r['fecha'] and v['hora']==r['inicio'])
            if not vigente:
                con.execute("UPDATE gmail_avisos SET estado='Omitido',detalle='Visita no vigente' WHERE clave=?",(r['clave'],)); continue
            con.execute("UPDATE gmail_avisos SET estado='Enviando' WHERE clave=?",(r['clave'],))
        intento=False; enviado=False; error=''
        try:
            msg=mensaje_mime(r['destino'],r['asunto'],r['texto'],r['html'],r['message_id'])
            with smtp(password) as servidor:
                servidor.login(REMITENTE,password); intento=True
                if servidor.send_message(msg): raise RuntimeError('Destinatario rechazado')
                enviado=True
        except Exception as exc:
            error=type(exc).__name__; LOG.warning('Aviso Gmail %s: %s',r['clave'],error)
        with connection() as con:
            estado='Enviado' if enviado else 'Incierto' if intento else 'Pendiente'
            con.execute("UPDATE gmail_avisos SET estado=?,detalle=?,proximo_utc=?,enviada_utc=? WHERE clave=? AND estado='Enviando'",(estado,error,int(time.time())+60,int(time.time()) if enviado else None,r['clave']))
            if enviado:
                event(con,v['id_cliente'],v['id_instalacion'],hoy(),'Comunicación','Recordatorio enviado' if r['codigo']=='C03' else 'Correo de cancelación enviado',r['asunto'],str(r['sid']),sid=r['sid'],vid=r['vid'])
