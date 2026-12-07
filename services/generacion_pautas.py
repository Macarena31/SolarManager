"""Construcción de pauta por cliente, recomendación o visita, sin modificar SQLite."""
from services.capacidad_jornadas import etiqueta_visita
from database import connection, get_client
from services.conocimiento_tecnico import comprobaciones
from services.perfiles import direccion
from services.generacion_energetica import reloj
from services.fechas import fecha_visible


def pauta(cid, origen='vivo', referencia=''):
    with connection() as con:
        c = get_client(cid, con)
        iid = c['id_instalacion']
        row = con.execute('SELECT * FROM instalaciones WHERE id_instalacion=?', (iid,)).fetchone()
        if not row:
            raise ValueError('Instalación no encontrada.')
        i = dict(row)
        visita = None
        args = [cid]
        sql = 'SELECT a.* FROM alertas a LEFT JOIN gestion_alertas g USING(id_alerta) WHERE a.id_cliente=?'
        if origen == 'visita':
            v = con.execute('SELECT * FROM agenda WHERE id_visita=? AND id_cliente=?', (referencia,cid)).fetchone()
            if not v:
                raise ValueError('Visita no encontrada.')
            visita = dict(v)
            visita['ventana'] = etiqueta_visita(referencia,visita['hora'],visita['fecha'],con=con)
            ids = []
            if con.execute("SELECT 1 FROM sqlite_master WHERE name='solicitud_casos'").fetchone():
                ids = [r[0] for r in con.execute('SELECT DISTINCT sc.aid FROM solicitud_casos sc JOIN jornada_solicitudes s ON sc.sid=s.id WHERE s.visita=? AND s.estado="Aceptada"',(referencia,))]
            ids += [r[0] for r in con.execute("SELECT aid FROM jornada_solicitudes WHERE visita=? AND aid IS NOT NULL AND estado='Aceptada'",(referencia,))]
            if visita.get('id_alerta'): ids.append(visita['id_alerta'])
        elif origen == 'rec':
            ids = [x for x in referencia.split(',') if x]
            if not ids:
                raise ValueError('No hay recomendaciones seleccionadas.')
        elif origen == 'vivo':
            ids = None
        else:
            raise ValueError('Origen de pauta inválido.')
        if ids is None:
            sql += " AND a.estado='Activa' AND COALESCE(g.gestion,'Pendiente') NOT IN ('Descartada','Atendida')"
        elif ids:
            sql += ' AND a.id_alerta IN ('+','.join('?' for _ in ids)+')'
            args += ids
        else:
            sql += ' AND 1=0'
        alertas = [dict(r) for r in con.execute(sql+' ORDER BY a.fecha_deteccion DESC',args)]
        t = None
        if con.execute("SELECT 1 FROM sqlite_master WHERE name='telemetria_simulada'").fetchone():
            r = con.execute('SELECT * FROM telemetria_simulada WHERE id_instalacion=? ORDER BY instante_utc DESC LIMIT 1',(iid,)).fetchone()
            if r: t = dict(r)
    tipos = list(dict.fromkeys(a['tipo_alerta'] for a in alertas))
    # Una visita antigua sin vínculos conserva su motivo, no se le asignan alertas ajenas.
    if visita and not tipos:
        motivo = str(visita['motivo'])
        tipos = [x for x in ('Bajo rendimiento','Interrupción de generación','Sin comunicación','Mantención vencida','Mantención próxima') if x.lower() in motivo.lower()]
    # Una visita física siempre incluye seguridad, aunque su motivo sea conectividad.
    items, faltantes = comprobaciones(i.get('modelo_panel'),i.get('modelo_inversor'),tipos if not visita or tipos != ['Sin comunicación'] else [])
    instante_emision = reloj()
    return dict(cid=cid,iid=iid,cliente=c,instalacion=i,direccion=direccion(c.get('calle'),c.get('numero_sintetico'),c.get('comuna')),visita=visita,alertas=alertas,items=items,faltantes=faltantes,telemetria=t,fecha=fecha_visible(instante_emision)+' · '+instante_emision.strftime('%H:%M:%S'),origen=origen,referencia=referencia)
