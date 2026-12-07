"""Estado temporal de agenda. No altera los compromisos ni los resultados."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
from services.fechas import hoy, modo_reloj, to_date

ZONA = ZoneInfo('America/Santiago')


def ahora():
    if modo_reloj() == 'real':
        return datetime.now(ZONA)
    # El modo antiguo solo configura fecha; no pretende simular una hora real.
    return datetime.combine(hoy(), time.min, ZONA)


def instante(fecha, hora):
    return datetime.combine(to_date(fecha), time.fromisoformat(str(hora)[:5]), ZONA)


def estado_jornada(fecha, inicio, fin, habilitada=True, *, momento=None):
    t = momento or ahora()
    if not habilitada:
        return 'Bloqueada'
    if t >= instante(fecha, fin):
        return 'Finalizada'
    if t >= instante(fecha, inicio):
        return 'En curso'
    return 'Próxima'


def limites_visita(con, v):
    from services.capacidad_jornadas import esquema, horario_visita
    esquema(con)
    r = con.execute('SELECT jornada FROM jornada_visitas WHERE vid=?', (v['id_visita'],)).fetchone()
    if r:
        ini, fin = horario_visita(con, v['id_visita'], v['fecha'], r[0])
        return instante(v['fecha'], ini), instante(v['fecha'], fin)
    inicio = instante(v['fecha'], v['hora'])
    return inicio, inicio + timedelta(minutes=int(v['duracion_min']))


def estado_visita(con, v, *, momento=None):
    if v['estado'] not in ('Confirmada', 'Agendada'):
        return v['estado']
    _, fin = limites_visita(con, v)
    return 'Pendiente de registrar resultado' if (momento or ahora()) >= fin else v['estado']


def permite_registrar(con, v, *, momento=None):
    if v['estado'] not in ('Confirmada', 'Agendada'):
        return False
    if modo_reloj() != 'real' and momento is None:
        return to_date(v['fecha']) <= hoy()
    inicio, _ = limites_visita(con, v)
    return (momento or ahora()) >= inicio
