"""Calendario nacional de Chile, sin red. Actualizar antes de cada año nuevo.
2026: https://www.gob.cl/noticias/feriados-2026-revisa-cuantos-habra-y-cuales-son-irrenunciables/
2027: https://www.24horas.cl/24horas/site/artic/20261118/pagspar/20261118083102_general_escroll.html
No incluye feriados regionales ajenos a la cartera ni futuros feriados extraordinarios.
"""
from datetime import date

FIJOS = {
    (1, 1): 'Año Nuevo', (5, 1): 'Día del Trabajo',
    (5, 21): 'Glorias Navales', (7, 16): 'Virgen del Carmen',
    (8, 15): 'Asunción de la Virgen', (9, 18): 'Independencia Nacional',
    (9, 19): 'Glorias del Ejército', (11, 1): 'Todos los Santos',
    (12, 8): 'Inmaculada Concepción', (12, 25): 'Navidad',
}
VARIABLES = {
    2026: {(4, 3): 'Viernes Santo', (4, 4): 'Sábado Santo',
           (6, 21): 'Día Nacional de los Pueblos Indígenas',
           (6, 29): 'San Pedro y San Pablo', (10, 12): 'Encuentro de Dos Mundos',
           (10, 31): 'Día de las Iglesias Evangélicas y Protestantes'},
    2027: {(3, 26): 'Viernes Santo', (3, 27): 'Sábado Santo',
           (6, 21): 'Día Nacional de los Pueblos Indígenas',
           (6, 28): 'San Pedro y San Pablo', (9, 17): 'Feriado adicional de Fiestas Patrias',
           (10, 11): 'Encuentro de Dos Mundos',
           (10, 31): 'Día de las Iglesias Evangélicas y Protestantes'},
}


def feriados_anio(anio):
    if anio not in VARIABLES:
        return {}
    return {date(anio, m, d): nombre for (m, d), nombre in {**FIJOS, **VARIABLES[anio]}.items()}


def nombre_feriado(d):
    return feriados_anio(d.year).get(d)


def esquema_feriados(con):
    con.execute('CREATE TABLE IF NOT EXISTS jornada_feriados_habilitados (fecha TEXT NOT NULL, jornada TEXT NOT NULL, PRIMARY KEY(fecha,jornada))')


def excepcion_feriado(con, d, jornada):
    esquema_feriados(con)
    return bool(con.execute('SELECT 1 FROM jornada_feriados_habilitados WHERE fecha=? AND jornada=?', (str(d), jornada)).fetchone())


def restriccion_feriado(con, d, jornada, fecha_operativa):
    if d >= fecha_operativa and d.year not in VARIABLES:
        return 'Calendario de feriados pendiente de actualizar para este año.'
    nombre = nombre_feriado(d)
    if nombre and not excepcion_feriado(con, d, jornada):
        return f'Feriado nacional: {nombre}.'
    return None
