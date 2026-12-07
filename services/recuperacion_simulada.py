"""Cambios prospectivos del escenario sintético; nunca editan muestras ni incidentes originales."""
from datetime import datetime, timedelta
import numpy as np
from database import connection, event
from services.generacion_energetica import ZONA, PASO, reloj, limites, perfil

TIPOS = ('Bajo rendimiento', 'Interrupción de generación', 'Sin comunicación')
LIMPIEZA = 'Limpieza de paneles'


def esquema_recuperacion(con):
    con.execute('''CREATE TABLE IF NOT EXISTS recuperacion_simulada (
        mid TEXT NOT NULL, iid TEXT NOT NULL, tipo TEXT NOT NULL,
        objetivo TEXT NOT NULL, efecto_utc INTEGER NOT NULL,
        registrado_utc INTEGER NOT NULL, PRIMARY KEY(mid, objetivo))''')
    con.execute('CREATE INDEX IF NOT EXISTS ix_recuperacion_iid ON recuperacion_simulada(iid, efecto_utc)')
    con.execute('''CREATE TABLE IF NOT EXISTS recuperacion_remota (
        sid INTEGER NOT NULL, aid TEXT NOT NULL, efecto_utc INTEGER NOT NULL,
        cierre_utc INTEGER, PRIMARY KEY(sid,aid))''')


def incidentes_dia(con, iid, dia):
    return con.execute('''SELECT id_incidente, tipo_incidente, factor_generacion FROM incidentes
        WHERE id_instalacion=? AND fecha_inicio<=? AND
        (fecha_resolucion IS NULL OR fecha_resolucion>?)''', (iid, str(dia), str(dia))).fetchall()


def tipo_incidente(r):
    if r['tipo_incidente'] == 'Pérdida de comunicación WiFi':
        return TIPOS[2]
    f = float(r['factor_generacion'])
    return TIPOS[1] if f == 0 else TIPOS[0] if 0 < f < 1 else None


def opciones_recuperacion(con, cid, casos, vid=None):
    if not vid:
        casos = con.execute("SELECT tipo_alerta, estado FROM alertas WHERE id_cliente=? AND origen='Monitoreo energético'", (cid,)).fetchall()
    return [t for t in TIPOS if any(r['tipo_alerta']==t and r['estado']=='Activa' for r in casos)]


def registrar_efectos(con, *, mid, cid, iid, tipos, limpieza, momento=None):
    """Se llama en la misma transacción que el registro técnico. Efecto a partir del próximo tick."""
    esquema_recuperacion(con)
    now = (momento or reloj()).astimezone(ZONA)
    ts = int(now.timestamp())
    ultimo = None
    if con.execute("SELECT 1 FROM sqlite_master WHERE name='telemetria_simulada'").fetchone():
        ultimo = con.execute('SELECT MAX(instante_utc) FROM telemetria_simulada WHERE id_instalacion=?', (iid,)).fetchone()[0]
    efectivo = max(ts, ultimo or ts)//PASO*PASO + PASO
    objetivos = []
    ya = {r[0] for r in con.execute('SELECT objetivo FROM recuperacion_simulada WHERE iid=?', (iid,))}
    rs = incidentes_dia(con, iid, now.date())
    for tipo in tipos:
        matches = [r['id_incidente'] for r in rs if tipo_incidente(r)==tipo and r['id_incidente'] not in ya]
        if not matches:
            raise ValueError(f'No existe una falla sintética pendiente compatible con «{tipo}». Desmarca esa opción para guardar el trabajo sin simular esa corrección.')
        objetivos.extend((tipo, x) for x in matches)
    if limpieza:
        objetivos.append((LIMPIEZA, 'limpieza'))
    for tipo, obj in objetivos:
        con.execute('INSERT INTO recuperacion_simulada VALUES (?,?,?,?,?,?)', (mid,iid,tipo,obj,efectivo,ts))
    if objetivos:
        event(con,cid,iid,now.date(),'Emulación','Cambio de escenario registrado',
              'Efecto prospectivo: '+', '.join(dict.fromkeys(t for t,_ in objetivos))+'; no certifica reparación real.',mid)
    return efectivo if objetivos else None


def perfil_con_intervenciones(con, dia, p):
    """El plan diario congelado permanece intacto; aplica eventos por instante de muestra."""
    esquema_recuperacion(con)
    v = perfil(dia,p)
    a,b = limites(dia)
    t = v['t']
    fault = np.full(len(t),p['fault'],dtype=float)
    dirt = np.full(len(t),p['dirt'],dtype=float)
    offline = np.full(len(t),p['offline'],dtype=bool)
    rows = con.execute('SELECT * FROM recuperacion_simulada WHERE iid=? AND efecto_utc<? ORDER BY efecto_utc,mid,objetivo', (p['iid'],b)).fetchall()
    if rows:
        incidents = incidentes_dia(con,p['iid'],dia)
        ids = {r['id_incidente'] for r in incidents}
        times = sorted({max(a,r['efecto_utc']) for r in rows if r['objetivo'] in ids})
        for ts in times:
            resueltos = {r['objetivo'] for r in rows if r['efecto_utc']<=ts}
            restan = [r for r in incidents if r['id_incidente'] not in resueltos]
            mask=t>=ts
            fault[mask]=min([float(r['factor_generacion']) for r in restan]+[1.])
            offline[mask]=any(tipo_incidente(r)==TIPOS[2] for r in restan)
        for r in rows:
            if r['objetivo']=='limpieza' and a<=r['efecto_utc']<b:
                dirt[t>=r['efecto_utc']]=0.
    v['simulated']=np.minimum(p['ac'],v['expected']*(1-dirt)*p['degradation']*fault*p['noise'])
    v.update(offline=offline,fault=fault,dirt=dirt)
    return v


def ultimos_efectos(iid, con=None):
    if con is None:
        with connection() as c:
            return ultimos_efectos(iid,c)
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='recuperacion_simulada'").fetchone():
        return []
    return [dict(r) for r in con.execute('''SELECT mid,tipo,efecto_utc FROM recuperacion_simulada
        WHERE iid=? GROUP BY mid,tipo,efecto_utc ORDER BY efecto_utc DESC,mid,tipo''',(iid,))]


def evidencia_recuperacion(con, iid, efecto, tipo, *, momento=None):
    """Evidencia instantánea separada de tres días completos consecutivos."""
    from services.gestion_recomendaciones import criterio_actual
    now=(momento or reloj()).astimezone(ZONA)
    loss,_=criterio_actual(con)
    threshold=1-loss/100
    if int(now.timestamp())<efecto:
        return 'Pendiente de próxima emisión',0
    rs=[]
    if con.execute("SELECT 1 FROM sqlite_master WHERE name='telemetria_simulada'").fetchone():
        rs=con.execute('''SELECT * FROM telemetria_simulada WHERE id_instalacion=? AND instante_utc BETWEEN ? AND ?
            ORDER BY instante_utc DESC LIMIT 21''',(iid,efecto,int(now.timestamp()))).fetchall()
    def buena(r):
        if r['estado_comunicacion']!='En línea' or r['potencia_observada_kw'] is None:
            return False
        if tipo==TIPOS[2]: return True
        return r['irradiancia_w_m2']>=100 and r['potencia_esperada_kw']>=.1 and r['potencia_observada_kw']>=threshold*r['potencia_esperada_kw']
    reciente=(len(rs)==21 and int(now.timestamp())-rs[0]['instante_utc']<=3*PASO
        and all(a['instante_utc']-b['instante_utc']==PASO for a,b in zip(rs,rs[1:])) and all(buena(r) for r in rs))
    # Excluir día de la modificación: puede mezclar estados anteriores y posteriores.
    primer=datetime.fromtimestamp(efecto,ZONA).date()+timedelta(days=1)
    d=now.date()-timedelta(days=1); n=0
    while d>=primer:
        r=con.execute('SELECT energia_esperada_kwh,energia_observada_kwh FROM monitoreo WHERE id_instalacion=? AND fecha=?',(iid,str(d))).fetchone()
        if not r or r[1] is None or (tipo!=TIPOS[2] and (r[0]<1 or r[1]<threshold*r[0])): break
        n+=1; d-=timedelta(days=1)
    return ('Tres días completos dentro de referencia' if n>=3 else 'Mejora reciente observada; falta seguimiento diario' if reciente else 'En seguimiento; aún sin evidencia suficiente'),n

# El origen REMOTA:<sid> identifica el cambio de escenario sin inventar una visita.
def _tabla_remota(con):
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE name='recuperacion_remota'").fetchone())


def estado_simulacion_remota(con, sid, *, momento=None):
    """Consulta de solo lectura. Devuelve elegibilidad y vínculos explícitos."""
    s = con.execute('SELECT * FROM jornada_solicitudes WHERE id=?', (sid,)).fetchone()
    if not s or s['estado'] != 'Conectividad restablecida' or s['jornada'] != 'Remota':
        return None
    from database import get_client
    c = get_client(s['cid'], con)
    if c.get('estado_cliente') == 'Inactivo':
        return {'estado':'no disponible', 'texto':'Ficha archivada.'}
    if _tabla_remota(con):
        filas = con.execute('SELECT * FROM recuperacion_remota WHERE sid=?', (sid,)).fetchall()
        if filas:
            cerrado = all(r['cierre_utc'] is not None for r in filas)
            return {'estado':'cerrado' if cerrado else 'iniciado', 'texto':
                'Recuperación sostenida verificada; caso en Historial.' if cerrado else
                'Restablecimiento sintético iniciado. Consulta el seguimiento del caso.'}
    ids = {r[0] for r in con.execute('SELECT aid FROM solicitud_casos WHERE sid=?',(sid,))} if con.execute("SELECT 1 FROM sqlite_master WHERE name='solicitud_casos'").fetchone() else set()
    if s['aid']: ids.add(s['aid'])
    aids = []
    for aid in sorted(ids):
        r=con.execute('''SELECT a.*,g.gestion FROM alertas a LEFT JOIN gestion_alertas g USING(id_alerta) WHERE a.id_alerta=?''',(aid,)).fetchone()
        if not r or r['id_cliente']!=s['cid'] or r['id_instalacion']!=c['id_instalacion'] or r['tipo_alerta']!=TIPOS[2] or r['estado']!='Activa' or r['gestion']!='En seguimiento':
            continue
        # No permitir activar una gestión antigua superada por otra solicitud del mismo caso.
        posterior=con.execute('''SELECT 1 FROM jornada_solicitudes j WHERE j.cid=? AND j.id>? AND
            (j.aid=? OR EXISTS(SELECT 1 FROM solicitud_casos sc WHERE sc.sid=j.id AND sc.aid=?)) LIMIT 1''',(s['cid'],sid,aid,aid)).fetchone()
        if not posterior: aids.append(aid)
    if not aids:
        return {'estado':'no disponible','texto':'No hay una alerta activa de conectividad vinculada a esta gestión.'}
    now=(momento or reloj()).astimezone(ZONA)
    ya={r[0] for r in con.execute('SELECT objetivo FROM recuperacion_simulada WHERE iid=?',(c['id_instalacion'],))} if con.execute("SELECT 1 FROM sqlite_master WHERE name='recuperacion_simulada'").fetchone() else set()
    if not any(tipo_incidente(r)==TIPOS[2] and r['id_incidente'] not in ya for r in incidentes_dia(con,c['id_instalacion'],now.date())):
        return {'estado':'no disponible','texto':'No existe una falla WiFi sintética pendiente compatible.'}
    return {'estado':'disponible','cid':s['cid'],'iid':c['id_instalacion'],'aids':aids}


def simular_restablecimiento_remoto(con, sid, *, momento=None):
    """Escritura explícita, transaccional e idempotente; sin editar historia."""
    estado=estado_simulacion_remota(con,sid,momento=momento)
    if not estado or estado['estado']!='disponible':
        raise ValueError('No se puede iniciar esta simulación: '+(estado or {}).get('texto','gestión no compatible.'))
    efectivo=registrar_efectos(con,mid=f'REMOTA:{sid}',cid=estado['cid'],iid=estado['iid'],tipos=[TIPOS[2]],limpieza=False,momento=momento)
    con.executemany('INSERT INTO recuperacion_remota(sid,aid,efecto_utc) VALUES (?,?,?)',[(sid,aid,efectivo) for aid in estado['aids']])
    return efectivo


def seguimiento_remoto(con, *, momento=None):
    if not _tabla_remota(con): return {}
    now=(momento or reloj()).astimezone(ZONA)
    resultado={}
    for r in con.execute('''SELECT rr.*,a.id_instalacion,a.id_cliente,a.estado,g.gestion,c.estado_cliente
        FROM recuperacion_remota rr JOIN alertas a ON a.id_alerta=rr.aid
        LEFT JOIN gestion_alertas g ON g.id_alerta=rr.aid JOIN clientes c ON c.id_cliente=a.id_cliente
        ORDER BY rr.efecto_utc DESC,rr.sid DESC'''):
        if r['aid'] in resultado: continue
        if r['cierre_utc'] is not None:
            texto,dias='Recuperación sostenida verificada',3
        elif r['gestion']!='En seguimiento' or r['estado_cliente']=='Inactivo':
            continue
        else:
            texto,dias=evidencia_recuperacion(con,r['id_instalacion'],r['efecto_utc'],TIPOS[2],momento=now)
            if dias>=3 and not _comunicacion_reciente(con,r['id_instalacion'],r['efecto_utc'],now):
                texto='Tres días completos verificados; pendiente confirmar comunicación reciente'
        resultado[r['aid']]={**dict(r),'texto':texto,'dias':dias,'mid':f"REMOTA:{r['sid']}",'remota':True}
    return resultado


def _comunicacion_reciente(con,iid,efecto,now):
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='telemetria_simulada'").fetchone(): return False
    stamp=int(now.timestamp())
    rs=con.execute('''SELECT instante_utc,estado_comunicacion,potencia_observada_kw FROM telemetria_simulada
        WHERE id_instalacion=? AND instante_utc BETWEEN ? AND ? ORDER BY instante_utc DESC LIMIT 21''',(iid,efecto,stamp)).fetchall()
    return (len(rs)==21 and stamp-rs[0]['instante_utc']<=3*PASO
        and all(a['instante_utc']-b['instante_utc']==PASO for a,b in zip(rs,rs[1:]))
        and all(r['estado_comunicacion']=='En línea' and r['potencia_observada_kw'] is not None for r in rs))


def cerrar_recuperaciones_remotas(con, *, momento=None):
    """Cierre persistente y notificación única; se ejecuta en el servidor."""
    from services.gestion_recomendaciones import guardar_decision
    from services.centro_notificaciones import publicar
    now=(momento or reloj()).astimezone(ZONA)
    for aid,e in seguimiento_remoto(con,momento=now).items():
        if e['cierre_utc'] is not None or e['gestion']!='En seguimiento' or e['estado_cliente']=='Inactivo' or e['estado']=='Activa' or e['dias']<3:
            continue
        # No cerrar si reapareció otra alerta de conectividad de esta instalación.
        if con.execute("SELECT 1 FROM alertas WHERE id_instalacion=? AND tipo_alerta=? AND estado='Activa'",(e['id_instalacion'],TIPOS[2])).fetchone(): continue
        if not _comunicacion_reciente(con,e['id_instalacion'],e['efecto_utc'],now): continue
        con.execute('UPDATE recuperacion_remota SET cierre_utc=? WHERE sid=? AND aid=? AND cierre_utc IS NULL',(int(now.timestamp()),e['sid'],aid))
        guardar_decision(con,aid,'Atendida','Recuperación sostenida de conectividad verificada en telemetría sintética; tres días completos y comunicación reciente.')
        publicar(con,clave=f'recuperacion-remota:{aid}:{e["sid"]}',categoria='recuperacion',cid=e['id_cliente'],titulo='Conectividad recuperada',detalle='Recuperación sintética sostenida verificada. El caso pasó al Historial.',instante=int(now.timestamp()),referencia=str(e['sid']),severidad='info')
