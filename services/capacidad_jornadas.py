"""Capacidad y optimización local por ventana; sin rutas viales reales."""
from services.nomenclatura_jornadas import jornada_visible
from database import get_client, new_id, insert, event
from services.fechas import hoy, to_date
from services.agenda import minutes, hhmm
from services.tiempo_agenda import estado_jornada
from services.feriados_chile import esquema_feriados, restriccion_feriado, nombre_feriado
from datetime import timedelta
import json
from services.fechas import fecha_visible

VENTANAS = {'Mañana': ('08:30','13:00'), 'Tarde': ('14:00','18:30')}
from services.optimizacion_geografica import coordenada, recorrido, prioridad, MARGEN_MIN

def esquema(con):
    esquema_feriados(con)
    con.execute('CREATE TABLE IF NOT EXISTS jornada_config (dia INTEGER, jornada TEXT, habilitada INTEGER, inicio TEXT, fin TEXT, max_visitas INTEGER, PRIMARY KEY(dia,jornada))')
    con.execute('CREATE TABLE IF NOT EXISTS jornada_bloqueos (fecha TEXT, jornada TEXT, PRIMARY KEY(fecha,jornada))')
    con.execute('CREATE TABLE IF NOT EXISTS jornada_solicitudes (id INTEGER PRIMARY KEY, cid TEXT, fecha TEXT, jornada TEXT, duracion INTEGER, motivo TEXT, canal TEXT, estado TEXT, aid TEXT, anterior TEXT, visita TEXT)')
    if 'excepciones' not in {r[1] for r in con.execute('PRAGMA table_info(jornada_solicitudes)')}:
        con.execute("ALTER TABLE jornada_solicitudes ADD COLUMN excepciones TEXT NOT NULL DEFAULT '[]'")
    if 'ventana_anterior' not in {r[1] for r in con.execute('PRAGMA table_info(jornada_solicitudes)')}:
        con.execute('ALTER TABLE jornada_solicitudes ADD COLUMN ventana_anterior TEXT')
    con.execute('CREATE TABLE IF NOT EXISTS jornada_visitas (vid TEXT PRIMARY KEY, jornada TEXT)')
    con.execute('CREATE TABLE IF NOT EXISTS jornada_ventanas_registradas (vid TEXT PRIMARY KEY, inicio TEXT NOT NULL, fin TEXT NOT NULL)')


def visitas_vigentes(con, cid):
    # Una cita por cliente para jornadas presentes o futuras. Las visitas históricas
    # pendientes de registrar resultado no impiden coordinar una nueva atención.
    return con.execute("SELECT * FROM agenda WHERE id_cliente=? AND estado IN ('Confirmada','Agendada') AND substr(fecha,1,10)>=? ORDER BY fecha,hora,id_visita", (cid,str(hoy()))).fetchall()


def validar_visita_vigente(con, cid, anterior=None):
    if anterior:
        r=con.execute("SELECT id_cliente,estado FROM agenda WHERE id_visita=?",(anterior,)).fetchone()
        if not r or r['id_cliente']!=cid or r['estado']!='Confirmada':
            raise ValueError('La visita original ya no está confirmada o no corresponde al cliente.')
    elif visitas_vigentes(con,cid):
        raise ValueError('El cliente ya tiene una visita vigente. Abre Detalle de visita para reagendar o ampliar su alcance.')

def ventana(con,d,j):
    esquema(con)
    if j not in VENTANAS: raise ValueError('Selecciona Jornada AM o Jornada PM.')
    r=con.execute('SELECT * FROM jornada_config WHERE dia=? AND jornada=?',(d.weekday(),j)).fetchone()
    if r: return bool(r['habilitada']),r['inicio'],r['fin'],r['max_visitas']
    return d.weekday()<5,*VENTANAS[j],3

def configuracion_semanal(con, dia, jornada):
    if not 0 <= int(dia) <= 6 or jornada not in VENTANAS:
        raise ValueError('Selecciona un día y jornada válidos.')
    d = hoy() + timedelta(days=(int(dia)-hoy().weekday()) % 7)
    return ventana(con,d,jornada)


def horario_visita(con, vid, fecha, jornada):
    esquema(con)
    r = con.execute('SELECT inicio,fin FROM jornada_ventanas_registradas WHERE vid=?',(vid,)).fetchone()
    return tuple(r) if r else ventana(con,to_date(fecha),jornada)[1:3]


def guardar_configuracion_semanal(con, dia, jornada, habilitada=None, inicio=None, fin=None, max_visitas=None, *, restablecer=False):
    """Validar antes de escribir; la llamada de UI usa BEGIN IMMEDIATE."""
    esquema(con)
    dia = int(dia)
    anterior = configuracion_semanal(con,dia,jornada)
    if restablecer:
        habilitada, inicio, fin, max_visitas = dia < 5, *VENTANAS[jornada], 3
    if habilitada not in (True,False):
        raise ValueError('Indica si la jornada estará habilitada.')
    a,b=map(minutes,(inicio,fin))
    if a>=b:
        raise ValueError('La hora de término debe ser posterior a la de inicio.')
    if jornada=='Mañana' and b>780:
        raise ValueError('La Jornada AM debe terminar a más tardar a las 13:00.')
    if jornada=='Tarde' and a<840:
        raise ValueError('La Jornada PM debe comenzar a partir de las 14:00.')
    if max_visitas is None or isinstance(max_visitas,bool) or int(max_visitas)!=float(max_visitas) or not 1<=int(max_visitas)<=10:
        raise ValueError('El máximo de visitas debe ser un entero entre 1 y 10.')
    max_visitas=int(max_visitas); inicio,fin=hhmm(a),hhmm(b)
    horas_cambian=(inicio,fin)!=anterior[1:3]
    deshabilita=anterior[0] and not habilitada
    dates=con.execute("SELECT DISTINCT substr(fecha,1,10) FROM agenda WHERE estado IN ('Confirmada','Agendada') AND substr(fecha,1,10)>=?",(str(hoy()),)).fetchall()
    for r in dates:
        d=to_date(r[0])
        if d.weekday()!=dia: continue
        x=capacidad(con,d,jornada)
        comprometidas=[v for v in x['rows'] if v['estado'] in ('Confirmada','Agendada')]
        if not comprometidas: continue
        if horas_cambian or deshabilita:
            raise ValueError(f'{fecha_visible(d)}: hay visitas comprometidas. Conserva el horario y la habilitación o reagéndalas primero.')
        if max_visitas<anterior[3] and x['n']>max_visitas:
            raise ValueError(f'{fecha_visible(d)}: hay {x["n"]} visitas; el nuevo máximo es {max_visitas}.')
    if horas_cambian or deshabilita:
        for r in con.execute("SELECT fecha FROM jornada_solicitudes WHERE estado='Pendiente' AND jornada=? AND fecha>=?",(jornada,str(hoy()))):
            d=to_date(r[0])
            if d and d.weekday()==dia:
                raise ValueError(f'{fecha_visible(d)}: hay propuestas pendientes. Resuélvelas antes de cambiar el horario o deshabilitar la jornada.')
    # Conservar el horario de las visitas ya registradas cuando cambia la plantilla semanal.
    if horas_cambian:
        for r in con.execute('SELECT a.id_visita,a.fecha FROM agenda a JOIN jornada_visitas v ON v.vid=a.id_visita WHERE v.jornada=?',(jornada,)):
            if to_date(r['fecha']).weekday()==dia:
                con.execute('INSERT OR IGNORE INTO jornada_ventanas_registradas VALUES (?,?,?)',(r['id_visita'],*anterior[1:3]))
    if restablecer:
        con.execute('DELETE FROM jornada_config WHERE dia=? AND jornada=?',(dia,jornada))
    else:
        con.execute('INSERT OR REPLACE INTO jornada_config VALUES (?,?,?,?,?,?)',(dia,jornada,int(habilitada),inicio,fin,max_visitas))


def opciones_fecha(con, fecha):
    """Opciones de presentación, con valores internos y horario efectivo de la fecha."""
    d = to_date(fecha)
    resultado = []
    for j in VENTANAS:
        ini, fin = ventana(con,d,j)[1:3] if d else (None,None)
        resultado.append({"label": jornada_visible(j,inicio=ini,fin=fin), "value": j})
    return resultado

def jornada_hora(h):
    return 'Mañana' if minutes(h)<13*60 else 'Tarde'

def duracion_cliente(c):
    return max(30,int(c.get('duracion_estimada_min') or 90))

def capacidad(con,fecha,j,cid=None,duracion=None,exclude=None, *, excepciones=()):
    d=to_date(fecha)
    if d is None: raise ValueError('Selecciona una fecha.')
    enabled,ini,fin,maxv=ventana(con,d,j)
    blocked=con.execute('SELECT 1 FROM jornada_bloqueos WHERE fecha=? AND jornada=?',(str(d),j)).fetchone()
    rows=con.execute("SELECT a.*,v.jornada,c.comuna,i.lat,i.lon FROM agenda a LEFT JOIN jornada_visitas v ON v.vid=a.id_visita JOIN clientes c ON c.id_cliente=a.id_cliente LEFT JOIN instalaciones i ON i.id_instalacion=a.id_instalacion WHERE substr(a.fecha,1,10)=? AND a.estado IN ('Confirmada','Agendada','Realizada')",(str(d),)).fetchall()
    rows=[r for r in rows if r['id_visita']!=exclude and (r['jornada'] or jornada_hora(r['hora']))==j]
    visitas=[dict(id=r['id_cliente'], coord=coordenada(r['lat'],r['lon']), duracion=int(r['duracion_min']), fija=None if r['jornada'] else minutes(r['hora'])) for r in sorted(rows,key=lambda r:r['id_visita'])]
    work=sum(v['duracion'] for v in visitas)
    if cid:
        c=get_client(cid,con)
        if c.get('estado_cliente')=='Inactivo': raise ValueError('Cliente inactivo.')
        if j not in jornadas_preferidas(c) and 'preferencia_jornada' not in excepciones: raise ValueError('La jornada no coincide con la preferencia registrada del cliente.')
        if not dia_preferido(c,d) and 'preferencia_dia' not in excepciones: raise ValueError('La fecha queda fuera de los días habituales del cliente.')
        if any(r['id_cliente']==cid for r in rows): raise ValueError('Este cliente ya tiene visita en la jornada.')
        geo=con.execute('SELECT lat,lon FROM instalaciones WHERE id_instalacion=?',(c['id_instalacion'],)).fetchone()
        dur=int(duracion if duracion is not None else duracion_cliente(c))
        visitas.append(dict(id=cid, coord=coordenada(*geo) if geo else None, duracion=dur, fija=None)); work+=dur
    margin=MARGEN_MIN if visitas else 0
    total=minutes(fin)-minutes(ini)
    ruta=recorrido(visitas,minutes(ini),minutes(fin),margin)
    travel=ruta['traslado']; espera=ruta['espera']; used=work+travel+margin+espera
    feriado = nombre_feriado(d)
    restriccion = restriccion_feriado(con, d, j, hoy())
    motivo_bloqueo = 'Bloqueo particular de la jornada.' if blocked else (restriccion or ('Jornada fuera de la disponibilidad habitual del técnico.' if not enabled else None))
    restricciones = []
    if blocked: restricciones.append('bloqueo')
    if restriccion: restricciones.append('feriado' if feriado else 'calendario_desconocido')
    if not enabled: restricciones.append('disponibilidad_tecnico')
    if d.weekday() >= 5 and not enabled: restricciones.append('fin_semana')
    habilitada = all(k in excepciones for k in restricciones)
    if not habilitada and not motivo_bloqueo: motivo_bloqueo = 'Fin de semana.'
    if habilitada: motivo_bloqueo = None
    temporal = estado_jornada(d,ini,fin,habilitada)
    return dict(temporal=temporal,inicio=ini,fin=fin,total=total,trabajo=work,traslado=travel,margen=margin,libre=total-used,n=len(visitas),espera=espera,orden=ruta['orden'],km=ruta['km'],ruta_factible=ruta['factible'],motivo_ruta=ruta['motivo'],max_visitas=maxv,habilitada=habilitada, feriado=feriado, motivo_bloqueo=motivo_bloqueo, factible=temporal=='Próxima' and ruta['factible'] and used<=total and len(visitas)<=maxv, rows=rows)

def validar(con,fecha,j,cid,duracion,exclude=None, *, excepciones=()):
    if not 30<=int(duracion)<=480: raise ValueError('Duración inválida.')
    x=capacidad(con,fecha,j,cid,duracion,exclude,excepciones=excepciones)
    if x['motivo_bloqueo']: raise ValueError(x['motivo_bloqueo'])
    if x['temporal'] != 'Próxima': raise ValueError('Solo se pueden proponer o confirmar jornadas futuras que estén habilitadas. Selecciona otra jornada.')
    if not x['factible']: raise ValueError(x['motivo_ruta'] or 'Capacidad insuficiente (incluye traslados y margen).')
    return x

def restricciones_excepcion(con,cid,fecha,j):
    d=to_date(fecha)
    if d is None or j not in VENTANAS: raise ValueError('Selecciona fecha y jornada.')
    c=get_client(cid,con)
    enabled,_,_,_=ventana(con,d,j)
    keys=[]
    if j not in jornadas_preferidas(c): keys.append('preferencia_jornada')
    if not dia_preferido(c,d): keys.append('preferencia_dia')
    if d.weekday()>=5 and not enabled: keys.append('fin_semana')
    if not enabled: keys.append('disponibilidad_tecnico')
    restriccion=restriccion_feriado(con,d,j,hoy())
    if restriccion and not nombre_feriado(d): raise ValueError(restriccion)
    if restriccion: keys.append('feriado')
    if con.execute('SELECT 1 FROM jornada_bloqueos WHERE fecha=? AND jornada=?',(str(d),j)).fetchone(): keys.append('bloqueo')
    return keys


def excepciones_solicitud(r):
    return tuple(json.loads(r['excepciones'] or '[]')) if 'excepciones' in r.keys() else ()


def autorizar_excepcion(con,cid,fecha,j,duracion,anterior,justificacion=None,previas=()):
    keys=restricciones_excepcion(con,cid,fecha,j)
    nuevas=set(keys)-set(previas)
    if not keys and str(justificacion or "").strip():
        raise ValueError("La jornada es compatible; elimina la justificación de excepción antes de guardar.")
    if nuevas and not str(justificacion or '').strip():
        raise ValueError('La jornada requiere una excepción manual. Indica una justificación: '+', '.join(ETIQUETAS_EXCEPCION[k] for k in keys)+'.')
    validar(con,fecha,j,cid,duracion,anterior,excepciones=keys)
    return keys


ETIQUETAS_EXCEPCION={'preferencia_jornada':'preferencia horaria','preferencia_dia':'día preferido','fin_semana':'fin de semana','disponibilidad_tecnico':'disponibilidad del técnico','feriado':'feriado','bloqueo':'jornada bloqueada'}


def solicitar(con,cid,fecha,j,duracion,motivo,canal,aid=None,anterior=None, *, motivo_manual=False, justificacion=None):
    esquema(con); duracion=int(duracion or duracion_cliente(get_client(cid,con)))
    if aid:
        a=con.execute('SELECT id_cliente FROM alertas WHERE id_alerta=?',(aid,)).fetchone()
        if not a or a[0]!=cid: raise ValueError('La recomendación no corresponde al cliente.')
    validar_visita_vigente(con,cid,anterior)
    keys=autorizar_excepcion(con,cid,fecha,j,duracion,anterior,justificacion)
    if con.execute("SELECT 1 FROM jornada_solicitudes WHERE cid=? AND estado='Pendiente'",(cid,)).fetchone(): raise ValueError('Ya existe una solicitud pendiente para este cliente.')
    cur=con.execute("INSERT INTO jornada_solicitudes(cid,fecha,jornada,duracion,motivo,canal,estado,aid,anterior) VALUES (?,?,?,?,?,?,'Pendiente',?,?)",(cid,str(to_date(fecha)),j,duracion,motivo,canal,aid,anterior))
    c=get_client(cid,con)
    con.execute('UPDATE jornada_solicitudes SET excepciones=? WHERE id=?',(json.dumps(keys),cur.lastrowid))
    event(con,cid,c["id_instalacion"],hoy(),"Agenda","Solicitud preparada",f"{fecha_visible(fecha)} · {jornada_visible(j)}" if motivo_manual else f"{fecha_visible(fecha)} · {jornada_visible(j)} · {motivo}",str(cur.lastrowid),manuales=[("Motivo de visita",motivo)] if motivo_manual else (),sid=cur.lastrowid,alerta=aid)
    if keys:
        event(con,cid,c['id_instalacion'],hoy(),'Agenda','Excepción autorizada',f"{fecha_visible(fecha)} · {jornada_visible(j)} · "+', '.join(ETIQUETAS_EXCEPCION[k] for k in keys),str(cur.lastrowid),manuales=[('Justificación de excepción',justificacion)],sid=cur.lastrowid,alerta=aid)
    return cur.lastrowid

def responder(con,sid,respuesta):
    esquema(con); r=con.execute('SELECT * FROM jornada_solicitudes WHERE id=?',(sid,)).fetchone()
    if not r or r['estado']!='Pendiente': raise ValueError('Solicitud no pendiente.')
    if respuesta not in ('Aceptada','Rechazada','Postergada'): raise ValueError('Respuesta inválida.')
    vid=None; c=get_client(r['cid'],con)
    if respuesta=='Aceptada':
        validar_visita_vigente(con,r['cid'],r['anterior'])
        x=validar(con,r['fecha'],r['jornada'],r['cid'],r['duracion'],r['anterior'],excepciones=excepciones_solicitud(r))
        if r['anterior']:
            vid=r['anterior']; old=con.execute('SELECT estado,fecha,hora FROM agenda WHERE id_visita=?',(vid,)).fetchone()
            if not old or old[0]!='Confirmada': raise ValueError('La visita original ya no está confirmada.')
            from services.confirmacion_visitas import datos_visita_anterior
            snapshot=datos_visita_anterior(con,vid)
            con.execute('UPDATE jornada_solicitudes SET ventana_anterior=? WHERE id=?',(json.dumps(snapshot,ensure_ascii=False),sid))
            anterior_j = con.execute('SELECT jornada FROM jornada_visitas WHERE vid=?',(vid,)).fetchone()
            con.execute('UPDATE agenda SET fecha=?,hora=?,duracion_min=?,motivo=?,id_alerta=COALESCE(id_alerta,?) WHERE id_visita=?',(r['fecha'],x['inicio'],r['duracion'],r['motivo'],r['aid'],vid))
            j_ant = anterior_j[0] if anterior_j else jornada_hora(old['hora'])
            if to_date(old['fecha']) != to_date(r['fecha']) or old['hora'] != x['inicio'] or j_ant != r['jornada']:
                event(con,r['cid'],c['id_instalacion'],hoy(),'Agenda','Visita reprogramada',
                      f"Fecha anterior: {fecha_visible(old['fecha'])} · {jornada_visible(j_ant) if anterior_j else old['hora'] + ' (anterior)'}. Nueva fecha: {fecha_visible(r['fecha'])} · {jornada_visible(r['jornada'],inicio=x['inicio'],fin=x['fin'])}. Aceptación registrada.",vid)
        else:
            vid=new_id(con,'agenda','id_visita','VIS'); insert(con,'agenda',dict(id_visita=vid,id_cliente=r['cid'],id_instalacion=c['id_instalacion'],fecha=r['fecha'],hora=x['inicio'],duracion_min=r['duracion'],motivo=r['motivo'],estado='Confirmada',id_mantenimiento=None,id_alerta=r['aid'],nota='Ventana de atención confirmada.'))
        con.execute('INSERT OR REPLACE INTO jornada_visitas VALUES (?,?)',(vid,r['jornada']))
        con.execute('INSERT OR REPLACE INTO jornada_ventanas_registradas VALUES (?,?,?)',(vid,x['inicio'],x['fin']))
    con.execute('UPDATE jornada_solicitudes SET estado=?,visita=? WHERE id=?',(respuesta,vid,sid))
    event(con,r['cid'],c['id_instalacion'],hoy(),'Agenda','Respuesta a solicitud',f'{respuesta}: {fecha_visible(r["fecha"])} · {jornada_visible(r["jornada"])}',vid or str(sid))
    return vid

def etiqueta_visita(vid,hora,fecha=None,*,con=None,compacto=False):
    from database import connection
    if con is None:
        with connection() as c:
            return etiqueta_visita(vid,hora,fecha,con=c,compacto=compacto)
    esquema(con)
    r=con.execute('SELECT jornada FROM jornada_visitas WHERE vid=?',(vid,)).fetchone()
    if not r:
        return str(hora)+' (anterior)'
    if fecha is not None:
        ini,fin=horario_visita(con,vid,fecha,r[0])
        return jornada_visible(r[0],compacto=compacto,inicio=ini,fin=fin)
    return jornada_visible(r[0],compacto=compacto)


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
        return False, 'El cliente prefiere la ' + jornada_visible(jornadas_preferidas(cliente)[0]) + '.'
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
        return False, x['motivo_ruta'] or 'Capacidad insuficiente con la duración, los traslados y el margen previstos.'
    if not dia_preferido(cliente, d):
        return False, 'La fecha queda fuera de los días habituales del cliente; requiere coordinación.'
    return True, f"Compatible · {x['inicio']}–{x['fin']} · {x['libre']} min libres estimados tras incorporar la visita."


def optimizar_jornadas(con, cliente, fecha, duracion, jornada_actual=None, anterior=None, dias=0, *, motivo=None):
    """Enumera fechas inclusivas; devuelve ranking y referencia primera factible.
    No reserva, no cambia visitas ni autoriza excepciones.
    """
    d=to_date(fecha)
    if d is None: return None
    d=max(d,hoy())
    try:
        n=int(duracion if duracion is not None else duracion_cliente(cliente))
    except (ValueError,TypeError,OverflowError):
        return None
    if not 30<=n<=480: return None
    jornadas=list(jornadas_preferidas(cliente))
    if jornada_actual in jornadas:
        jornadas.remove(jornada_actual); jornadas.insert(0,jornada_actual)
    try:
        validar_visita_vigente(con,cliente['id_cliente'],anterior)
    except ValueError:
        return None
    etiqueta,peso=prioridad(motivo)
    factibles=[]; evaluadas=0
    for i in range(dias+1):
        f=d+timedelta(days=i)
        for j in jornadas:
            evaluadas+=1
            try:
                p=capacidad(con,f,j,cliente['id_cliente'],n,anterior)
                if not p['factible']: continue
                a=capacidad(con,f,j,exclude=anterior)
                if not a['ruta_factible']: continue
            except (ValueError,TypeError): continue
            delta_t=p['traslado']-a['traslado']; delta_m=p['margen']-a['margen']
            factibles.append(dict(fecha=str(f),jornada=j,duracion=n,traslado=delta_t,margen=delta_m,
                                  costo=n+delta_t+delta_m,libre=p['libre'],orden=p['orden'],km=p['km'],
                                  espera=p['espera'],inicio=p['inicio'],fin=p['fin']))
    if not factibles: return None
    primera=factibles[0]; f0=to_date(primera['fecha'])
    for r in factibles:
        r['dias']=(to_date(r['fecha'])-f0).days
        r['penalizacion']=peso*r['dias']; r['objetivo']=r['costo']+r['penalizacion']
    ranking=sorted(factibles,key=lambda r:(r['objetivo'],r['fecha'],jornadas.index(r['jornada'])))
    return dict(mejor=ranking[0],primera=primera,alternativas=ranking,evaluadas=evaluadas,
                prioridad=etiqueta,peso=peso,desde=str(d),hasta=str(d+timedelta(days=dias)))


def sugerir_jornada(con, cliente, fecha, duracion, jornada_actual=None, anterior=None, dias=0, *, motivo=None):
    r=optimizar_jornadas(con,cliente,fecha,duracion,jornada_actual,anterior,dias,motivo=motivo)
    return (r['mejor']['fecha'],r['mejor']['jornada']) if r else None
