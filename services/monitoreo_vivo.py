"""Persistencia de telemetría sintética y consolidación de días completos."""
from datetime import date, datetime, timedelta, timezone
import json
import calendar
import threading
import time
import logging
import numpy as np
import pandas as pd
from config import FIN
from database import connection, insert, new_id, event
from services.generacion_energetica import ZONA, PASO, reloj, limites, semilla
from services.recuperacion_simulada import esquema_recuperacion, perfil_con_intervenciones

LOG = logging.getLogger(__name__)
TASAS = {1:.0018,2:.0018,3:.001,4:.001,5:.001,6:.0008,7:.0008,8:.0008,9:.0015,10:.0015,11:.0015,12:.0018}


def migrar(con):
    esquema_recuperacion(con)
    con.execute('''CREATE TABLE IF NOT EXISTS telemetria_simulada (
        id_instalacion TEXT NOT NULL, instante_utc INTEGER NOT NULL,
        potencia_esperada_kw REAL NOT NULL, potencia_observada_kw REAL,
        irradiancia_w_m2 REAL NOT NULL, temperatura_modulo_c REAL NOT NULL,
        estado_comunicacion TEXT NOT NULL, estado_inversor TEXT NOT NULL,
        PRIMARY KEY(id_instalacion,instante_utc))''')
    con.execute('''CREATE TABLE IF NOT EXISTS simulacion_plan_diario (
        id_instalacion TEXT NOT NULL, fecha TEXT NOT NULL, parametros TEXT NOT NULL,
        PRIMARY KEY(id_instalacion,fecha))''')
    con.execute('''CREATE TABLE IF NOT EXISTS simulacion_consolidaciones (
        id_instalacion TEXT NOT NULL, fecha TEXT NOT NULL, origen TEXT NOT NULL,
        PRIMARY KEY(id_instalacion,fecha))''')
    con.execute('CREATE INDEX IF NOT EXISTS ix_telemetria_instante ON telemetria_simulada(instante_utc)')


def ultimo_dia_monitoreo(con=None):
    if con is None:
        with connection() as c:
            return ultimo_dia_monitoreo(c)
    v = con.execute('SELECT MAX(fecha) FROM monitoreo').fetchone()[0]
    return date.fromisoformat(str(v)[:10]) if v else FIN


def instalaciones(con):
    return [dict(r) for r in con.execute('''SELECT i.*, c.id_cliente FROM instalaciones i
        JOIN clientes c ON c.id_instalacion=i.id_instalacion
        WHERE COALESCE(c.estado_cliente,'Activo') <> 'Inactivo'
        AND i.potencia_dc_kwp>0 AND i.potencia_ac_kw>0
        AND i.lat BETWEEN -90 AND 90 AND i.lon BETWEEN -180 AND 180
        AND i.coef_temp_potencia IS NOT NULL AND i.eficiencia_eu_pct>0''')]


def plan(con, i, dia):
    iid, d = i['id_instalacion'], dia.isoformat()
    row = con.execute('SELECT parametros FROM simulacion_plan_diario WHERE id_instalacion=? AND fecha=?',(iid,d)).fetchone()
    if row:
        return json.loads(row[0])
    # Una plantilla meteorológica histórica del mismo día del año; si no existe,
    # usar una instalación cercana de la misma comuna, luego la cartera.
    year = 2025 if dia.month==12 else 2026
    fecha_ref = date(year,dia.month,min(dia.day,calendar.monthrange(year,dia.month)[1])).isoformat()
    m = con.execute('''SELECT m.* FROM meteorologia m JOIN instalaciones i ON i.id_instalacion=m.id_instalacion
        WHERE m.fecha<=? AND substr(m.fecha,6,2)=? AND
        (m.id_instalacion=? OR i.comuna=?)
        ORDER BY CASE WHEN m.id_instalacion=? THEN 0 ELSE 1 END,
        ABS(julianday(m.fecha)-julianday(?)),m.id_instalacion,m.fecha LIMIT 1''',
        (str(FIN),f'{dia.month:02d}',iid,i['comuna'],iid,fecha_ref)).fetchone()
    if m is None:
        m = con.execute('SELECT * FROM meteorologia WHERE fecha<=? ORDER BY ABS(julianday(fecha)-julianday(?)),id_instalacion LIMIT 1',(str(FIN),fecha_ref)).fetchone()
    if m is None:
        raise ValueError('No hay meteorología histórica para emular.')
    prev = con.execute('''SELECT s.suciedad_pct,m.precipitacion_mm FROM control_simulacion s
        LEFT JOIN meteorologia m ON m.id_instalacion=s.id_instalacion AND m.fecha=s.fecha
        WHERE s.id_instalacion=? AND s.fecha<? ORDER BY s.fecha DESC LIMIT 1''',(iid,d)).fetchone()
    dirt = float(prev[0])/100 if prev else 0
    if prev and (prev[1] or 0)>=5:
        dirt *= .25
    # Las limpiezas del día anterior se aplican al siguiente día de simulación.
    clean = con.execute('''SELECT 1 FROM mantenimientos WHERE id_instalacion=? AND fecha=?
        AND limpieza_paneles IN (1,'1','True') AND estado='Realizado'
        AND NOT EXISTS (SELECT 1 FROM recuperacion_simulada r WHERE r.mid=mantenimientos.id_mantenimiento AND r.objetivo='limpieza') LIMIT 1''',(iid,str(dia-timedelta(days=1)))).fetchone()
    dirt = 0 if clean else min(.25,dirt+TASAS[dia.month])
    incidents = con.execute('''SELECT tipo_incidente,factor_generacion FROM incidentes
        WHERE id_instalacion=? AND fecha_inicio<=? AND (fecha_resolucion IS NULL OR fecha_resolucion>?)''',(iid,d,d)).fetchall()
    age = max(0,(dia-date.fromisoformat(i['fecha_instalacion'][:10])).days)/365.25
    rng = np.random.default_rng(semilla(iid,d,'dia'))
    p = dict(iid=iid,lat=float(i['lat']),lon=float(i['lon']),tilt=float(i['inclinacion_grados'] or 0),az=float(i['azimut_grados'] or 0),dc=float(i['potencia_dc_kwp']),ac=float(i['potencia_ac_kw']),coef=float(i['coef_temp_potencia']),eff=float(i['eficiencia_eu_pct']),dirt=dirt,degradation=.995**age,fault=min([float(r[1]) for r in incidents]+[1.]),offline=any(r[0]=='Pérdida de comunicación WiFi' for r in incidents),noise=float(rng.uniform(.98,1.02)),temp=float(m['temperatura_media_c']),temp_max=float(m['temperatura_maxima_c']),wind=float(m['viento_medio_ms']),rain=float(m['precipitacion_mm']),humidity=float(m['humedad_media_pct']),cloud=float(m['nubosidad_media_pct']),irr_h=float(m['irradiacion_horizontal_kwh_m2']),irr_p=float(m['irradiacion_panel_kwh_m2']),weather_source=m['fecha'])
    con.execute('INSERT INTO simulacion_plan_diario VALUES (?,?,?)',(iid,d,json.dumps(p)))
    return p


def consolidar(con,i,dia):
    iid,d=i['id_instalacion'],str(dia)
    if con.execute('SELECT 1 FROM monitoreo WHERE id_instalacion=? AND fecha=?',(iid,d)).fetchone():
        return False
    p=plan(con,i,dia)
    if p.get('inicio_parcial'):
        return False  # No evaluar como día completo una instalación incorporada a mitad de jornada.
    v=perfil_con_intervenciones(con,dia,p); dt=PASO/3600
    expected=float(v['expected'].sum()*dt); simulated=float(v['simulated'].sum()*dt)
    observed=None if v['offline'].any() else simulated
    comunicacion='Sin comunicación' if v['offline'].all() else 'Comunicación parcial' if v['offline'].any() else 'Operativo'
    ratio=None if observed is None or expected<=0 else observed/expected*100
    met=dict(id_instalacion=iid,fecha=d,temperatura_media_c=float(v['ambient'].mean()),temperatura_maxima_c=float(v['ambient'].max()),precipitacion_mm=p['rain'],viento_medio_ms=p['wind'],humedad_media_pct=p['humidity'],nubosidad_media_pct=p['cloud'],irradiacion_horizontal_kwh_m2=float(v['horizontal'].sum()*dt/1000),irradiacion_panel_kwh_m2=float(v['irradiance'].sum()*dt/1000))
    if not con.execute('SELECT 1 FROM meteorologia WHERE id_instalacion=? AND fecha=?',(iid,d)).fetchone():
        insert(con,'meteorologia',met)
    insert(con,'monitoreo',dict(**met,temperatura_modulo_max_c=float(v['module'].max()),energia_esperada_kwh=expected,energia_observada_kwh=observed,estado_comunicacion=comunicacion,rendimiento_pct=ratio,perdida_pct=None if ratio is None else max(0,100-ratio)))
    if not con.execute('SELECT 1 FROM control_simulacion WHERE id_instalacion=? AND fecha=?',(iid,d)).fetchone():
        insert(con,'control_simulacion',dict(id_instalacion=iid,fecha=d,suciedad_pct=float(v['dirt'][-1])*100,degradacion_pct=(1-p['degradation'])*100,factor_falla=float(v['fault'][-1]),energia_simulada_kwh=simulated))
    con.execute('INSERT INTO simulacion_consolidaciones VALUES (?,?,?)',(iid,d,'Modelo sintético diario; reconstrucción del mismo perfil de telemetría'))
    return True


def sincronizar_alertas(con, dia):
    from services.gestion_recomendaciones import detectar, criterio_actual
    loss,n=criterio_actual(con)
    # El detector sólo usa observaciones diarias, nunca los incidentes privados.
    m=pd.read_sql_query('SELECT * FROM monitoreo WHERE fecha<=?',con,params=(str(dia),))
    eps=detectar(m,loss,n)
    clients={r['id_instalacion']:r['id_cliente'] for r in instalaciones(con)}
    for iid,cid in clients.items():
        last=m.loc[m.id_instalacion.eq(iid),'fecha'].max()
        if last!=str(dia): continue
        wanted={r.tipo_alerta:r for r in eps[eps.id_instalacion.eq(iid)&eps.fin.eq(pd.Timestamp(dia))].itertuples()}
        active=con.execute("SELECT * FROM alertas WHERE id_instalacion=? AND origen='Monitoreo energético' AND estado='Activa'",(iid,)).fetchall()
        # Conservar ID y gestiones de episodios que continúan.
        for r in active:
            e=wanted.get(r['tipo_alerta'])
            if e is not None and str(e.inicio.date())==str(r['fecha_inicio'])[:10]:
                con.execute('UPDATE alertas SET descripcion=? WHERE id_alerta=?', (f"{r['tipo_alerta']}: {e.dias} días consecutivos.",r['id_alerta']))
                wanted.pop(r['tipo_alerta']); continue
            con.execute("UPDATE alertas SET estado='No vigente',fecha_cierre=? WHERE id_alerta=?",(str(dia),r['id_alerta']))
            event(con,cid,iid,dia,'Monitoreo energético','Episodio no vigente','El criterio diario dejó de cumplirse; no implica reparación comprobada.',r['id_alerta'])
        for tipo,e in wanted.items():
            aid=new_id(con,'alertas','id_alerta','ALT')
            insert(con,'alertas',dict(id_alerta=aid,id_instalacion=iid,id_cliente=cid,fecha_inicio=str(e.inicio.date()),fecha_deteccion=str(e.deteccion.date()),fecha_cierre=None,tipo_alerta=tipo,origen='Monitoreo energético',prioridad='Media' if tipo=='Bajo rendimiento' else 'Alta',estado='Activa',descripcion=f'{tipo}: {e.dias} días consecutivos.'))
            event(con,cid,iid,dia,'Monitoreo energético',tipo,'Detectado a partir de mediciones diarias sintéticas.',aid)


def actualizar(ahora=None, refrescar_evidencia=False):
    """Una transacción por tick; no se crean muestras futuras ni duplicadas."""
    now=(ahora or reloj()).astimezone(ZONA); today=now.date(); stamp=int(now.timestamp())//PASO*PASO
    with connection() as con:
        con.execute('BEGIN IMMEDIATE'); migrar(con)
        rows=instalaciones(con)
        starts={}
        nuevas=set()
        for i in rows:
            iid=i['id_instalacion']; last=con.execute('SELECT MAX(fecha) FROM monitoreo WHERE id_instalacion=?',(iid,)).fetchone()[0]
            first=con.execute('SELECT MIN(fecha) FROM simulacion_plan_diario WHERE id_instalacion=?',(iid,)).fetchone()[0]
            # Altas sin historial comienzan al ser descubiertas, nunca retrospectivamente.
            starts[iid]=date.fromisoformat(last)+timedelta(days=1) if last else date.fromisoformat(first) if first else today
            if not last and not first:
                nuevas.add(iid)
        start=min(starts.values(),default=today); days=0; daily=0
        while start<today:
            added=sum(consolidar(con,i,start) for i in rows if starts[i['id_instalacion']]<=start)
            if added:
                sincronizar_alertas(con,start); days+=1; daily+=added
            start+=timedelta(days=1)
        if refrescar_evidencia and not days:
            # Solo actualiza texto de episodios coincidentes; no crea ni cierra alertas.
            from services.gestion_recomendaciones import detectar, criterio_actual
            cierre=ultimo_dia_monitoreo(con)
            loss,n=criterio_actual(con)
            m=pd.read_sql_query('SELECT * FROM monitoreo WHERE fecha<=?',con,params=(str(cierre),))
            eps=detectar(m,loss,n)
            for e in eps[eps.fin.eq(pd.Timestamp(cierre))].itertuples():
                con.execute("UPDATE alertas SET descripcion=? WHERE id_instalacion=? AND tipo_alerta=? AND fecha_inicio=? AND estado='Activa' AND origen='Monitoreo energético'",(f'{e.tipo_alerta}: {e.dias} días consecutivos.',e.id_instalacion,e.tipo_alerta,str(e.inicio.date())))
        from services.gestion_recomendaciones import criterio_actual
        perdida, _ = criterio_actual(con)
        for i in rows:
            p=plan(con,i,today)
            if i['id_instalacion'] in nuevas:
                p['inicio_parcial']=stamp
                con.execute('UPDATE simulacion_plan_diario SET parametros=? WHERE id_instalacion=? AND fecha=?',(json.dumps(p),i['id_instalacion'],str(today)))
            v=perfil_con_intervenciones(con,today,p); a,_=limites(today); idx=(stamp-a)//PASO
            if not 0<=idx<len(v['t']): continue
            e=float(v['expected'][idx]); offline=bool(v['offline'][idx]); o=None if offline else float(v['simulated'][idx])
            status='Sin datos' if o is None else 'Sin irradiancia suficiente' if e<.001 else 'Sin generación' if o<.001 else 'Potencia reducida' if o<e*(1-perdida/100) else 'Generando'
            con.execute('INSERT OR IGNORE INTO telemetria_simulada VALUES (?,?,?,?,?,?,?,?)',(i['id_instalacion'],stamp,e,o,float(v['irradiance'][idx]),float(v['module'][idx]),'Sin comunicación' if offline else 'En línea',status))
        return days,daily,len(rows)


def iniciar_emulador():
    """El servidor sigue emitiendo aunque se cierre el navegador."""
    actualizar(refrescar_evidencia=True)
    def notificar():
        # Una falla de la bandeja no interrumpe la generación de mediciones.
        try:
            from services.centro_notificaciones import actualizar_en_servidor
            actualizar_en_servidor()
        except Exception:
            LOG.exception('No se pudo actualizar la bandeja; se reintentará.')
    notificar()
    def loop():
        from services.mantenimientos import sincronizar_cartera
        last=reloj().date()
        while True:
            threading.Event().wait(PASO - time.time() % PASO + .05)
            try:
                actualizar()
                notificar()
                now=reloj().date()
                if now!=last:
                    with connection() as con: sincronizar_cartera(con)
                    last=now
            except Exception:
                LOG.exception('No se pudo actualizar la telemetría sintética; se reintentará.')
    worker=threading.Thread(target=loop,name='solar-telemetria',daemon=True); worker.start(); return worker


def serie(iid):
    with connection() as con:
        exists=con.execute("SELECT 1 FROM sqlite_master WHERE name='telemetria_simulada'").fetchone()
        if not exists: return pd.DataFrame(),None
        data=pd.read_sql_query('SELECT * FROM telemetria_simulada WHERE id_instalacion=? ORDER BY instante_utc DESC LIMIT 240',con,params=(iid,)).sort_values('instante_utc')
        last=con.execute('SELECT MAX(instante_utc) FROM telemetria_simulada WHERE id_instalacion=? AND potencia_observada_kw IS NOT NULL',(iid,)).fetchone()[0]
        return data,last


def resumen():
    with connection() as con:
        total=len(instalaciones(con))
        exists=con.execute("SELECT 1 FROM sqlite_master WHERE name='telemetria_simulada'").fetchone()
        if not exists: return total,0,0,None
        stamp=con.execute('SELECT MAX(instante_utc) FROM telemetria_simulada').fetchone()[0]
        if stamp is None: return total,0,0,None
        r=con.execute("SELECT SUM(estado_comunicacion='En línea'),SUM(estado_comunicacion='Sin comunicación') FROM telemetria_simulada JOIN clientes USING(id_instalacion) WHERE instante_utc=? AND COALESCE(estado_cliente,'Activo')<>'Inactivo'",(stamp,)).fetchone()
        return total,int(r[0] or 0),int(r[1] or 0),stamp
