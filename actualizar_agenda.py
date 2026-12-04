from pathlib import Path
import ast
root=Path(__file__).resolve().parent
p=root/'solarmanager.py'; m=root/'components/modales.py'; c=root/'components/calendario.py'
s=p.read_text(encoding='utf-8'); t=m.read_text(encoding='utf-8'); u=c.read_text(encoding='utf-8')
def replace_once(s,a,b):
    if a not in s: raise ValueError('No se encontró: '+a)
    return s.replace(a,b,1)
def function(s,name,new):
    node=next(n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name==name)
    lines=s.splitlines(keepends=True); return ''.join(lines[:node.lineno-1])+new+'\n\n'+''.join(lines[node.end_lineno:])
if 'from components.agenda_jornadas import' in s: raise SystemExit('La actualización ya está integrada.')
s=replace_once(s,'def page_agenda(section="cal"):', 'from components.agenda_jornadas import solicitudes, disponibilidad, accion_jornada\nfrom services.capacidad_jornadas import etiqueta_visita\n\ndef page_agenda(section="cal"):')
s=function(s,'page_agenda','''def page_agenda(section="cal"):
    return [title("Agenda", "Coordina ventanas de atención y capacidad de trabajo."), dcc.Tabs(value="cal" if section == "confirmed" else section, children=[
        dcc.Tab(label="Calendario", value="cal", children=page_calendar()),
        dcc.Tab(label="Solicitudes", value="contacts", children=solicitudes()),
        dcc.Tab(label="Disponibilidad", value="availability", children=disponibilidad()),
    ])]''')
s=replace_once(s,'            if kind == "add":','            if kind in ("crear-jornada", "resolver-jornada", "guardar-jornada", "guardar-bloqueo"):\n                newcontext, message = accion_jornada(con, kind, key, f)\n            elif kind == "add":')
s=s.replace('"Hora", "Cliente"','"Ventana / hora anterior", "Cliente"').replace('r.hora,\n         link_cliente','etiqueta_visita(r.id_visita, r.hora),\n         link_cliente').replace('[r.hora, link_cliente','[etiqueta_visita(r.id_visita, r.hora), link_cliente').replace('f"{r.hora} · "','f"{etiqueta_visita(r.id_visita, r.hora)} · "')
t=replace_once(t,'def render_modal_content(context):','from components.agenda_jornadas import modal_jornada\n\ndef render_modal_content(context):\n    if context:\n        resultado = modal_jornada(context)\n        if resultado is not None:\n            return resultado')
u=replace_once(u,'def day_rows(d):','from services.capacidad_jornadas import etiqueta_visita\n\ndef day_rows(d):').replace('                r.hora,','                etiqueta_visita(r.id_visita, r.hora),').replace('["Hora", "Duración"','["Ventana / hora anterior", "Duración"')
t=t.replace('from components.agenda_jornadas import modal_jornada','from components.agenda_jornadas import modal_jornada\nfrom services.capacidad_jornadas import etiqueta_visita').replace('[x.fecha, x.hora, x.estado, x.motivo]','[x.fecha, etiqueta_visita(x.id_visita, x.hora), x.estado, x.motivo]').replace('["Fecha", "Hora", "Estado", "Motivo"]','["Fecha", "Ventana / hora anterior", "Estado", "Motivo"]')
r=root/'components/recomendaciones.py'
v=r.read_text(encoding='utf-8')
v='from services.capacidad_jornadas import etiqueta_visita\n'+v if not v.startswith('from __future__') else v
v=v.replace('{v.fecha} · {v.hora} · {v.motivo}', '{v.fecha} · {etiqueta_visita(v.id_visita, v.hora)} · {v.motivo}')
for path,content in [(p,s),(m,t),(c,u),(r,v)]: ast.parse(content)
for path,content in [(p,s),(m,t),(c,u),(r,v)]:
    backup=path.with_suffix('.py.antes_jornadas.bak'); backup.write_bytes(path.read_bytes()); path.write_text(content,encoding='utf-8')
print('Agenda integrada. Se guardaron respaldos .antes_jornadas.bak.')
