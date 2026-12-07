"""Orden de trabajo explícito, independiente del detector de anomalías."""
from database import connection, read
from services.fechas import hoy
from services.gestion_recomendaciones import casos
from services.capacidad_jornadas import etiqueta_visita
import pandas as pd


def clase_atencion(tipos):
    tipos = set(tipos)
    if 'Interrupción de generación' in tipos:
        return 0, 'Interrupción', 'Priorizar revisión técnica: generación nula registrada.'
    if 'Bajo rendimiento' in tipos:
        return 1, 'Pérdida comprobada', 'Evaluar intervención según déficit y persistencia.'
    if 'Sin comunicación' in tipos:
        return 2, 'Verificación remota', 'Contactar pronto: falta de datos, no prueba de generación nula.'
    if 'Mantención vencida' in tipos:
        return 3, 'Preventiva vencida', 'Coordinar mantenimiento preventivo.'
    return 4, 'Preventiva próxima', 'Preparar mantenimiento preventivo.'


def casos_operativos(orden='tecnico', estado='abiertas', contexto=None):
    # Los datos y prioridades del detector se conservan. La cola de trabajo
    # usa categorías de acción, no una nueva clasificación de fallas.
    if estado in ('cola-pendientes', 'cola-agendados', 'cola-seguimiento', 'cola-historial'):
        # Una alerta puede dejar de estar vigente antes de completar el seguimiento.
        # Incorporar ambos conjuntos y clasificar sin modificar estado ni gestión.
        a = pd.concat([casos(orden, 'abiertas'), casos(orden, 'historial_operativo')], ignore_index=True).drop_duplicates('id_alerta')
        cols = {'tecnico': ['orden', 'deficit_7d', 'fecha_deteccion'], 'energia': ['deficit_7d', 'orden', 'fecha_deteccion'], 'preventivo': ['vencimiento', 'orden', 'fecha_deteccion']}
        keys = cols.get(orden, cols['tecnico'])
        a = a.sort_values(keys, ascending=[False, True, True] if orden=='energia' else [True, False, True] if orden=='tecnico' else [True, True, True], na_position='last')
        if a.empty:
            return a
        contexto = contexto if contexto is not None else contexto_operativo()
        seleccion = [i for i, r in a.iterrows() if categoria_operativa(r, contexto) == estado]
        return a.loc[seleccion]
    if estado == 'pendientes':
        # Compatibilidad con rechazos anteriores que quedaron como En seguimiento.
        a = casos(orden, 'abiertas')
        legacy = a.gestion.eq('En seguimiento') & a.nota.fillna('').str.startswith(('Rechazada.', 'Postergada.'))
        return a[a.gestion.isin(['Pendiente', 'En revisión']) | legacy]
    return casos(orden, estado)



ESTADOS_ACTIVOS = ('cola-pendientes', 'cola-agendados', 'cola-seguimiento')


def alertas_activas_clasificadas(orden='tecnico', contexto=None):
    """Una fila por alerta abierta; misma fuente para Inicio y sus destinos."""
    contexto = contexto if contexto is not None else contexto_operativo()
    a = casos(orden, 'abiertas').drop_duplicates('id_alerta').copy()
    a['cola_operativa'] = [categoria_operativa(r, contexto) for _, r in a.iterrows()]
    return a[a.cola_operativa.isin(ESTADOS_ACTIVOS)]


def destino_recomendaciones(key):
    """Clave de retorno sin alterar el identificador de caso (separado por |)."""
    partes = str(key or 'todas').split('~')
    categoria = partes[0]
    estado = partes[1] if len(partes) > 1 else 'cola-pendientes'
    if estado not in (*ESTADOS_ACTIVOS, 'cola-activos', 'cola-historial'):
        estado = 'cola-pendientes'
    return {'filter': categoria, 'rec_status': estado,
            'rec_active_only': len(partes) > 2 and partes[2] == 'activos'}

def ordenar_grupos(grupos, criterio):
    if criterio != 'tecnico':
        return grupos  # casos() ya ordena por déficit o vencimiento.
    def clave(t):
        iid, g, *_ = t
        rango = clase_atencion(g.tipo_alerta)[0]
        deficit = g.iloc[0].deficit_7d
        return (rango, -float(deficit) if pd.notna(deficit) else float('inf'), str(g.fecha_inicio.min()), iid)
    return sorted(grupos, key=clave)


def contexto_operativo():
    """Lectura por lote, sin inferir cobertura a partir del nombre del cliente."""
    ag = read('agenda')
    ag = ag[ag.estado.isin(['Confirmada','Agendada'])].copy()
    from services.tiempo_agenda import estado_visita
    with connection() as con:
        ag['estado_temporal']=[estado_visita(con,r) for r in ag.to_dict('records')]
    with connection() as con:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        solicitudes = [dict(r) for r in con.execute('SELECT * FROM jornada_solicitudes ORDER BY id DESC')] if 'jornada_solicitudes' in tables else []
        links = {}
        if 'solicitud_casos' in tables:
            for sid, aid in con.execute('SELECT sid,aid FROM solicitud_casos'):
                links.setdefault(sid, set()).add(aid)
        por_id = {s['id']: s for s in solicitudes}
        if 'gmail_envios' in tables:
            for sid, in con.execute("SELECT DISTINCT sid FROM gmail_envios WHERE estado='Enviado'"):
                if sid in por_id:
                    por_id[sid]['enviado'] = True
        if 'comunicaciones_envio' in tables:
            for sid, in con.execute('SELECT DISTINCT sid FROM comunicaciones_envio'):
                if sid in por_id:
                    por_id[sid]['enviado'] = True
        if {'gmail_respuestas', 'gmail_envios'} <= tables:
            for sid, resultado in con.execute("SELECT e.sid,r.resultado FROM gmail_respuestas r JOIN gmail_envios e ON e.token=r.token WHERE e.estado='Enviado' AND r.resultado != 'Requiere revisión' ORDER BY r.recibida_utc DESC, r.rowid DESC"):
                if sid in por_id:
                    por_id[sid].setdefault('respuesta_gmail', resultado)
        # Asociar únicamente efectos de una intervención a sus alertas explícitas.
        seguimiento = {}
        if {'recuperacion_simulada', 'detalle_intervenciones'} <= tables:
            import json
            from services.recuperacion_simulada import evidencia_recuperacion
            for e in con.execute("""SELECT DISTINCT r.iid,r.tipo,r.efecto_utc,r.mid,d.casos
                    FROM recuperacion_simulada r JOIN detalle_intervenciones d ON d.mid=r.mid
                    WHERE r.tipo IN ('Bajo rendimiento','Interrupción de generación','Sin comunicación')
                    ORDER BY r.efecto_utc DESC, r.mid DESC"""):
                try:
                    ids = json.loads(e['casos'])
                except (TypeError, ValueError):
                    continue
                if not isinstance(ids, list):
                    continue
                for aid in ids:
                    if aid in seguimiento:
                        continue
                    alerta = con.execute('SELECT id_instalacion,tipo_alerta FROM alertas WHERE id_alerta=?', (aid,)).fetchone()
                    if not alerta or alerta['id_instalacion'] != e['iid'] or alerta['tipo_alerta'] != e['tipo']:
                        continue
                    texto, dias = evidencia_recuperacion(con, e['iid'], e['efecto_utc'], e['tipo'])
                    seguimiento[aid] = {'texto': texto, 'dias': dias, 'mid': e['mid']}
        from services.recuperacion_simulada import seguimiento_remoto
        seguimiento.update(seguimiento_remoto(con))
    return ag, solicitudes, links, seguimiento


def situacion(g, contexto):
    ag, solicitudes, links = contexto[:3]
    cid = g.iloc[0].id_cliente
    aids = set(g.id_alerta.astype(str))
    pendientes = [s for s in solicitudes if s['cid']==cid and s['estado']=='Pendiente' and (aids & (links.get(s['id'], set()) | ({str(s['aid'])} if s['aid'] else set())))]
    visitas = ag[ag.id_cliente.eq(cid)].sort_values(['fecha','hora'])
    detalles = []
    cubiertos = set()
    por_registrar = set()
    for v in visitas.itertuples():
        cobertura = {str(v.id_alerta)} if pd.notna(v.id_alerta) else set()
        for s in solicitudes:
            if s['cid']==cid and s['estado']=='Aceptada' and s['visita']==v.id_visita:
                cobertura |= links.get(s['id'],set())
                if s['aid']: cobertura.add(s['aid'])
        # Las visitas vencidas no vinculadas no bloquean una nueva gestión.
        if v.estado_temporal=='Pendiente de registrar resultado' and not (cobertura & aids):
            continue
        cubiertos |= cobertura & aids
        if v.estado_temporal=='Pendiente de registrar resultado': por_registrar |= cobertura & aids
        detalles.append((v, cobertura & aids))
    # Solo considerar solicitudes vinculadas a estos casos, no a otro problema del cliente.
    activos = g[g.estado.eq('Activa') & ~g.gestion.isin(['Descartada', 'Atendida'])]
    ultimas = {}
    for s in solicitudes:  # orden descendente por id
        if s['cid'] != cid:
            continue
        vinculados = links.get(s['id'], set()) | ({str(s['aid'])} if s['aid'] else set())
        for aid in vinculados & aids:
            ultimas.setdefault(aid, s)
    reintentos = {}
    for x in activos.itertuples():
        s = ultimas.get(str(x.id_alerta))
        if not s or s['estado'] not in ('Rechazada', 'Postergada'):
            continue
        nota = str(getattr(x, 'nota', '') or '')
        # No confundir un rechazo histórico con seguimiento de una intervención posterior.
        if x.gestion in ('Pendiente', 'En revisión', 'En seguimiento') and nota.startswith(s['estado'] + '.'):
            reintentos[str(x.id_alerta)] = s
    ultima = max(reintentos.values(), key=lambda s: s['id'], default=None)
    antecedente = None
    if aids <= cubiertos:
        estado = 'Pendiente de registrar resultado' if por_registrar else 'Intervención programada'
    elif pendientes:
        p = pendientes[0]
        if p.get('respuesta_gmail') == 'Solicita contacto':
            estado = 'Cliente solicita contacto'
            antecedente = 'Respuesta por Gmail · requiere seguimiento de contacto.'
        elif p.get('enviado'):
            estado = 'Solicitud pendiente'
            antecedente = 'Propuesta enviada · pendiente de respuesta o gestión.'
        else:
            estado = 'Solicitud pendiente'
            antecedente = 'Propuesta preparada · envío no registrado.'
    elif ultima:
        estado = 'Propuesta rechazada' if ultima['estado'] == 'Rechazada' else 'Propuesta postergada'
    elif g.gestion.eq('En seguimiento').all() and not g.tipo_alerta.isin(['Mantención vencida','Mantención próxima']).any():
        estado = 'En seguimiento energético'
    elif detalles:
        estado = 'Visita existente: revisar alcance'
    else:
        estado = 'Por gestionar'
    seg = contexto[3] if len(contexto) > 3 else {}
    evidencias = [seg[str(r.id_alerta)] for r in g.itertuples() if r.gestion == 'En seguimiento' and str(r.id_alerta) in seg]
    if evidencias and not pendientes and not aids <= cubiertos and all(r.gestion == 'En seguimiento' for r in g.itertuples()):
        if any(e['dias'] < 3 or (e.get('remota') and e.get('cierre_utc') is None) for e in evidencias) or g.estado.eq('Activa').any():
            estado = 'En seguimiento energético'
            antecedente = ' · '.join(dict.fromkeys(f"{e['texto']} · {min(e['dias'],3)}/3 jornadas completas" for e in evidencias))
    if ultima and not pendientes and not aids <= cubiertos:
        canal = 'Respuesta por Gmail' if ultima.get('respuesta_gmail') == ultima['estado'] else 'Canal de propuesta: ' + ultima['canal']
        antecedente = canal + ' · pendiente de acordar nueva fecha.'
    seguimiento_solicitud = max((s for s in ultimas.values() if s['estado'] in ('Conectividad restablecida','Persiste el problema')),key=lambda s:s['id'],default=None)
    if estado == 'En seguimiento energético' and seguimiento_solicitud and not evidencias:
        antecedente = ('Cliente informa conectividad restablecida. ' if seguimiento_solicitud['estado']=='Conectividad restablecida' else 'El cliente informa que el problema persiste. ') + 'Comprobar telemetría y evaluar si requiere atención adicional.'
    return dict(pendientes=pendientes, visitas=detalles, cubiertos=cubiertos, todos=aids,
                estado=estado, antecedente=antecedente, reintentos=reintentos, ultima=ultima, seguimiento_solicitud=seguimiento_solicitud)


def categoria_operativa(r, contexto):
    """Clasifica un problema, no toda la instalación ni la decisión administrativa.

    Una visita pasada sin resultado sigue en Agendados; una solicitud pendiente
    no es una reserva. Una preventiva parcial sigue pendiente aunque se haya atendido.
    """
    if r.gestion in ('Descartada', 'Atendida') or r.get('estado_cliente') == 'Inactivo':
        return 'cola-historial'
    seg = (contexto[3] if len(contexto) > 3 else {}).get(str(r.id_alerta))
    if r.estado != 'Activa':
        return 'cola-seguimiento' if r.gestion == 'En seguimiento' and seg and (seg['dias'] < 3 or (seg.get('remota') and seg.get('cierre_utc') is None)) else 'cola-historial'
    op = situacion(pd.DataFrame([r]), contexto)
    if str(r.id_alerta) in op['cubiertos']:
        return 'cola-agendados'
    if op['estado'] == 'En seguimiento energético':
        return 'cola-seguimiento'
    return 'cola-pendientes'


def estado_historico(r, contexto=None):
    if r.get('estado_cliente') == 'Inactivo':
        return 'Ficha archivada'
    if r.gestion == 'Descartada':
        return 'Descartada por revisión'
    if r.estado != 'Activa':
        e = (contexto[3] if contexto is not None and len(contexto)>3 else {}).get(str(r.id_alerta))
        if e and e['dias'] >= 3 and (not e.get('remota') or e.get('cierre_utc') is not None):
            return 'Recuperación sostenida observada (sintética)'
        return 'No vigente · consultar evidencia de cierre'
    if r.gestion == 'Atendida':
        return 'Gestión atendida · alerta técnica aún activa'
    return str(r.estado)
