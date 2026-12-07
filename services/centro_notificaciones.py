"""Bandeja persistente: avisos independientes de alertas y decisiones técnicas."""
from database import connection
from services.generacion_energetica import PASO, reloj
from services.gestion_recomendaciones import criterio_actual

RETENCION_LEIDAS = 24 * 60 * 60
VENTANA_SEG = 300
MUESTRAS = VENTANA_SEG // PASO + 1
TIPOS = ('Interrupción de generación', 'Bajo rendimiento', 'Sin comunicación')


def esquema_notificaciones(con):
    con.execute('''CREATE TABLE IF NOT EXISTS centro_notificaciones (
        clave TEXT PRIMARY KEY, categoria TEXT NOT NULL, cid TEXT NOT NULL,
        titulo TEXT NOT NULL, detalle TEXT NOT NULL, creada_utc INTEGER NOT NULL,
        leida_utc INTEGER, cerrada_utc INTEGER, referencia TEXT,
        severidad TEXT NOT NULL DEFAULT 'info')''')
    columnas = {r[1] for r in con.execute('PRAGMA table_info(centro_notificaciones)')}
    if 'archivada_utc' not in columnas:
        con.execute('ALTER TABLE centro_notificaciones ADD COLUMN archivada_utc INTEGER')
    if 'motivo_archivo' not in columnas:
        con.execute('ALTER TABLE centro_notificaciones ADD COLUMN motivo_archivo TEXT')
    con.execute('CREATE INDEX IF NOT EXISTS ix_notificaciones_pendientes ON centro_notificaciones(cerrada_utc,leida_utc)')


def publicar(con, *, clave, categoria, cid, titulo, detalle, instante, referencia=None, severidad='info'):
    """Idempotente. El futuro receptor Gmail usará la clave única del mensaje.
    No gestiona alertas, solicitudes ni visitas; solo publica un aviso.
    """
    esquema_notificaciones(con)
    con.execute('''INSERT INTO centro_notificaciones
        (clave,categoria,cid,titulo,detalle,creada_utc,referencia,severidad)
        VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(clave) DO NOTHING''',
        (clave,categoria,cid,titulo,detalle,int(instante),referencia,severidad))


def _existe(con, tabla):
    return con.execute('SELECT 1 FROM sqlite_master WHERE type=? AND name=?', ('table',tabla)).fetchone() is not None


def _clasificar(r, perdida):
    if r['estado_comunicacion'] != 'En línea' or r['potencia_observada_kw'] is None:
        return 'Sin comunicación'
    if r['irradiancia_w_m2'] < 100 or r['potencia_esperada_kw'] < .1:
        return 'No evaluable'
    o,e=r['potencia_observada_kw'],r['potencia_esperada_kw']
    if o <= .001:
        return 'Interrupción de generación'
    if o < e*(1-perdida/100):
        return 'Bajo rendimiento'
    return 'Normal'


def _sincronizar_diarias(con, ahora):
    rows=con.execute('''SELECT a.*, COALESCE(g.gestion,'Pendiente') AS gestion
        FROM alertas a JOIN clientes c USING(id_cliente)
        LEFT JOIN gestion_alertas g USING(id_alerta)
        WHERE a.estado='Activa' AND a.origen='Monitoreo energético'
        AND COALESCE(c.estado_cliente,'Activo')<>'Inactivo' ''').fetchall()
    activas={(r['id_instalacion'],r['tipo_alerta']) for r in rows}
    claves=set()
    for r in rows:
        if r['gestion'] in ('Atendida','Descartada'):
            continue
        clave='diaria:'+r['id_alerta']; claves.add(clave)
        publicar(con,clave=clave,categoria='tecnica',cid=r['id_cliente'],
            titulo=r['tipo_alerta'],detalle=r['descripcion'],instante=ahora,
            referencia=r['id_alerta'],severidad='warning' if r['tipo_alerta']=='Bajo rendimiento' else 'danger')
        # Actualizar la evidencia del mismo episodio sin volver a marcarlo no leído.
        con.execute('UPDATE centro_notificaciones SET detalle=?,cerrada_utc=NULL WHERE clave=? AND (detalle<>? OR cerrada_utc IS NOT NULL)', (r['descripcion'],clave,r['descripcion']))
    for r in con.execute("SELECT clave FROM centro_notificaciones WHERE categoria='tecnica' AND cerrada_utc IS NULL").fetchall():
        if r['clave'] not in claves:
            con.execute('UPDATE centro_notificaciones SET cerrada_utc=? WHERE clave=?',(ahora,r['clave']))
    return activas


def _sincronizar_vivo(con, ahora, diarias):
    if not _existe(con,'telemetria_simulada'):
        return 'Sin telemetría disponible.'
    stamp=con.execute('SELECT MAX(instante_utc) FROM telemetria_simulada WHERE instante_utc<=?',(ahora,)).fetchone()[0]
    if stamp is None or ahora-stamp>3*PASO:
        return 'Telemetría sin actualización reciente; no se evalúan señales nuevas.'
    perdida,_=criterio_actual(con)
    grupos={}
    for r in con.execute('''SELECT t.*, c.id_cliente FROM telemetria_simulada t
        JOIN clientes c USING(id_instalacion) WHERE t.instante_utc BETWEEN ? AND ?
        AND COALESCE(c.estado_cliente,'Activo')<>'Inactivo'
        ORDER BY t.id_instalacion,t.instante_utc''',(stamp-VENTANA_SEG,stamp)):
        grupos.setdefault(r['id_instalacion'],[]).append(r)
    abiertas=con.execute("SELECT * FROM centro_notificaciones WHERE categoria='vivo' AND cerrada_utc IS NULL").fetchall()
    por_iid={}
    for r in abiertas: por_iid.setdefault(r['referencia'],[]).append(r)
    for iid,rs in grupos.items():
        if len(rs)!=MUESTRAS or any(b['instante_utc']-a['instante_utc']!=PASO for a,b in zip(rs,rs[1:])):
            continue
        estados={_clasificar(r,perdida) for r in rs}
        # Una noche o falta de irradiancia no cierra un episodio de producción.
        for n in por_iid.get(iid,[]):
            cubierta=(iid,n['titulo']) in diarias
            if n['titulo']=='Sin comunicación':
                recuperada=all(r['estado_comunicacion']=='En línea' and r['potencia_observada_kw'] is not None for r in rs)
            else:
                recuperada=len(estados)==1 and 'No evaluable' not in estados and 'Sin comunicación' not in estados and n['titulo'] not in estados
            if cubierta or recuperada:
                con.execute('UPDATE centro_notificaciones SET cerrada_utc=? WHERE clave=?',(ahora,n['clave']))
        if len(estados)!=1:
            continue
        tipo=next(iter(estados))
        if tipo not in TIPOS or (iid,tipo) in diarias:
            continue
        if con.execute("SELECT 1 FROM centro_notificaciones WHERE categoria='vivo' AND referencia=? AND titulo=? AND cerrada_utc IS NULL",(iid,tipo)).fetchone():
            continue
        detalle=('Cinco minutos de muestras consecutivas sin datos del inversor. No implica generación nula.' if tipo=='Sin comunicación' else
                 'Cinco minutos de potencia nula con irradiancia y potencia esperada suficientes.' if tipo=='Interrupción de generación' else
                 f'Cinco minutos de potencia inferior a la referencia ({100-perdida:g}% de la esperada), con irradiancia suficiente.')
        publicar(con,clave=f'vivo:{iid}:{tipo}:{stamp}',categoria='vivo',cid=rs[-1]['id_cliente'],titulo=tipo,
            detalle=detalle,instante=ahora,referencia=iid,severidad='warning' if tipo=='Bajo rendimiento' else 'danger')
    return 'Señales en vivo: 5 minutos consecutivos. No sustituyen al detector diario.'


def actualizar_bandeja(con, instante=None):
    esquema_notificaciones(con)
    ahora=int(reloj().timestamp()) if instante is None else int(instante)
    from datetime import datetime, timezone
    from services.recuperacion_simulada import cerrar_recuperaciones_remotas
    cerrar_recuperaciones_remotas(con,momento=datetime.fromtimestamp(ahora,timezone.utc))
    diarias=_sincronizar_diarias(con,ahora)
    # Retirar señales de instalaciones dadas de baja y las ya cubiertas por
    # el detector diario, incluso si no hay muestras recientes.
    for r in con.execute("SELECT clave,cid,referencia,titulo FROM centro_notificaciones WHERE categoria='vivo' AND cerrada_utc IS NULL").fetchall():
        activa=con.execute("SELECT 1 FROM clientes WHERE id_cliente=? AND COALESCE(estado_cliente,'Activo')<>'Inactivo'",(r['cid'],)).fetchone()
        if not activa or (r['referencia'],r['titulo']) in diarias:
            con.execute('UPDATE centro_notificaciones SET cerrada_utc=? WHERE clave=?',(ahora,r['clave']))
    aviso = _sincronizar_vivo(con,ahora,diarias)
    _archivar_superadas(con, ahora)
    con.execute("""UPDATE centro_notificaciones SET archivada_utc=?, motivo_archivo='Leída hace 24 horas'
        WHERE archivada_utc IS NULL AND cerrada_utc IS NULL AND leida_utc IS NOT NULL AND leida_utc<=?""", (ahora, ahora-RETENCION_LEIDAS))
    return aviso


def _archivar_superadas(con, ahora):
    """Conservar cada respuesta, pero no ofrecer como pendiente un caso ya confirmado.
    Solo rechazos/solicitudes de contacto; no descartar mensajes que requieren revisión.
    Una visita distinta debe cubrir todos los casos de la anterior.
    """
    if not all(_existe(con,t) for t in ('jornada_solicitudes','solicitud_casos','agenda')):
        return
    rows=con.execute("""SELECT n.clave,n.titulo,s.* FROM centro_notificaciones n
        JOIN jornada_solicitudes s ON CAST(s.id AS TEXT)=n.referencia AND s.cid=n.cid
        WHERE n.categoria='cliente' AND n.archivada_utc IS NULL AND n.cerrada_utc IS NULL
        AND n.titulo IN ('Visita no aceptada','Cliente solicita contacto')""").fetchall()
    def casos(s):
        return {r[0] for r in con.execute('SELECT aid FROM solicitud_casos WHERE sid=?',(s['id'],))} | ({s['aid']} if s['aid'] else set())
    for anterior in rows:
        motivo=None
        if anterior['titulo']=='Cliente solicita contacto' and anterior['estado']!='Pendiente':
            motivo='Solicitud ya gestionada'
        if anterior['jornada']!='Remota':
            anteriores=casos(anterior)
            posteriores=con.execute("""SELECT s.* FROM jornada_solicitudes s
                JOIN agenda a ON a.id_visita=s.visita AND a.id_cliente=s.cid
                WHERE s.cid=? AND s.id>=? AND s.estado='Aceptada' AND s.jornada<>'Remota'
                AND a.estado IN ('Confirmada','Agendada','Realizada') ORDER BY s.id DESC""",
                (anterior['cid'],anterior['id'])).fetchall()
            for posterior in posteriores:
                if posterior['id']==anterior['id'] or (anteriores and anteriores.issubset(casos(posterior))):
                    motivo=f"Superada por visita {posterior['visita']}"
                    break
        if motivo:
            con.execute('UPDATE centro_notificaciones SET archivada_utc=?,motivo_archivo=? WHERE clave=?',(ahora,motivo,anterior['clave']))


def leer(con, clave=None, instante=None):
    esquema_notificaciones(con)
    ahora=int(reloj().timestamp()) if instante is None else int(instante)
    if clave is None:
        con.execute('UPDATE centro_notificaciones SET leida_utc=? WHERE leida_utc IS NULL AND cerrada_utc IS NULL AND archivada_utc IS NULL',(ahora,))
    else:
        con.execute('UPDATE centro_notificaciones SET leida_utc=? WHERE clave=? AND leida_utc IS NULL',(ahora,clave))


def archivar(con, clave, instante=None):
    esquema_notificaciones(con)
    ahora=int(reloj().timestamp()) if instante is None else int(instante)
    con.execute("""UPDATE centro_notificaciones SET archivada_utc=?,motivo_archivo='Archivada manualmente',leida_utc=COALESCE(leida_utc,?)
        WHERE clave=? AND archivada_utc IS NULL AND cerrada_utc IS NULL""",(ahora,ahora,clave))


def bandeja(*, historial=False, filtro=None, clave_leida=None, leer_todas=False, clave_archivada=None, incluir_eventos=False):
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        aviso=actualizar_bandeja(con)
        if leer_todas or clave_leida is not None:
            leer(con,None if leer_todas else clave_leida)
        if clave_archivada is not None:
            archivar(con,clave_archivada)
        activas='n.cerrada_utc IS NULL AND n.archivada_utc IS NULL'
        filtros={'activas':activas,'no-leidas':activas+' AND n.leida_utc IS NULL','leidas':activas+' AND n.leida_utc IS NOT NULL',
            'historial':'(n.cerrada_utc IS NOT NULL OR n.archivada_utc IS NOT NULL)'}
        where=filtros.get(filtro, filtros['historial' if historial else 'activas'])
        total=con.execute('SELECT COUNT(*) FROM centro_notificaciones n WHERE '+filtros['no-leidas']).fetchone()[0]
        base='''SELECT n.*,c.nombre_completo,c.comuna FROM centro_notificaciones n
            LEFT JOIN clientes c ON c.id_cliente=n.cid WHERE '''
        orden=' ORDER BY n.creada_utc DESC,n.rowid DESC'
        rows=[dict(r) for r in con.execute(base+where+orden)]
        for r in rows:
            if r['categoria']=='tecnica' and r['cerrada_utc'] is None:
                r['casos']=[a[0] for a in con.execute("""SELECT a.id_alerta FROM alertas a LEFT JOIN gestion_alertas g USING(id_alerta)
                    WHERE a.id_cliente=? AND a.estado='Activa' AND COALESCE(g.gestion,'Pendiente') NOT IN ('Atendida','Descartada') ORDER BY a.id_alerta""",(r['cid'],))]
        if incluir_eventos:
            eventos=[{k:r[k] for k in ('clave','categoria','titulo','detalle','nombre_completo','cid','creada_utc','leida_utc')}
                     for r in con.execute(base+activas+orden)]
            return total,rows,aviso,eventos
        return total,rows,aviso


def actualizar_en_servidor():
    """Mantiene la bandeja incluso cuando el navegador está cerrado."""
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        actualizar_bandeja(con)
