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


def casos_operativos(orden='tecnico', estado='abiertas'):
    # Los datos y prioridades del detector se conservan. La cola de trabajo
    # usa categorías de acción, no una nueva clasificación de fallas.
    if estado == 'pendientes':
        # Compatibilidad con rechazos anteriores que quedaron como En seguimiento.
        a = casos(orden, 'abiertas')
        legacy = a.gestion.eq('En seguimiento') & a.nota.fillna('').str.startswith(('Rechazada.', 'Postergada.'))
        return a[a.gestion.isin(['Pendiente', 'En revisión']) | legacy]
    return casos(orden, estado)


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
    return ag, solicitudes, links


def situacion(g, contexto):
    ag, solicitudes, links = contexto
    cid = g.iloc[0].id_cliente
    aids = set(g.id_alerta.astype(str))
    pendientes = [s for s in solicitudes if s['cid']==cid and s['estado']=='Pendiente']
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
    elif detalles:
        estado = 'Visita existente: revisar alcance'
    elif ultima:
        estado = 'Propuesta rechazada' if ultima['estado'] == 'Rechazada' else 'Propuesta postergada'
    elif g.gestion.eq('En seguimiento').all():
        estado = 'En seguimiento energético'
    else:
        estado = 'Por gestionar'
    if ultima and not pendientes and not aids <= cubiertos:
        canal = 'Respuesta por Gmail' if ultima.get('respuesta_gmail') == ultima['estado'] else 'Canal de propuesta: ' + ultima['canal']
        antecedente = canal + ' · pendiente de acordar nueva fecha.'
    return dict(pendientes=pendientes, visitas=detalles, cubiertos=cubiertos, todos=aids,
                estado=estado, antecedente=antecedente, reintentos=reintentos, ultima=ultima)
