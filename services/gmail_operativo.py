"""Gmail SMTP/IMAP de una cuenta dedicada; credencial recuperada del almacén de Windows al iniciar."""
from services.nomenclatura_jornadas import jornada_visible
from datetime import datetime, timezone, timedelta
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import parseaddr, make_msgid, formataddr
import hashlib
import imaplib
import json
import logging
import re
import secrets
import smtplib
import ssl
import threading
import time
import unicodedata
from database import connection, get_client, event
from services.fechas import hoy, to_date
from services.capacidad_jornadas import ventana, validar
from services.gestion_comunicaciones import preparar_esquema, solicitud_pendiente, es_remota, resolver
from services.centro_notificaciones import publicar
from services.plantillas_correo_solar import REMITENTE, plantilla, direccion_publica, mensaje_mime

LOG=logging.getLogger(__name__)
_AUTH=None
_worker=None
_reintentar = threading.Event()
_arranque = threading.Lock()
_seen_uid=set()
_uidvalidity=None
_status='Gmail sin configurar. Ejecuta python configurar_gmail.py.'
_estado='sin-configurar'
POLL=15


def estado_gmail():
    return _status


def estado_conexion():
    return _estado, _status


def conectado():
    return _AUTH is not None and _estado == 'conectado'


def version_respuestas():
    # Lectura breve: solo cambia tras una respuesta registrada y confirmada en SQLite.
    with connection() as con:
        existe = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='gmail_respuestas'").fetchone()
        if not existe:
            return [0, 0]
        fila = con.execute('SELECT COUNT(*), COALESCE(MAX(rowid),0) FROM gmail_respuestas').fetchone()
        return list(fila)


def _ahora():
    return int(time.time())


def _smtp(password):
    return smtplib.SMTP_SSL('smtp.gmail.com',465,timeout=12,context=ssl.create_default_context())


def _imap(password):
    im=imaplib.IMAP4_SSL('imap.gmail.com',993,ssl_context=ssl.create_default_context(),timeout=12)
    try:
        im.login(REMITENTE,password)
    except Exception:
        try: im.logout()
        except Exception: pass
        raise
    return im


def autorizar_sesion(password):
    global _AUTH,_status,_estado
    password=''.join(str(password).split())
    if len(password)!=16: raise ValueError('Se requiere la contraseña de aplicación de 16 caracteres, no la contraseña habitual.')
    with _smtp(password) as s:
        s.login(REMITENTE,password)
    with _imap(password) as im:
        status,_=im.select('INBOX',readonly=True)
        if status!='OK': raise RuntimeError('No se pudo consultar la bandeja de entrada.')
    _AUTH=password
    _estado='conectado'
    _status='Gmail conectado · envío y recepción habilitados.'


def esquema_gmail(con):
    con.execute('''CREATE TABLE IF NOT EXISTS gmail_envios (
        token TEXT PRIMARY KEY, sid INTEGER NOT NULL, destino TEXT NOT NULL,
        firma TEXT NOT NULL, asunto TEXT NOT NULL, message_id TEXT NOT NULL,
        estado TEXT NOT NULL, creada_utc INTEGER NOT NULL, detalle TEXT)''')
    con.execute('''CREATE TABLE IF NOT EXISTS gmail_respuestas (
        clave TEXT PRIMARY KEY, token TEXT NOT NULL, comando TEXT NOT NULL,
        recibida_utc INTEGER NOT NULL, resultado TEXT NOT NULL, detalle TEXT NOT NULL)''')
    con.execute('CREATE INDEX IF NOT EXISTS ix_gmail_envios_sid ON gmail_envios(sid,creada_utc)')


def invalidar_envios(con,sid):
    esquema_gmail(con)
    con.execute("UPDATE gmail_envios SET estado='Invalidado' WHERE sid=? AND estado IN ('Enviado','Preparado','Incierto')",(sid,))


def _destino(d):
    d=str(d or '').strip().lower()
    if not re.fullmatch(r'[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+',d) or d.endswith(('.invalid','.test','.example','.localhost')) or d==REMITENTE:
        raise ValueError('Indica un correo real distinto del remitente de Solar Manager.')
    return d


def _datos(con,r):
    c=get_client(r['cid'],con)
    remota=es_remota(con,r['id'])
    if remota: ini=fin=''
    else: _,ini,fin,_=ventana(con,to_date(r['fecha']),r['jornada'])
    data=dict(nombre=c['nombre_completo'],motivo=r['motivo'],fecha=r['fecha'],jornada=r['jornada'],inicio=ini,fin=fin,remota=remota,direccion=direccion_publica(c))
    if r['anterior'] and not remota:
        from services.confirmacion_visitas import datos_visita_anterior
        anterior=datos_visita_anterior(con,r['anterior'])
        if anterior:
            data['anterior']=anterior
            data['ampliacion']=(to_date(anterior['fecha'])==to_date(r['fecha']) and anterior['jornada']==r['jornada'] and anterior['inicio']==ini)
    aids=[x[0] for x in con.execute('SELECT aid FROM solicitud_casos WHERE sid=? ORDER BY aid',(r['id'],))]
    # Todos los tokens Gmail anteriores se firmaban con canal Correo. El canal de
    # seguimiento no forma parte de las condiciones que acepta el cliente.
    firma=hashlib.sha256(json.dumps([r['cid'],r['fecha'],r['jornada'],r['duracion'],r['motivo'],'Correo',r['anterior'],ini,fin,aids],ensure_ascii=False).encode()).hexdigest()
    return data,firma


def vista_previa(con,r):
    data,_=_datos(con,r)
    return plantilla(**data,preview=True)


def estado_envios(con,sid):
    esquema_gmail(con)
    rows=con.execute('SELECT estado,destino,creada_utc FROM gmail_envios WHERE sid=? ORDER BY creada_utc DESC,rowid DESC',(sid,)).fetchall()
    if not rows: return 'Todavía no se ha enviado un correo desde Solar Manager.'
    r=rows[0]
    return f"Último envío: {r['estado']} · {r['destino']}" + (' · Esperando respuesta del cliente.' if r['estado']=='Enviado' else '')


def ultima_respuesta(con,sid):
    esquema_gmail(con)
    r=con.execute('SELECT r.resultado,r.detalle FROM gmail_respuestas r JOIN gmail_envios e USING(token) WHERE e.sid=? ORDER BY r.recibida_utc DESC,r.rowid DESC LIMIT 1',(sid,)).fetchone()
    return dict(r) if r else None


def enviar(sid,destino):
    password = _AUTH
    if not conectado() or not password: raise ValueError('Gmail no conectado. Revisa el estado de conexión en la cabecera.')
    destino=_destino(destino); token=secrets.token_hex(12); mid=make_msgid(domain='gmail.com')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE'); preparar_esquema(con); esquema_gmail(con)
        r=solicitud_pendiente(con,sid)
        if not es_remota(con,sid):
            from services.capacidad_jornadas import excepciones_solicitud, validar_visita_vigente
            validar_visita_vigente(con,r['cid'],r['anterior'])
            validar(con,r['fecha'],r['jornada'],r['cid'],r['duracion'],r['anterior'],excepciones=excepciones_solicitud(r))
            if r['anterior'] and not con.execute("SELECT 1 FROM agenda WHERE id_visita=? AND estado='Confirmada' AND id_cliente=?",(r['anterior'],r['cid'])).fetchone():
                raise ValueError('La visita original ya no está confirmada.')
        data,firma=_datos(con,r)
        if con.execute("SELECT 1 FROM gmail_envios WHERE sid=? AND estado IN ('Enviado','Preparado','Incierto')",(sid,)).fetchone():
            raise ValueError('Ya hay un envío de esta solicitud. Revisa su estado antes de volver a contactar; modificar las condiciones de la propuesta invalida el correo anterior.')
        subject,plain,html=plantilla(**data,token=token)
        con.execute('INSERT INTO gmail_envios VALUES (?,?,?,?,?,?,?,?,?)',(token,sid,destino,firma,subject,mid,'Preparado',_ahora(),''))
    msg=mensaje_mime(destino,subject,plain,html,mid)
    # No mantener una transacción SQLite abierta durante la conexión externa.
    enviado=False
    try:
        with _smtp(password) as s:
            s.login(REMITENTE,password)
            refused=s.send_message(msg)
            if refused: raise RuntimeError('El servidor no aceptó el destinatario.')
            enviado=True
    except Exception as exc:
        with connection() as con:
            con.execute("UPDATE gmail_envios SET estado='Incierto',detalle=? WHERE token=? AND estado='Preparado'",(type(exc).__name__,token))
        if not enviado: raise ValueError('No se pudo verificar el envío. Revisa Enviados de Gmail antes de intentar otra vez. No se reenviará automáticamente.') from None
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        con.execute("UPDATE gmail_envios SET estado='Enviado' WHERE token=? AND estado IN ('Preparado','Incierto')",(token,))
        r=con.execute('SELECT * FROM jornada_solicitudes WHERE id=?',(sid,)).fetchone(); c=get_client(r['cid'],con)
        event(con,r['cid'],c['id_instalacion'],hoy(),'Comunicación','Correo enviado por Gmail',r['motivo'],str(sid))
    return token


def _comando(txt):
    t=''.join(c for c in unicodedata.normalize('NFD',str(txt).strip().upper()) if unicodedata.category(c)!='Mn')
    return t if t in ('SI','NO','CONTACTARME') else ''


def interpretar(raw):
    msg=BytesParser(policy=policy.default).parsebytes(raw)
    subject=str(msg.get('Subject','')).strip(); origin=parseaddr(str(msg.get('From','')))[1].lower()
    # Evita respuestas automáticas y mensajes de entrega.
    if str(msg.get('Auto-Submitted','no')).lower()!='no' or not origin: return None
    direct=re.fullmatch(r'SM-RESP\s+([0-9a-f]{24})\s+(SI|NO|CONTACTARME)',subject,re.I)
    if direct: token,cmd=direct.group(1).lower(),direct.group(2).upper()
    else:
        match=re.search(r'\[SM-([0-9a-f]{24})\]',subject,re.I)
        if not match: return None
        token=match.group(1).lower(); body=msg.get_body(preferencelist=('plain',))
        txt=body.get_content() if body else ''
        first=next((line.strip() for line in txt.splitlines() if line.strip()),'')
        cmd=_comando(first) or 'REVISAR'
    # Hash de los bytes evita duplicados incluso sin Message-ID.
    key=hashlib.sha256(raw).hexdigest()
    return token,cmd,origin,key


def aplicar_respuesta(con,info):
    if not info:return False
    token,cmd,origin,key=info
    preparar_esquema(con); esquema_gmail(con)
    e=con.execute('SELECT * FROM gmail_envios WHERE token=?',(token,)).fetchone()
    if not e or origin!=e['destino']: return False
    if con.execute('SELECT 1 FROM gmail_respuestas WHERE clave=? OR (token=? AND comando=?)',(key,token,cmd)).fetchone():return False
    r=con.execute('SELECT * FROM jornada_solicitudes WHERE id=?',(e['sid'],)).fetchone()
    if not r:return False
    titulo='Respuesta de cliente'; severidad='warning'; detalle=''; resultado='Requiere revisión'
    vigente=e['estado'] in ('Enviado','Incierto','Preparado') and r['estado']=='Pendiente'
    if vigente:
        _,firma=_datos(con,r)
        vigente=firma==e['firma']
    if not vigente:
        titulo='Respuesta a propuesta anterior'; resultado='Obsoleta'
        detalle='Llegó una respuesta a una propuesta anterior o ya gestionada. No se modificó la agenda.'
    elif cmd=='CONTACTARME':
        titulo='Cliente solicita contacto'; detalle='El cliente pidió que le contactemos. La solicitud permanece pendiente.'; resultado='Solicita contacto'
    elif cmd=='REVISAR':
        titulo='Respuesta requiere revisión'; detalle='El mensaje no contiene una opción exacta. Revisa el correo original en Gmail.'
    else:
        remote=es_remota(con,r['id'])
        answer=('Conectividad restablecida' if cmd=='SI' else 'Persiste el problema') if remote else ('Aceptada' if cmd=='SI' else 'Rechazada')
        con.execute('SAVEPOINT gmail_resolver')
        try:
            vid=resolver(con,r['id'],answer,'Respuesta recibida por Gmail.',destino_confirmacion=origin,canal_contacto="Correo",manual=False)
        except (ValueError,TypeError) as exc:
            con.execute('ROLLBACK TO gmail_resolver'); con.execute('RELEASE gmail_resolver')
            titulo='Respuesta recibida · revisar jornada'; detalle=f'El cliente respondió {cmd}. No se pudo aplicar automáticamente: {exc}'
        else:
            con.execute('RELEASE gmail_resolver')
            resultado=answer; severidad='success' if cmd=='SI' else 'warning'
            if remote:
                titulo='Respuesta sobre conectividad'; detalle=f'{answer}, según el cliente. Verificar telemetría; no se cierra automáticamente la anomalía.'
            elif vid:
                titulo='Visita aceptada'; detalle=f"Visita {vid} confirmada para {to_date(r['fecha']):%d/%m/%Y}, {jornada_visible(r['jornada'])}."
            else:
                titulo='Visita no aceptada'; detalle='El cliente no puede recibir la visita en la jornada propuesta. Coordinar otra alternativa.'
    con.execute('INSERT INTO gmail_respuestas VALUES (?,?,?,?,?,?)',(key,token,cmd,_ahora(),resultado,detalle))
    c=get_client(r['cid'],con)
    event(con,r['cid'],c['id_instalacion'],hoy(),'Comunicación','Respuesta Gmail',detalle,str(r['id']))
    publicar(con,clave='gmail:'+key,categoria='cliente',cid=r['cid'],titulo=titulo,detalle=detalle,instante=_ahora(),referencia=str(r['id']),severidad=severidad)
    return True


def consultar():
    global _uidvalidity
    if not conectado():return
    # Solo se consultan mensajes con el identificador Solar Manager, en modo lectura.
    d=datetime.now(timezone.utc)-timedelta(days=30)
    since=f'{d.day:02d}-{("Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec")[d.month-1]}-{d.year}'
    with _imap(_AUTH) as im:
        status,_=im.select('INBOX',readonly=True)
        if status!='OK': raise RuntimeError('No se pudo abrir INBOX')
        _,validity=im.response('UIDVALIDITY')
        current=tuple(validity or [])
        if not current or current!=_uidvalidity:
            _seen_uid.clear(); _uidvalidity=current
        status,data=im.uid('search',None,'SINCE',since,'SUBJECT','SM-')
        if status!='OK': raise RuntimeError('No se pudo buscar respuestas')
        uids=set((data[0] or b'').split())
        _seen_uid.intersection_update(uids)
        for uid in sorted(uids,key=int):
            if uid in _seen_uid:continue
            status,parts=im.uid('fetch',uid,'(BODY.PEEK[])')
            if status!='OK':continue
            raw=next((p[1] for p in parts if isinstance(p,tuple)),None)
            if not raw:continue
            info=interpretar(raw)
            if info:
                with connection() as con:
                    con.execute('BEGIN IMMEDIATE'); aplicar_respuesta(con,info)
            _seen_uid.add(uid)


def iniciar_receptor(password=None):
    global _worker, _estado, _status
    if _worker and _worker.is_alive():
        return
    password = password or _AUTH
    if not password:
        return
    if not conectado():
        _estado = 'conectando'
        _status = 'Verificando envío y recepción de Gmail…'

    def loop():
        global _AUTH, _status, _estado
        while True:
            try:
                if not conectado():
                    autorizar_sesion(password)
                consultar()
                from services.confirmacion_visitas import procesar_confirmaciones
                procesar_confirmaciones(password, _smtp)
                from services.confirmacion_visitas import procesar_avisos
                procesar_avisos(password, _smtp)
                _estado = 'conectado'
                _status = 'Gmail conectado · recepción automática activa.'
            except Exception as exc:
                _AUTH = None
                _estado = 'error'
                _status = 'Gmail no disponible. Reintentando; si persiste, ejecuta python configurar_gmail.py.'
                LOG.warning('Gmail conexión/recepción: %s', type(exc).__name__)
                _reintentar.wait(60)
                _reintentar.clear()
                continue
            _reintentar.wait(POLL)
            _reintentar.clear()
    with _arranque:
        if _worker and _worker.is_alive():
            return
        _reintentar.clear()
        _worker = threading.Thread(target=loop, name='solar-gmail', daemon=True)
        _worker.start()


def iniciar_gmail_guardado():
    """Arranque no bloqueante. No solicita contraseñas al abrir la aplicación."""
    global _estado, _status
    from services import credenciales_windows
    try:
        password = credenciales_windows.leer(REMITENTE)
    except Exception as exc:
        _estado = 'error'
        _status = 'No se pudo acceder al almacén de credenciales de Windows.'
        LOG.warning('Gmail credenciales: %s', type(exc).__name__)
        return
    if not password:
        _estado = 'sin-configurar'
        _status = 'Gmail sin configurar. Ejecuta python configurar_gmail.py.'
        return
    iniciar_receptor(password)


def reconectar_ahora():
    """Despierta el receptor existente; nunca crea un segundo receptor activo."""
    global _estado, _status
    if _estado != 'error':
        return
    if _worker and _worker.is_alive():
        _estado = 'conectando'
        _status = 'Reintentando la conexión con Gmail…'
        _reintentar.set()
    else:
        # Si el arranque falló antes de crear el hilo, recuperar la credencial.
        iniciar_gmail_guardado()
