"""Registro operativo breve y detalle opcional; conserva el historial original."""
import hashlib
import json
from datetime import timedelta
from database import get_client, event
from services.fechas import hoy, to_date, modo_reloj
from services.tiempo_agenda import ahora, instante, permite_registrar
from services.mantenimientos import register_maintenance
from services.gestion_recomendaciones import guardar_decision
from services.gestion_comunicaciones import preparar_esquema, PREVENTIVAS

ACTIVIDADES = ('Mantención preventiva completada','Mantención preventiva parcial','Limpieza de paneles','Inspección técnica','Reparación correctiva')
RESULTADOS = ('Trabajo completado','Requiere seguimiento energético','Requiere otra intervención','Trabajo parcialmente realizado')
ESTADOS = ('No revisado','Conforme','Con hallazgos','No aplica')


def migrar_registro(con):
    con.execute('''CREATE TABLE IF NOT EXISTS detalle_intervenciones (
        mid TEXT PRIMARY KEY, vid TEXT UNIQUE, cid TEXT NOT NULL, fecha TEXT NOT NULL,
        actividades TEXT NOT NULL, resultado TEXT NOT NULL, observacion TEXT NOT NULL,
        inspeccion TEXT NOT NULL, mediciones TEXT NOT NULL, casos TEXT NOT NULL)''')


def clave_item(item):
    return 'insp-' + hashlib.sha256(item['texto'].encode('utf-8')).hexdigest()[:16]


def casos_vinculados(con, vid):
    preparar_esquema(con)
    if not vid:
        return []
    return [dict(r) for r in con.execute('''SELECT DISTINCT a.* FROM alertas a WHERE a.id_alerta IN (
        SELECT id_alerta FROM agenda WHERE id_visita=?
        UNION SELECT aid FROM jornada_solicitudes WHERE visita=? AND estado='Aceptada'
        UNION SELECT sc.aid FROM solicitud_casos sc JOIN jornada_solicitudes s ON s.id=sc.sid WHERE s.visita=? AND s.estado='Aceptada')''',(vid,vid,vid))]


def items_inspeccion(con, cid, vid=None):
    from services.conocimiento_tecnico import comprobaciones
    c=get_client(cid,con)
    i=con.execute('SELECT modelo_panel,modelo_inversor FROM instalaciones WHERE id_instalacion=?',(c['id_instalacion'],)).fetchone()
    casos=casos_vinculados(con,vid)
    tipos=[r['tipo_alerta'] for r in casos]
    if tipos==['Sin comunicación']:
        tipos=[]  # visita física: incluir seguridad y equipo
    return comprobaciones(i['modelo_panel'],i['modelo_inversor'],tipos)[0]


def medicion(con, iid, t, antes):
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='telemetria_simulada'").fetchone():
        return None
    stamp=int(t.timestamp()); lo,hi=(stamp-300,stamp) if antes else (stamp,stamp+300)
    hi=min(hi,int(ahora().timestamp()))
    row=con.execute('''SELECT * FROM telemetria_simulada WHERE id_instalacion=? AND instante_utc BETWEEN ? AND ?
      ORDER BY ABS(instante_utc-?) LIMIT 1''',(iid,lo,hi,stamp)).fetchone()
    if not row:
        return None
    x=dict(row); e=x['potencia_esperada_kw']; o=x['potencia_observada_kw']
    x['rendimiento_pct']=100*o/e if o is not None and e>=0.1 and x['estado_comunicacion']=='En línea' and x['irradiancia_w_m2']>=100 else None
    return x


def registrar_intervencion(con,cid,vid,f):
    migrar_registro(con)
    d=to_date(f.get('maint-date')); v=None
    if vid:
        v=con.execute('SELECT * FROM agenda WHERE id_visita=? AND id_cliente=?',(vid,cid)).fetchone()
        if not v or not permite_registrar(con,v):
            raise ValueError('La visita aún no comienza o ya tiene un resultado registrado.')
        if d!=to_date(v['fecha']):
            raise ValueError('Usa la fecha de la visita para registrar su resultado.')
    if not d or d>hoy(): raise ValueError('Indica una fecha de intervención válida.')
    acts=list(dict.fromkeys(f.get('maint-activities') or []))
    if not acts or any(x not in ACTIVIDADES for x in acts): raise ValueError('Selecciona las actividades efectivamente realizadas.')
    if all(x in acts for x in ACTIVIDADES[:2]): raise ValueError('Selecciona preventiva completa o parcial, no ambas.')
    result=f.get('maint-result')
    if result not in RESULTADOS: raise ValueError('Selecciona el resultado de la intervención.')
    obs=str(f.get('maint-observation') or '').strip()
    if result in RESULTADOS[2:] and not obs: raise ValueError('Indica qué trabajo o problema quedó pendiente.')
    if ACTIVIDADES[1] in acts and result==RESULTADOS[0]: raise ValueError('Una preventiva parcial requiere seguimiento u otra intervención.')
    checklist=[]
    for item in items_inspeccion(con,cid,vid):
        key=clave_item(item); val=f.get(key) or 'No revisado'
        if val not in ESTADOS: raise ValueError('Resultado de inspección inválido.')
        if val!='No revisado' or f.get(key+'-nota'):
            checklist.append({**item,'resultado':val,'nota':str(f.get(key+'-nota') or '').strip()})
    c=get_client(cid,con); snapshots={}
    a,b=f.get('maint-start'),f.get('maint-end')
    if bool(a)!=bool(b): raise ValueError('Indica ambas horas reales o deja ambas vacías.')
    if a and b:
        if modo_reloj()!='real': raise ValueError('Las mediciones por hora solo se recuperan en modo real.')
        ta,tb=instante(d,a),instante(d,b)
        if ta>=tb or tb>ahora(): raise ValueError('Comprueba que inicio y fin sean horas reales ya transcurridas.')
        snapshots={'inicio':ta.isoformat(),'fin':tb.isoformat(),'antes':medicion(con,c['id_instalacion'],ta,True),'despues':medicion(con,c['id_instalacion'],tb,False)}
    casos=casos_vinculados(con,vid)
    from services.recuperacion_simulada import opciones_recuperacion, registrar_efectos
    tipos=list(dict.fromkeys(f.get('maint-simular') or []))
    permitidos=opciones_recuperacion(con,cid,casos,vid)
    if any(t not in permitidos for t in tipos): raise ValueError('Selecciona únicamente problemas energéticos activos de esta intervención.')
    if tipos and (modo_reloj()!='real' or ACTIVIDADES[4] not in acts or result not in RESULTADOS[:2]):
        raise ValueError('La corrección sintética requiere modo real, reparación correctiva y resultado completado o en seguimiento.')
    if tipos and not vid:
        casos=[dict(r) for r in con.execute("SELECT * FROM alertas WHERE id_cliente=? AND estado='Activa' AND origen='Monitoreo energético'",(cid,)) if r['tipo_alerta'] in tipos]
    preventiva=ACTIVIDADES[0] in acts
    kind='Preventivo' if preventiva else 'Correctivo' if ACTIVIDADES[4] in acts else 'Preventiva parcial' if ACTIVIDADES[1] in acts else 'Inspección'
    manuales=[('Observación de intervención',f.get('maint-observation'))]
    manuales.extend((i['texto'], f.get(clave_item(i)+'-nota')) for i in checklist)
    mid=register_maintenance(con,cid,kind,d,obs or 'Sin observaciones adicionales',' / '.join(acts),result,ACTIVIDADES[2] in acts,vid,manuales=manuales)
    if modo_reloj()=='real':
        registrar_efectos(con,mid=mid,cid=cid,iid=c['id_instalacion'],tipos=tipos,limpieza=ACTIVIDADES[2] in acts)
    for r in casos:
        if r['tipo_alerta'] in PREVENTIVAS:
            if preventiva: guardar_decision(con,r['id_alerta'],'Atendida','Mantención preventiva completada.')
            else: guardar_decision(con,r['id_alerta'],'Pendiente','La preventiva no se completó.')
        elif r['estado']=='Activa':
            status='Pendiente' if result in RESULTADOS[2:] or not ({ACTIVIDADES[3],ACTIVIDADES[4]} & set(acts)) else 'En seguimiento'
            guardar_decision(con,r['id_alerta'],status,'Intervención registrada; recuperación energética aún no verificada. '+result)
    con.execute('INSERT INTO detalle_intervenciones VALUES (?,?,?,?,?,?,?,?,?,?)',(mid,vid,cid,str(d),json.dumps(acts,ensure_ascii=False),result,obs,json.dumps(checklist,ensure_ascii=False),json.dumps(snapshots,ensure_ascii=False),json.dumps([r['id_alerta'] for r in casos])))
    return mid
