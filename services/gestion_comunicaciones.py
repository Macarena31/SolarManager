"""Gestiones vinculadas a recomendaciones; no presume recuperación energética."""
from services.nomenclatura_jornadas import jornada_visible
from database import event, get_client, insert, new_id, esquema_notas, instante_registro
from services.fechas import hoy
from services.gestion_recomendaciones import guardar_decision
from services.capacidad_jornadas import esquema, solicitar, responder, ventana, validar, duracion_cliente
from services.fechas import to_date
from urllib.parse import urlencode, quote
import re
import json
from services.capacidad_jornadas import autorizar_excepcion, excepciones_solicitud, ETIQUETAS_EXCEPCION
from services.fechas import fecha_visible
from services.agenda import book

PREVENTIVAS={'Mantención vencida','Mantención próxima'}

def preparar_esquema(con):
    esquema(con)
    con.execute('CREATE TABLE IF NOT EXISTS solicitud_casos (sid INTEGER, aid TEXT, PRIMARY KEY(sid,aid))')
    con.execute('CREATE TABLE IF NOT EXISTS solicitud_remota (sid INTEGER PRIMARY KEY)')

def casos_validos(con,cid,aids):
    result=[]
    for aid in dict.fromkeys(aids):
        r=con.execute('SELECT a.*,g.gestion FROM alertas a LEFT JOIN gestion_alertas g USING(id_alerta) WHERE a.id_alerta=?',(aid,)).fetchone()
        if not r or r['id_cliente']!=cid or r['estado']!='Activa' or r['gestion'] in ('Descartada','Atendida'):
            raise ValueError('Alguna recomendación ya no está disponible para gestión.')
        result.append(r)
    return result

def iniciar(con,cid,aids,remota,fecha,jornada,duracion,motivo,canal,anterior=None, *, motivo_manual=False, justificacion=None):
    preparar_esquema(con)
    c=get_client(cid,con)
    if c.get('estado_cliente')=='Inactivo': raise ValueError('Cliente inactivo.')
    if canal not in ('Correo','WhatsApp','Teléfono'): raise ValueError('Canal inválido.')
    rows=casos_validos(con,cid,aids)
    if remota:
        if anterior or not rows or any(r['tipo_alerta']!='Sin comunicación' for r in rows): raise ValueError('La gestión remota corresponde a pérdida de comunicación.')
        if con.execute("SELECT 1 FROM jornada_solicitudes WHERE cid=? AND estado='Pendiente'",(cid,)).fetchone(): raise ValueError('Ya existe una solicitud pendiente para este cliente.')
        motivo='Verificación de conectividad'
        sid=con.execute("INSERT INTO jornada_solicitudes(cid,fecha,jornada,duracion,motivo,canal,estado,aid) VALUES (?,?,?,0,?,?,'Pendiente',?)",(cid,str(hoy()),'Remota',motivo,canal,rows[0]['id_alerta'])).lastrowid
        con.execute('INSERT INTO solicitud_remota VALUES (?)',(sid,))
        event(con,cid,c['id_instalacion'],hoy(),'Comunicación','Verificación remota preparada',motivo,str(sid))
    else:
        if rows: motivo=' / '.join(dict.fromkeys(r['tipo_alerta'] for r in rows))
        sid=solicitar(con,cid,fecha,jornada,duracion,motivo,canal,rows[0]['id_alerta'] if rows else None,anterior,motivo_manual=motivo_manual and not rows,justificacion=justificacion)
    for r in rows:
        aid=r['id_alerta']; con.execute('INSERT INTO solicitud_casos VALUES (?,?)',(sid,aid))
        guardar_decision(con,aid,'Aprobada',f'Gestión iniciada: solicitud {sid}.')
    return sid

def es_remota(con,sid):
    preparar_esquema(con)
    return bool(con.execute('SELECT 1 FROM solicitud_remota WHERE sid=?',(sid,)).fetchone())

def resolver(con,sid,respuesta,nota='',*,canal_contacto=None,destino_confirmacion=None, manual=True):
    preparar_esquema(con)
    r=con.execute('SELECT * FROM jornada_solicitudes WHERE id=?',(sid,)).fetchone()
    if not r or r['estado']!='Pendiente': raise ValueError('Solicitud no pendiente.')
    canal=canal_contacto or r['canal']
    if canal not in ('Correo','WhatsApp','Teléfono'): raise ValueError('Canal de contacto inválido.')
    remote=es_remota(con,sid); vid=None
    if destino_confirmacion and not remote and respuesta=='Aceptada':
        from services.gmail_operativo import _destino
        destino_confirmacion=_destino(destino_confirmacion)
    anterior=None
    if not remote and respuesta=='Aceptada' and r['anterior']:
        from services.confirmacion_visitas import datos_visita_anterior
        anterior=datos_visita_anterior(con,r['anterior'])
    if remote:
        if respuesta not in ('Conectividad restablecida','Persiste el problema','Sin respuesta'): raise ValueError('Respuesta inválida.')
        if respuesta!='Sin respuesta': con.execute('UPDATE jornada_solicitudes SET estado=? WHERE id=?',(respuesta,sid))
    else:
        if respuesta == 'Solicita otra fecha o jornada':
            from services.gmail_operativo import invalidar_envios
            invalidar_envios(con,sid)
        elif respuesta != 'Sin respuesta':
            vid=responder(con,sid,respuesta)
    c=get_client(r['cid'],con)
    aids=[x[0] for x in con.execute('SELECT aid FROM solicitud_casos WHERE sid=?',(sid,))]
    if not aids and r['aid']: aids=[r['aid']]
    if (remote and respuesta!='Sin respuesta') or (not remote and respuesta in ('Rechazada','Postergada')):
        for aid in aids:
            current=con.execute('SELECT gestion FROM gestion_alertas WHERE id_alerta=?',(aid,)).fetchone()
            if not current or current[0] not in ('Descartada','Atendida'):
                guardar_decision(con,aid,'En seguimiento' if remote else 'En revisión',respuesta if manual else f'{respuesta}. {nota or ""}'.strip())
    esquema_notas(con)
    coid=new_id(con,'contactos','id_contacto','CONT')
    insert(con,'contactos',dict(id_contacto=coid,id_cliente=r['cid'],id_instalacion=c['id_instalacion'],fecha=str(hoy()),canal=canal,motivo=r['motivo'],respuesta=respuesta,nota=nota or '',id_mantenimiento=None,id_alerta=r['aid'],sid=sid,vid=vid,registrada=instante_registro(),origen_registro='Manual' if manual else 'Automático'))
    event(con,r['cid'],c['id_instalacion'],hoy(),'Comunicación',r['motivo'],f'{respuesta} · {canal}' if manual else f'{respuesta}. {nota or ""}',coid, manuales=[('Observación de contacto',nota)] if manual else (), sid=sid,vid=vid,contacto=coid,alerta=r['aid'])
    if vid and respuesta == 'Aceptada':
        from services.confirmacion_visitas import encolar_confirmacion
        encolar_confirmacion(con, sid, destino_confirmacion, anterior)
    return vid

def mensaje(con,r):
    c=get_client(r['cid'],con)
    if es_remota(con,r['id']):
        return f"Hola, {c['nombre_completo']}. No recibimos datos de su instalación fotovoltaica. ¿Podría comprobar si el inversor tiene conexión a Internet y avisarnos? No es necesario manipular equipos eléctricos. Gracias."
    _,ini,fin,_=ventana(con,to_date(r['fecha']),r['jornada'])
    return f"Hola, {c['nombre_completo']}. Queremos coordinar una visita técnica ({r['motivo']}) el {to_date(r['fecha']):%d/%m/%Y}, {jornada_visible(r['jornada'])}, entre las {ini} y las {fin}. ¿Confirma su disponibilidad? Gracias."

def enlaces_prueba(destino,texto):
    """Solo destinatario introducido expresamente; nunca el contacto sintético."""
    d=str(destino or '').strip()
    if re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',d):
        return 'mailto:'+quote(d,safe='@')+'?'+urlencode({'subject':'Solar Manager - prueba','body':texto},quote_via=quote)
    if re.fullmatch(r'\+?[0-9 ()-]{8,22}',d):
        digits=re.sub(r'\D','',d)
        if 8<=len(digits)<=15: return 'https://wa.me/'+digits+'?'+urlencode({'text':texto},quote_via=quote)
    raise ValueError('Indica un correo o teléfono internacional de prueba autorizado.')

def cerrar_visita(con,vid,kind,confirmar_energia=False):
    preparar_esquema(con)
    aids=[r[0] for r in con.execute('SELECT DISTINCT sc.aid FROM solicitud_casos sc JOIN jornada_solicitudes s ON s.id=sc.sid WHERE s.visita=?',(vid,))]
    v=con.execute('SELECT id_alerta FROM agenda WHERE id_visita=?',(vid,)).fetchone()
    if v and v[0] and v[0] not in aids: aids.append(v[0])
    for aid in aids:
        r=con.execute('SELECT tipo_alerta FROM alertas WHERE id_alerta=?',(aid,)).fetchone()
        if not r: continue
        state=con.execute('SELECT gestion FROM gestion_alertas WHERE id_alerta=?',(aid,)).fetchone()
        if state and state[0] in ('Descartada','Atendida'): continue
        if r[0] in PREVENTIVAS and kind=='Preventivo': guardar_decision(con,aid,'Atendida','Mantención preventiva registrada.')
        elif r[0] not in PREVENTIVAS and confirmar_energia: guardar_decision(con,aid,'Atendida','Técnico confirma gestión técnica realizada; recuperación energética no verificada.')
        elif r[0] not in PREVENTIVAS: guardar_decision(con,aid,'En seguimiento','Intervención registrada; pendiente verificar resultado energético.')


def enlace_contacto(canal, destino, asunto, texto):
    d = str(destino or '').strip()
    if not str(texto or '').strip():
        raise ValueError('Escribe un mensaje.')
    if canal == 'Correo':
        if not re.fullmatch(r'[^\s@,;]+@[^\s@,;]+\.[^\s@,;]+', d) or d.lower().endswith(('.invalid', '.example', '.test', '.localhost')):
            raise ValueError('Introduce un correo real del destinatario de prueba.')
        return 'https://mail.google.com/mail/?' + urlencode({'view':'cm','fs':'1','to':d,'su':asunto or '', 'body':texto}, quote_via=quote)
    if canal == 'WhatsApp':
        if not re.fullmatch(r'\+?[0-9 ()-]{8,22}', d):
            raise ValueError('Introduce un teléfono internacional válido.')
        digits = re.sub(r'\D', '', d)
        if not 8 <= len(digits) <= 15:
            raise ValueError('Introduce un teléfono internacional válido.')
        return 'https://wa.me/' + digits + '?' + urlencode({'text':texto}, quote_via=quote)
    raise ValueError('Este canal no tiene apertura automática.')


def registrar_envio(con, sid, destino, asunto, texto):
    preparar_esquema(con)
    r = con.execute('SELECT * FROM jornada_solicitudes WHERE id=?', (sid,)).fetchone()
    if not r or r['estado'] != 'Pendiente':
        raise ValueError('Solicitud no pendiente.')
    enlace_contacto(r['canal'], destino, asunto, texto)
    con.execute('CREATE TABLE IF NOT EXISTS comunicaciones_envio (id INTEGER PRIMARY KEY, sid INTEGER NOT NULL, fecha TEXT, canal TEXT, destino TEXT, asunto TEXT, mensaje TEXT)')
    con.execute('INSERT INTO comunicaciones_envio(sid,fecha,canal,destino,asunto,mensaje) VALUES (?,?,?,?,?,?)', (sid,str(hoy()),r['canal'],str(destino).strip(),asunto or '',texto))
    c = get_client(r['cid'], con)
    event(con,r['cid'],c['id_instalacion'],hoy(),'Comunicación','Envío declarado por el técnico',r['canal'],str(sid))


def solicitud_pendiente(con, sid):
    preparar_esquema(con)
    r = con.execute("SELECT * FROM jornada_solicitudes WHERE id=? AND estado='Pendiente'", (sid,)).fetchone()
    if not r:
        raise ValueError('La solicitud ya no está pendiente.')
    return r


def editar_solicitud(con, sid, fecha, jornada, duracion, motivo, canal, *, justificacion=None):
    r = solicitud_pendiente(con, sid)
    if canal not in ('Correo','WhatsApp','Teléfono'):
        raise ValueError('Canal inválido.')
    c = get_client(r['cid'], con)
    keys=[]
    previas=()
    if es_remota(con, sid):
        fecha, jornada, duracion, motivo = r['fecha'], r['jornada'], 0, r['motivo']
    else:
        duracion = int(duracion or duracion_cliente(c))
        fecha = str(to_date(fecha))
        from services.capacidad_jornadas import validar_visita_vigente
        validar_visita_vigente(con,r['cid'],r['anterior'])
        previas=excepciones_solicitud(r) if (fecha,jornada,duracion)==(r['fecha'],r['jornada'],r['duracion']) else ()
        keys=autorizar_excepcion(con,r['cid'],fecha,jornada,duracion,r['anterior'],justificacion,previas)
    linked=con.execute('SELECT 1 FROM solicitud_casos WHERE sid=?',(sid,)).fetchone()
    motivo_original = motivo
    motivo = r['motivo'] if linked else str(motivo or r['motivo']).strip()
    event(con,r['cid'],c['id_instalacion'],hoy(),'Comunicación','Solicitud modificada',
          f"Anterior: {r['fecha']} / {jornada_visible(r['jornada'])} / {r['duracion']} min / {r['motivo']} / {r['canal']}. Nueva: {fecha} / {jornada_visible(jornada)} / {duracion} min / {motivo} / {canal}.",str(sid), manuales=[('Motivo de visita',motivo_original)] if not linked and not es_remota(con,sid) and motivo!=r['motivo'] else (),sid=sid,alerta=r['aid'])
    from services.gmail_operativo import invalidar_envios
    if (fecha,jornada,duracion,motivo) != (r['fecha'],r['jornada'],r['duracion'],r['motivo']):
        invalidar_envios(con,sid)
    con.execute('UPDATE jornada_solicitudes SET fecha=?,jornada=?,duracion=?,motivo=?,canal=?,excepciones=? WHERE id=?', (fecha,jornada,duracion,motivo,canal,json.dumps(keys),sid))
    if keys and str(justificacion or "").strip():
        event(con,r['cid'],c['id_instalacion'],hoy(),'Agenda','Excepción autorizada',f"{fecha_visible(fecha)} · {jornada_visible(jornada)} · "+', '.join(ETIQUETAS_EXCEPCION[k] for k in keys),str(sid),manuales=[('Justificación de excepción',justificacion)],sid=sid,alerta=r['aid'])


def cancelar_solicitud(con, sid, nota):
    r = solicitud_pendiente(con, sid)
    nota_original = nota
    nota = str(nota or '').strip()
    if not nota:
        raise ValueError('Indica el motivo de cancelación.')
    from services.gmail_operativo import invalidar_envios
    invalidar_envios(con,sid)
    con.execute("UPDATE jornada_solicitudes SET estado='Cancelada' WHERE id=?",(sid,))
    c = get_client(r['cid'],con)
    event(con,r['cid'],c['id_instalacion'],hoy(),'Comunicación','Solicitud cancelada','Cancelación registrada.',str(sid), manuales=[('Motivo de cancelación',nota_original)],sid=sid,alerta=r['aid'])
    aids = {x[0] for x in con.execute('SELECT aid FROM solicitud_casos WHERE sid=?',(sid,))}
    if r['aid']: aids.add(r['aid'])
    for aid in aids:
        other=con.execute("SELECT 1 FROM solicitud_casos sc JOIN jornada_solicitudes s ON s.id=sc.sid LEFT JOIN agenda a ON a.id_visita=s.visita WHERE sc.aid=? AND (s.estado='Pendiente' OR (s.estado='Aceptada' AND a.estado='Confirmada'))",(aid,)).fetchone()
        direct=con.execute("SELECT 1 FROM agenda WHERE id_alerta=? AND estado='Confirmada'",(aid,)).fetchone()
        g=con.execute('SELECT gestion FROM gestion_alertas WHERE id_alerta=?',(aid,)).fetchone()
        if not other and not direct and g and g[0]=='Aprobada':
            guardar_decision(con,aid,'Pendiente','Solicitud cancelada; requiere nueva gestión.')


def ampliar_visita(con, vid, aids, duracion, canal, *, justificacion=None):
    preparar_esquema(con)
    v=con.execute("SELECT * FROM agenda WHERE id_visita=? AND estado='Confirmada'",(vid,)).fetchone()
    if not v or to_date(v['fecha']) < hoy():
        raise ValueError('Selecciona una visita confirmada futura o de hoy.')
    from services.capacidad_jornadas import jornada_hora
    j=con.execute('SELECT jornada FROM jornada_visitas WHERE vid=?',(vid,)).fetchone()
    jornada=j[0] if j else jornada_hora(v['hora'])
    rows=casos_validos(con,v['id_cliente'],aids)
    if not rows: raise ValueError('Selecciona los problemas a incorporar.')
    # El alcance previo no se borra. El cliente acepta una ampliación explícita.
    motivo=' / '.join(dict.fromkeys([v['motivo'],*(r['tipo_alerta'] for r in rows)]))
    sid=iniciar(con,v['id_cliente'],aids,False,v['fecha'],jornada,duracion,motivo,canal,vid,justificacion=justificacion)
    con.execute('UPDATE jornada_solicitudes SET motivo=? WHERE id=?',(motivo,sid))
    return sid


# ---------- Registro de contacto manual (flujo anterior) ----------

def register_contact(con, cid, channel, response, fecha, hora, note, aid=None):
    c = get_client(cid, con)
    if c.get("estado_cliente") == "Inactivo":
        raise ValueError("La ficha está archivada.")
    iid = c["id_instalacion"]
    if channel not in ["WhatsApp", "Correo", "Teléfono"] or response not in [
        "Aceptada",
        "Rechazada",
        "Postergada",
        "Sin respuesta",
    ]:
        raise ValueError("Selecciona un canal y una respuesta.")
    motivo = "Coordinación de visita"
    if aid:
        a = con.execute(
            "SELECT tipo_alerta,id_cliente FROM alertas WHERE id_alerta=?", (aid,)
        ).fetchone()
        if not a or a["id_cliente"] != cid:
            raise ValueError("La alerta no corresponde al cliente.")
        motivo = a["tipo_alerta"]
    vid = None
    if response == "Aceptada":
        vid = book(
            con, cid, fecha, hora, 90, motivo, aid, "Aceptación simulada registrada."
        )
    esquema_notas(con)
    coid = new_id(con, "contactos", "id_contacto", "CONT")
    detail = f"Respuesta simulada: {response}. Propuesta: {fecha or 'sin fecha'} {hora or ''}. {note or ''}"
    insert(
        con,
        "contactos",
        dict(
            id_contacto=coid,
            id_cliente=cid,
            id_instalacion=iid,
            fecha=str(hoy()),
            canal=channel,
            motivo=motivo,
            respuesta=response,
            nota=detail,
            id_mantenimiento=None,
            id_alerta=aid, vid=vid, registrada=instante_registro(), origen_registro="Manual",
        ),
    )
    event(con, cid, iid, hoy(), "Comunicación", motivo, f"{channel}: {response}", coid, manuales=[("Observación de contacto",note)],contacto=coid,vid=vid,alerta=aid)
    return coid, vid
