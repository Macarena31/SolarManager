from pathlib import Path
import ast

root = Path(__file__).resolve().parent
p = root / 'solarmanager.py'
m = root / 'components/agenda_jornadas.py'
s = p.read_text(encoding='utf-8')
t = m.read_text(encoding='utf-8')
if 'def etiquetas_bloqueos(' in t:
    raise SystemExit('La actualización ya está integrada.')

def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError('No se encontró una coincidencia única: ' + old)
    return source.replace(old, new, 1)

helper = '''
def etiquetas_bloqueos(d, bloqueos):
    jornadas = bloqueos.get(str(d), set())
    if not jornadas:
        return []
    texto = ('Día bloqueado' if jornadas == set(VENTANAS)
             else 'Bloqueado: ' + ' / '.join(j for j in VENTANAS if j in jornadas))
    return [html.Div(texto, className='day-blocked', title=texto)]


def mapa_bloqueos():
    with connection() as con:
        esquema(con)
        rows = con.execute('SELECT fecha, jornada FROM jornada_bloqueos').fetchall()
    result = {}
    for row in rows:
        result.setdefault(row['fecha'], set()).add(row['jornada'])
    return result


def cambiar_bloqueo(con, fecha, jornada, operacion):
    d = to_date(fecha)
    if d is None:
        raise ValueError('Selecciona una fecha.')
    jornadas = list(VENTANAS) if jornada == 'Día completo' else [jornada]
    if any(j not in VENTANAS for j in jornadas):
        raise ValueError('Jornada inválida.')
    if operacion == 'Bloquear':
        # Validar todas las jornadas antes de escribir cualquier bloqueo.
        for j in jornadas:
            if capacidad(con, d, j)['n']:
                raise ValueError(f'Hay visitas comprometidas en {j}. Reagéndalas primero.')
        con.executemany('INSERT OR IGNORE INTO jornada_bloqueos VALUES (?,?)',
                        [(str(d), j) for j in jornadas])
    elif operacion == 'Desbloquear':
        con.executemany('DELETE FROM jornada_bloqueos WHERE fecha=? AND jornada=?',
                        [(str(d), j) for j in jornadas])
    else:
        raise ValueError('Acción inválida.')

'''
t = replace_once(t, 'def solicitudes():', helper+'\ndef solicitudes():')
t = replace_once(t, "field('j-fecha','Fecha',str(hoy()),'date'),jf(),field('j-bloqueo'", "field('j-fecha','Fecha',str(hoy()),'date'),field('jornada','Jornada','Día completo',options=options(['Día completo', *VENTANAS]),searchable=False),field('j-bloqueo'")
start=t.index("    if kind=='guardar-bloqueo':")
end=t.index("    raise ValueError('Acción desconocida.')",start)
t=t[:start]+'''    if kind=='guardar-bloqueo':
        cambiar_bloqueo(con, f['j-fecha'], f['jornada'], f['j-bloqueo'])
        return None,'Bloqueo actualizado.'
'''+t[end:]
# Use same query in all calendar views, preserving local edits elsewhere.
s=replace_once(s, 'def calendar_content(mode, anchor):\n    d = to_date(anchor) or hoy()', 'def calendar_content(mode, anchor):\n    from components.agenda_jornadas import mapa_bloqueos, etiquetas_bloqueos\n    bloqueos = mapa_bloqueos()\n    d = to_date(anchor) or hoy()')
s=replace_once(s, '            html.H5(f"{d:%d/%m/%Y}"),\n            opener("day"', '            html.H5(f"{d:%d/%m/%Y}"),\n            *etiquetas_bloqueos(d, bloqueos),\n            opener("day"')
s=replace_once(s, '            if len(subset) > 3:\n', '            entries = etiquetas_bloqueos(day, bloqueos) + entries\n            if len(subset) > 3:\n')
# Mark a fully blocked cell as such, while keeping the day clickable.
s=replace_once(s, '                    + (" current-day" if day == hoy() else ""),', '                    + (" current-day" if day == hoy() else "")\n                    + (" fully-blocked" if bloqueos.get(str(day)) == {"Mañana", "Tarde"} else ""),')
for path, content in [(p,s),(m,t)]:
    ast.parse(content)
for path, content in [(p,s),(m,t)]:
    path.with_suffix('.py.antes_bloqueos.bak').write_bytes(path.read_bytes())
    path.write_text(content, encoding='utf-8')
css=root/'assets'/'bloqueos.css'
css.parent.mkdir(exist_ok=True)
css.write_text(''' .day-blocked {background:#f6e7e4;color:#923d32;border-left:3px solid #b65a4b;border-radius:4px;padding:5px 7px;margin:4px 0;font-size:.82rem;font-weight:600;overflow-wrap:anywhere;}
.day-cell.fully-blocked {background:#faf0ed;}
''',encoding='utf-8')
print('Bloqueos integrados. Reinicia Solar Manager.')
