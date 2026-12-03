"""Reglas explicables y exploración retrospectiva, sin usar causas simuladas."""
import pandas as pd
from config import FIN
from database import read
from services.alertas import alert_view
from services.clientes import cartera

ACCIONES = {
    'Bajo rendimiento': 'Revisar la evolución y evaluar una inspección o mantención anticipada.',
    'Interrupción de generación': 'Contactar al cliente y priorizar una revisión técnica.',
    'Sin comunicación': 'Verificar conectividad antes de decidir una visita.',
    'Mantención vencida': 'Contactar para coordinar la mantención preventiva.',
    'Mantención próxima': 'Consultar disponibilidad y preparar la mantención preventiva.',
}
GESTIONES = ['Pendiente', 'En revisión', 'Aprobada', 'En seguimiento', 'Descartada', 'Atendida']

def recomendacion(tipo):
    return ACCIONES.get(tipo, 'Revisar la evidencia y decidir una acción técnica.')

def casos(criterio='tecnico', gestion='abiertas'):
    a = alert_view()
    a = a[a.estado.eq('Activa')].copy()
    if gestion == 'abiertas':
        a = a[~a.gestion.isin(['Descartada', 'Atendida'])]
    elif gestion != 'todas':
        a = a[a.gestion.eq(gestion)]
    c = cartera(include_loss=False)
    a = a.merge(c[['id_cliente','dias_para_mantencion','calle','numero_sintetico','estado_cliente']], on='id_cliente', how='left')
    a = a[~a.estado_cliente.eq('Inactivo')].copy()
    m = read('monitoreo')
    m = m[m.fecha.astype(str).str[:10].between(str(FIN-pd.Timedelta(days=6)),str(FIN)) & m.energia_observada_kwh.notna()].copy()
    m['deficit'] = (m.energia_esperada_kwh-m.energia_observada_kwh).clip(lower=0)
    a['deficit_7d'] = a.id_instalacion.map(m.groupby('id_instalacion').deficit.sum())
    a['dias_validos'] = a.id_instalacion.map(m.groupby('id_instalacion').size()).fillna(0).astype(int)
    a['recomendacion'] = a.tipo_alerta.map(recomendacion)
    a['vencimiento'] = a.dias_para_mantencion.where(a.origen.eq('Mantenimiento preventivo'))
    cols = {'tecnico':['orden','deficit_7d','fecha_deteccion'], 'energia':['deficit_7d','orden','fecha_deteccion'], 'preventivo':['vencimiento','orden','fecha_deteccion']}
    asc = {'tecnico':[True,False,True], 'energia':[False,True,True], 'preventivo':[True,True,True]}
    criterio = criterio if criterio in cols else 'tecnico'
    return a.sort_values(cols[criterio],ascending=asc[criterio],na_position='last')

def detectar(m, perdida=15, dias=3):
    """Episodios retrospectivos. No anticipa detección; no une días discontinuos."""
    if not 0 < float(perdida) < 100 or not 1 <= int(dias) <= 30:
        raise ValueError('Parámetros de detección inválidos.')
    m = m.copy()
    m['fecha'] = pd.to_datetime(m.fecha).dt.normalize()
    m = m.sort_values(['id_instalacion','fecha'])
    records=[]
    for iid,g in m.groupby('id_instalacion'):
        e,o=g.energia_esperada_kwh,g.energia_observada_kwh
        masks=[('Interrupción de generación',e.ge(1)&o.eq(0),1),('Sin comunicación',o.isna(),2),('Bajo rendimiento',e.ge(1)&o.gt(0)&o.lt(e*(1-float(perdida)/100)),int(dias))]
        for tipo,mask,n in masks:
            dates=g.loc[mask,'fecha']
            for _,run in dates.groupby(dates.diff().ne(pd.Timedelta(days=1)).cumsum()):
                if len(run)>=n:
                    records.append(dict(id_instalacion=iid,tipo_alerta=tipo,inicio=run.iloc[0],deteccion=run.iloc[n-1],fin=run.iloc[-1],dias=len(run)))
    return pd.DataFrame(records,columns=['id_instalacion','tipo_alerta','inicio','deteccion','fin','dias'])


def guardar_decision(con, aid, status, note=''):
    from database import event
    from services.fechas import hoy
    a=con.execute('SELECT * FROM alertas WHERE id_alerta=?',(aid,)).fetchone()
    if not a or status not in GESTIONES:
        raise ValueError('Selecciona una decisión válida.')
    note=str(note or '').strip()
    if status=='Descartada' and not note:
        raise ValueError('Justifica por qué descartas la recomendación.')
    con.execute('INSERT INTO gestion_alertas VALUES (?,?,?,?) ON CONFLICT(id_alerta) DO UPDATE SET gestion=excluded.gestion,fecha=excluded.fecha,nota=excluded.nota',(aid,status,str(hoy()),note))
    event(con,a['id_cliente'],a['id_instalacion'],hoy(),'Gestión de alerta',a['tipo_alerta'],f'{status}. {note}',aid)
    return a['id_cliente']
