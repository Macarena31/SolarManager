"""Continuidad de trabajo: referencias de sesión y lectura de gestiones vigentes.
No escribe solicitudes, agenda, alertas ni bitácora."""
from services.tiempo_agenda import estado_visita, ahora
from services.fechas import fecha_visible
from services.nomenclatura_jornadas import jornada_visible

TABS = {'propiedad':'Cliente y propiedad', 'tecnica':'Ficha técnica',
        'monitoreo':'Monitoreo', 'mantenciones':'Mantenciones',
        'contactos':'Contactos', 'bitacora':'Bitácora', 'alertas':'Alertas', 'visitas':'Visitas'}
LIMITE_RECIENTES = 8

def historial_vacio():
    return {'recientes': [], 'referencias': [], 'visitas_recientes': [], 'gestiones_recientes': []}


def _ids_recientes(sesion, campo, kind):
    ids = sesion.get(campo)
    if not isinstance(ids, list):
        ids = [r['key'] for r in sesion.get('referencias', [])
               if isinstance(r, dict) and r.get('kind') == kind and isinstance(r.get('key'), str)]
    return list(dict.fromkeys(v for v in ids if isinstance(v, str) and v))[:LIMITE_RECIENTES]


def estado_sesion(anterior, contexto, ids, tabs):
    """Solo conserva IDs y pestañas; no datos de contacto ni campos de formularios."""
    anterior = anterior if isinstance(anterior, dict) else {}
    recientes = [r for r in anterior.get('recientes', []) if isinstance(r, dict)
                 and isinstance(r.get('cid'), str) and r.get('tab') in TABS][:LIMITE_RECIENTES]
    referencias = anterior.get('referencias', [])
    if not isinstance(referencias, list):
        referencias = []
    referencias = [r for r in referencias if isinstance(r, dict) and r.get('kind') in ('respuesta-jornada','visita-detalle') and isinstance(r.get('key'), str)][:8]
    # Recupera también las visitas que ya estaban registradas en sesiones anteriores.
    visitas = anterior.get('visitas_recientes')
    if not isinstance(visitas, list):
        visitas = [r['key'] for r in referencias if r['kind'] == 'visita-detalle']
    visitas = list(dict.fromkeys(v for v in visitas if isinstance(v, str) and v))[:LIMITE_RECIENTES]
    gestiones = _ids_recientes(anterior, 'gestiones_recientes', 'respuesta-jornada')
    continuar = None
    contexto = contexto or {}
    kind = contexto.get('kind')
    key = str(contexto.get('key') or '').split('|')[0]
    if kind == 'client' and key:
        tab = next((tab for ident, tab in zip(ids or [], tabs or [])
                    if ident.get('cid') == key and tab in TABS), None)
        # No registrar una pestaña de una ficha que todavía no ha sido montada.
        if tab:
            recientes = [{'cid': key, 'tab': tab}] + [r for r in recientes if r['cid'] != key]
    elif kind in ('respuesta-jornada', 'resultado-solicitud', 'visita-detalle') and key:
        continuar = {'kind':'visita-detalle' if kind == 'visita-detalle' else 'respuesta-jornada', 'key':key}
    elif kind == 'maintenance':
        parts = str(contexto.get('key') or '').split('|')
        if len(parts) > 1 and parts[1].startswith('VIS'):
            continuar = {'kind':'visita-detalle', 'key':parts[1]}
    if continuar:
        referencias = [continuar] + [r for r in referencias if r != continuar]
        if continuar['kind'] == 'visita-detalle':
            vid = continuar['key']
            visitas = [vid] + [v for v in visitas if v != vid]
        else:
            sid = continuar['key']
            gestiones = [sid] + [v for v in gestiones if v != sid]
    return {'recientes':recientes[:LIMITE_RECIENTES], 'referencias':referencias[:8],
            'visitas_recientes':visitas[:LIMITE_RECIENTES], 'gestiones_recientes':gestiones[:LIMITE_RECIENTES]}


def consulta(con, sesion, *, momento=None):
    """No reserva capacidad ni decide estados: reutiliza las reglas de Agenda."""
    sesion = sesion if isinstance(sesion, dict) else {}
    clientes = {str(r['id_cliente']):dict(r) for r in con.execute(
        'SELECT id_cliente,nombre_completo,comuna,estado_cliente FROM clientes')}
    recientes = []
    for r in sesion.get('recientes', [])[:LIMITE_RECIENTES]:
        c = clientes.get(r.get('cid'))
        if c and r.get('tab') in TABS:
            recientes.append({**r, 'nombre':c['nombre_completo'], 'comuna':c['comuna'],
                              'archivada':c['estado_cliente']=='Inactivo'})
    t = momento or ahora()
    # El historial de consulta es independiente de si la visita requiere una acción.
    ids_visitas = sesion.get('visitas_recientes')
    if not isinstance(ids_visitas, list):
        ids_visitas = [r['key'] for r in sesion.get('referencias', [])
                       if isinstance(r, dict) and r.get('kind') == 'visita-detalle' and isinstance(r.get('key'), str)]
    for vid in list(dict.fromkeys(v for v in ids_visitas if isinstance(v, str) and v))[:LIMITE_RECIENTES]:
        v = con.execute('SELECT * FROM agenda WHERE id_visita=?', (vid,)).fetchone()
        c = clientes.get(str(v['id_cliente'])) if v else None
        if c:
            recientes.append({'kind':'visita-detalle', 'key':vid,
                'nombre':c['nombre_completo'], 'comuna':c['comuna'],
                'detalle':fecha_visible(v['fecha']), 'estado':estado_visita(con,v,momento=t)})
    pendientes = []
    for v in con.execute("SELECT * FROM agenda WHERE estado IN ('Confirmada','Agendada') ORDER BY fecha,hora,id_visita").fetchall():
        c = clientes.get(str(v['id_cliente']))
        if not c or c['estado_cliente']=='Inactivo':
            continue
        if estado_visita(con,v,momento=t) == 'Pendiente de registrar resultado':
            pendientes.append({'kind':'visita-detalle','key':str(v['id_visita']),
                'nombre':c['nombre_completo'],'detalle':fecha_visible(v['fecha']),
                'estado':'Resultado por registrar','accion':'Ver visita'})
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='jornada_solicitudes'").fetchone():
        for sid in _ids_recientes(sesion, 'gestiones_recientes', 'respuesta-jornada'):
            s = con.execute('SELECT * FROM jornada_solicitudes WHERE id=?', (sid,)).fetchone()
            c = clientes.get(str(s['cid'])) if s else None
            if c:
                detalle = 'Gestión remota' if s['jornada']=='Remota' else fecha_visible(s['fecha'])+' · '+jornada_visible(s['jornada'])
                recientes.append({'kind':'respuesta-jornada' if s['estado']=='Pendiente' else 'resultado-solicitud',
                    'key':sid,'nombre':c['nombre_completo'],'comuna':c['comuna'],
                    'detalle':detalle,'estado':s['estado']})
        for s in con.execute("SELECT * FROM jornada_solicitudes WHERE estado='Pendiente' ORDER BY id DESC"):
            c = clientes.get(str(s['cid']))
            if not c or c['estado_cliente']=='Inactivo':
                continue
            detalle = 'Gestión remota' if s['jornada']=='Remota' else fecha_visible(s['fecha'])+' · '+jornada_visible(s['jornada'])
            pendientes.append({'kind':'respuesta-jornada','key':str(s['id']),
                'nombre':c['nombre_completo'],'detalle':detalle,
                'estado':'Solicitud pendiente','accion':'Ver gestión'})
    por_id = {(r['kind'],r['key']):r for r in pendientes}
    continuar = next((por_id[(ref['kind'],ref['key'])] for ref in sesion.get('referencias', [])
                     if (ref.get('kind'),ref.get('key')) in por_id), None)
    return recientes, [r for r in pendientes if r != continuar], continuar
