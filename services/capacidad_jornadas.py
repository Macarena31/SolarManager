"""Capacidad por ventana de atención. No calcula rutas ni horas de llegada."""
from database import get_client, new_id, insert, event
from services.fechas import hoy, to_date
from services.agenda import minutes, hhmm
from services.tiempo_agenda import estado_jornada
from services.feriados_chile import esquema_feriados, restriccion_feriado, nombre_feriado
from datetime import timedelta

VENTANAS = {'Mañana': ('08:30','13:00'), 'Tarde': ('14:00','18:30')}
ZONAS = {'Villa Alemana':0,'Quilpué':0,'Viña del Mar':1,'Concón':1,'Valparaíso':1,'Quillota':2,'Limache':2,'Olmué':2,'Casablanca':3}

def esquema(con):
    esquema_feriados(con)
    con.execute('CREATE TABLE IF NOT EXISTS jornada_config (dia INTEGER, jornada TEXT, habilitada INTEGER, inicio TEXT, fin TEXT, max_visitas INTEGER, PRIMARY KEY(dia,jornada))')
    con.execute('CREATE TABLE IF NOT EXISTS jornada_bloqueos (fecha TEXT, jornada TEXT, PRIMARY KEY(fecha,jornada))')
    con.execute('CREATE TABLE IF NOT EXISTS jornada_solicitudes (id INTEGER PRIMARY KEY, cid TEXT, fecha TEXT, jornada TEXT, duracion INTEGER, motivo TEXT, canal TEXT, estado TEXT, aid TEXT, anterior TEXT, visita TEXT)')
    con.execute('CREATE TABLE IF NOT EXISTS jornada_visitas (vid TEXT PRIMARY KEY, jornada TEXT)')

def ventana(con,d,j):
    esquema(con)
    if j not in VENTANAS: raise ValueError('Selecciona mañana o tarde.')
    r=con.execute('SELECT * FROM jornada_config WHERE dia=? AND jornada=?',(d.weekday(),j)).fetchone()
    if r: return bool(r['habilitada']),r['inicio'],r['fin'],r['max_visitas']
    return d.weekday()<5,*VENTANAS[j],3

def jornada_hora(h):
    return 'Mañana' if minutes(h)<13*60 else 'Tarde'

def duracion_cliente(c):
    return max(30,int(c.get('duracion_estimada_min') or 90))

def capacidad(con,fecha,j,cid=None,duracion=None,exclude=None):
    d=to_date(fecha)
    if d is None: raise ValueError('Selecciona una fecha.')
    enabled,ini,fin,maxv=ventana(con,d,j)
    blocked=con.execute('SELECT 1 FROM jornada_bloqueos WHERE fecha=? AND jornada=?',(str(d),j)).fetchone()
    rows=con.execute("SELECT a.*,v.jornada,c.comuna FROM agenda a LEFT JOIN jornada_visitas v ON v.vid=a.id_visita JOIN clientes c ON c.id_cliente=a.id_cliente WHERE substr(a.fecha,1,10)=? AND a.estado IN ('Confirmada','Agendada','Realizada')",(str(d),)).fetchall()
    rows=[r for r in rows if r['id_visita']!=exclude and (r['jornada'] or jornada_hora(r['hora']))==j]
    towns=[r['comuna'] for r in rows]; work=sum(int(r['duracion_min']) for r in rows)
    if cid:
        c=get_client(cid,con)
        if c.get('estado_cliente')=='Inactivo': raise ValueError('Cliente inactivo.')
        pref=str(c.get('disponibilidad_cliente') or '').lower()
        if ('mañana' in pref and j=='Tarde') or ('tarde' in pref and j=='Mañana'): raise ValueError('La jornada no coincide con la preferencia registrada del cliente.')
        if any(r['id_cliente']==cid for r in rows): raise ValueError('Este cliente ya tiene visita en la jornada.')
        towns.append(c['comuna']); work+=int(duracion or duracion_cliente(c))
    zones={ZONAS.get(t,t) for t in towns}
    # Presupuesto conservador por tramo, incluyendo entrada y salida de la jornada.
    travel=(25 if len(set(towns))<=1 else 40 if len(zones)==1 else 60)*(len(towns)+1) if towns else 0
    margin=30 if towns else 0
    total=minutes(fin)-minutes(ini); used=work+travel+margin
    feriado = nombre_feriado(d)
    restriccion = restriccion_feriado(con, d, j, hoy())
    motivo_bloqueo = 'Bloqueo particular de la jornada.' if blocked else (restriccion or ('Jornada fuera de la disponibilidad habitual del técnico.' if not enabled else None))
    habilitada = not motivo_bloqueo
    temporal = estado_jornada(d,ini,fin,habilitada)
    return dict(temporal=temporal,inicio=ini,fin=fin,total=total,trabajo=work,traslado=travel,margen=margin,libre=total-used,n=len(towns),max_visitas=maxv,habilitada=habilitada, feriado=feriado, motivo_bloqueo=motivo_bloqueo, factible=temporal=='Próxima' and used<=total and len(towns)<=maxv, rows=rows)

def validar(con,fecha,j,cid,duracion,exclude=None):
    if not 30<=int(duracion)<=480: raise ValueError('Duración inválida.')
    x=capacidad(con,fecha,j,cid,duracion,exclude)
    if x['motivo_bloqueo']: raise ValueError(x['motivo_bloqueo'])
    if x['temporal'] != 'Próxima': raise ValueError('Solo se pueden proponer o confirmar jornadas futuras que estén habilitadas. Selecciona otra jornada.')
    if not x['factible']: raise ValueError('Capacidad insuficiente (incluye traslados y margen).')
    return x

def solicitar(con,cid,fecha,j,duracion,motivo,canal,aid=None,anterior=None):
    esquema(con); duracion=int(duracion or duracion_cliente(get_client(cid,con)))
    if aid:
        a=con.execute('SELECT id_cliente FROM alertas WHERE id_alerta=?',(aid,)).fetchone()
        if not a or a[0]!=cid: raise ValueError('La recomendación no corresponde al cliente.')
    validar(con,fecha,j,cid,duracion,anterior)
    if con.execute("SELECT 1 FROM jornada_solicitudes WHERE cid=? AND estado='Pendiente'",(cid,)).fetchone(): raise ValueError('Ya existe una solicitud pendiente para este cliente.')
    cur=con.execute("INSERT INTO jornada_solicitudes(cid,fecha,jornada,duracion,motivo,canal,estado,aid,anterior) VALUES (?,?,?,?,?,?,'Pendiente',?,?)",(cid,str(to_date(fecha)),j,duracion,motivo,canal,aid,anterior))
    c=get_client(cid,con)
    event(con,cid,c["id_instalacion"],hoy(),"Agenda","Solicitud preparada",f"{fecha} · {j} · {motivo}",str(cur.lastrowid))
    return cur.lastrowid

def responder(con,sid,respuesta):
    esquema(con); r=con.execute('SELECT * FROM jornada_solicitudes WHERE id=?',(sid,)).fetchone()
    if not r or r['estado']!='Pendiente': raise ValueError('Solicitud no pendiente.')
    if respuesta not in ('Aceptada','Rechazada','Postergada'): raise ValueError('Respuesta inválida.')
    vid=None; c=get_client(r['cid'],con)
    if respuesta=='Aceptada':
        x=validar(con,r['fecha'],r['jornada'],r['cid'],r['duracion'],r['anterior'])
        if r['anterior']:
            vid=r['anterior']; old=con.execute('SELECT estado,fecha,hora FROM agenda WHERE id_visita=?',(vid,)).fetchone()
            if not old or old[0]!='Confirmada': raise ValueError('La visita original ya no está confirmada.')
            anterior_j = con.execute('SELECT jornada FROM jornada_visitas WHERE vid=?',(vid,)).fetchone()
            con.execute('UPDATE agenda SET fecha=?,hora=?,duracion_min=?,motivo=?,id_alerta=COALESCE(id_alerta,?) WHERE id_visita=?',(r['fecha'],x['inicio'],r['duracion'],r['motivo'],r['aid'],vid))
            j_ant = anterior_j[0] if anterior_j else jornada_hora(old['hora'])
            if to_date(old['fecha']) != to_date(r['fecha']) or old['hora'] != x['inicio'] or j_ant != r['jornada']:
                from services.fechas import fecha_visible
                event(con,r['cid'],c['id_instalacion'],hoy(),'Agenda','Visita reprogramada',
                      f"Fecha anterior: {fecha_visible(old['fecha'])} · {j_ant} ({old['hora']}). Nueva fecha: {fecha_visible(r['fecha'])} · {r['jornada']} ({x['inicio']}). Aceptación registrada.",vid)
        else:
            vid=new_id(con,'agenda','id_visita','VIS'); insert(con,'agenda',dict(id_visita=vid,id_cliente=r['cid'],id_instalacion=c['id_instalacion'],fecha=r['fecha'],hora=x['inicio'],duracion_min=r['duracion'],motivo=r['motivo'],estado='Confirmada',id_mantenimiento=None,id_alerta=r['aid'],nota='Ventana de atención confirmada.'))
        con.execute('INSERT OR REPLACE INTO jornada_visitas VALUES (?,?)',(vid,r['jornada']))
    con.execute('UPDATE jornada_solicitudes SET estado=?,visita=? WHERE id=?',(respuesta,vid,sid))
    event(con,r['cid'],c['id_instalacion'],hoy(),'Agenda','Respuesta a solicitud',f'{respuesta}: {r["fecha"]} {r["jornada"]}',vid or str(sid))
    return vid

def etiqueta_visita(vid,hora):
    from database import connection
    with connection() as con:
        esquema(con)
        r=con.execute('SELECT jornada FROM jornada_visitas WHERE vid=?',(vid,)).fetchone()
    return r[0] if r else str(hora)+' (anterior)'


# ---------- Preferencias y sugerencias de jornadas ----------

def jornadas_preferidas(cliente):
    texto = str(cliente.get('disponibilidad_cliente') or '').casefold()
    if 'mañana' in texto and 'tarde' not in texto:
        return ('Mañana',)
    if 'tarde' in texto and 'mañana' not in texto:
        return ('Tarde',)
    return tuple(VENTANAS)


def dia_preferido(cliente, fecha):
    texto = str(cliente.get('disponibilidad_cliente') or '').casefold()
    return 'lunes a viernes' not in texto or fecha.weekday() < 5


def evaluar_jornada(con, cliente, fecha, jornada, duracion, anterior=None):
    d = to_date(fecha)
    if d is None or jornada not in VENTANAS:
        return False, 'Selecciona una fecha y una jornada.'
    if jornada not in jornadas_preferidas(cliente):
        return False, 'El cliente prefiere la jornada de ' + jornadas_preferidas(cliente)[0].lower() + '.'
    try:
        n = int(duracion if duracion is not None else duracion_cliente(cliente))
        if not 30 <= n <= 480:
            return False, 'Duración fuera del rango permitido (30–480 min).'
        x = capacidad(con, d, jornada, cliente['id_cliente'], n, anterior)
    except (ValueError, TypeError) as exc:
        return False, str(exc)
    if x.get('motivo_bloqueo'):
        return False, x['motivo_bloqueo']
    if x['temporal'] != 'Próxima':
        return False, 'Jornada ' + x['temporal'].lower() + '.'
    if not x['factible']:
        return False, 'Capacidad insuficiente con la duración, los traslados y el margen previstos.'
    if not dia_preferido(cliente, d):
        return False, 'La fecha queda fuera de los días habituales del cliente; requiere coordinación.'
    return True, f"Compatible · {x['inicio']}–{x['fin']} · {x['libre']} min libres estimados tras incorporar la visita."


def sugerir_jornada(con, cliente, fecha, duracion, jornada_actual=None, anterior=None, dias=0):
    d = to_date(fecha)
    if d is None:
        return None
    jornadas = list(jornadas_preferidas(cliente))
    if jornada_actual in jornadas:
        jornadas.remove(jornada_actual)
        jornadas.insert(0, jornada_actual)
    for i in range(dias + 1):
        candidata = d + timedelta(days=i)
        for j in jornadas:
            ok, _ = evaluar_jornada(con, cliente, candidata, j, duracion, anterior)
            if ok:
                return str(candidata), j
    return None
