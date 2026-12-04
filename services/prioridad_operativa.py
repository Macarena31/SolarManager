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
    return dict(pendientes=pendientes, visitas=detalles, cubiertos=cubiertos, todos=aids,
                estado=('Pendiente de registrar resultado' if aids <= cubiertos and por_registrar else 'Intervención programada' if aids <= cubiertos else 'Solicitud pendiente' if pendientes else 'Visita existente: revisar alcance' if detalles else 'En seguimiento energético' if g.gestion.eq('En seguimiento').all() else 'Por gestionar'))
