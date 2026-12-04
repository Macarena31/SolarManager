from dash import html, dcc
import dash_bootstrap_components as dbc
from database import connection, get_client, read
from services.fechas import hoy, to_date
from services.capacidad_jornadas import esquema, capacidad, ventana, VENTANAS, duracion_cliente, solicitar, responder, minutes, jornada_hora
from components.comunes import field, options, opener, action, panel, table, empty, link_cliente
from datetime import timedelta
from services.gestion_comunicaciones import iniciar, resolver, es_remota, mensaje, casos_validos, enlace_contacto, registrar_envio, preparar_esquema, solicitud_pendiente, editar_solicitud, cancelar_solicitud, ampliar_visita

def jf(name='jornada',value='Mañana'):
    return field(name,'Jornada propuesta',value,options=[{'label':f'{j} · {a}–{b} (horario habitual)','value':j} for j,(a,b) in VENTANAS.items()],searchable=False)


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


def solicitudes():
    with connection() as con:
        esquema(con)
        rows=con.execute('SELECT s.*,c.nombre_completo FROM jornada_solicitudes s JOIN clientes c ON c.id_cliente=s.cid ORDER BY s.id DESC').fetchall()
    return panel([html.H5('Solicitudes registradas'),html.P('Las propuestas pendientes no reservan capacidad. Al aceptar se vuelve a verificar la jornada.'),table(['Cliente','Fecha / jornada','Motivo','Canal','Estado','Acción'],[[link_cliente(r['cid'],r['nombre_completo'],f"sol-{r['id']}"),('Sin visita · verificación remota' if r['jornada']=='Remota' else f"{r['fecha']} · {r['jornada']}"),r['motivo'],r['canal'],r['estado'],html.Div([opener('respuesta-jornada',r['id'],'Gestionar contacto'),opener('editar-solicitud',r['id'],'Editar',outline=True),opener('cancelar-solicitud',r['id'],'Cancelar','danger',outline=True)],className='d-flex flex-wrap gap-1') if r['estado']=='Pendiente' else '—'] for r in rows]) if rows else empty('No hay solicitudes nuevas. Inicia una gestión desde Recomendaciones.'),html.Hr(),html.Small('El historial anterior permanece en la ficha de cada cliente.')])

def disponibilidad():
    with connection() as con:
        esquema(con)
        rows=con.execute('SELECT * FROM jornada_config ORDER BY dia,jornada').fetchall()
        blocks=con.execute('SELECT * FROM jornada_bloqueos ORDER BY fecha,jornada').fetchall()
    return panel([html.H5('Disponibilidad habitual'),html.P('Por defecto: lunes a viernes, 08:30–13:00 y 14:00–18:30; máximo 3 visitas por jornada.'),opener('config-jornada','new','Configurar jornada'),html.Hr(),table(['Día (lunes=0)','Jornada','Horario','Habilitada','Máximo'],[[r['dia'],r['jornada'],f"{r['inicio']}–{r['fin']}",'Sí' if r['habilitada'] else 'No',r['max_visitas']] for r in rows]) if rows else html.P('Sin excepciones semanales.'),html.H5('Bloqueos de fechas'),opener('bloquear-jornada','new','Bloquear o desbloquear jornada'),table(['Fecha','Jornada'],[[r['fecha'],r['jornada']] for r in blocks]) if blocks else html.P('Sin bloqueos.')])

def modal_jornada(context):
    kind=context['kind']; parts=context['key'].split('|'); first=parts[0]
    if kind=='day':
        from components.calendario import detalle_jornada
        d=to_date(first)
        if d is None: raise ValueError('Fecha inválida.')
        return f'Agenda · {d:%d/%m/%Y}',detalle_jornada(d,'modal')
    if kind=='visita-detalle':
        from components.calendario import detalle_visita
        return detalle_visita(first)
    if kind=='cancel':
        from components.calendario import visitas_dia, texto_ventana
        with connection() as con:
            r=con.execute('SELECT fecha FROM agenda WHERE id_visita=?',(first,)).fetchone()
            if not r: raise ValueError('Visita no encontrada.')
            v=next(x for x in visitas_dia(con,to_date(r['fecha'])) if x['id_visita']==first)
            if v['estado'] not in ('Confirmada','Agendada'): raise ValueError('La visita ya no está pendiente.')
            horario=texto_ventana(con,v)
        return 'Cancelar visita',[html.H5(v['nombre_completo']),html.P(f"{first} · {to_date(v['fecha']):%d/%m/%Y} · {horario}"),html.P(v['motivo']),dbc.Alert('Confirma que la cancelación se ha comunicado al cliente. La visita permanece en el historial y se libera su capacidad; las anomalías no se cierran.',color='warning'),action('cancel',first,'Confirmar cancelación','danger')]
    if kind in ('editar-solicitud','cancelar-solicitud'):
        with connection() as con:
            r=solicitud_pendiente(con,int(first)); c=get_client(r['cid'],con)
            remote=es_remota(con,r['id'])
        head=[html.H5(c['nombre_completo']),html.P(f"Solicitud {first} · {r['motivo']}")]
        if kind=='cancelar-solicitud':
            return 'Cancelar solicitud',head+[html.P('Se conserva el historial. Una visita ya confirmada no se cancela por esta acción.'),field('j-nota','Motivo de cancelación',typ='textarea',rows=2),action('cancelar-solicitud',first,'Confirmar cancelación','danger')]
        fields=[] if remote else [field('j-fecha','Fecha propuesta de visita',r['fecha'],'date'),jf(value=r['jornada']),field('j-duracion','Duración estimada de intervención (min)',r['duracion'],'number',min=30,step=15),field('j-motivo','Motivo de visita (los casos vinculados se conservan)',r['motivo'],disabled=bool(r['aid']))]
        return 'Editar solicitud',head+fields+[field('j-canal','Canal de contacto',r['canal'],options=options(['Correo','Teléfono','WhatsApp']),searchable=False),html.P('Si cambias fecha, jornada o alcance, comunica la nueva propuesta antes de registrar su aceptación.'),action('editar-solicitud',first,'Guardar y continuar contacto','success')]
    if kind=='ampliar-visita':
        with connection() as con:
            preparar_esquema(con)
            v=con.execute('SELECT * FROM agenda WHERE id_visita=?',(first,)).fetchone()
            if not v: raise ValueError('Visita no encontrada.')
            c=get_client(v['id_cliente'],con)
            rr=casos_validos(con,v['id_cliente'],parts[1].split(','))
        return 'Ampliar alcance de visita',[html.H5(c['nombre_completo']),html.P(f"Visita {first} · {to_date(v['fecha']):%d/%m/%Y} · {jornada_hora(v['hora'])}"),html.P('Problemas a incorporar: '+ ' / '.join(r['tipo_alerta'] for r in rr)),field('j-duracion','Duración total estimada de la intervención (min)',v['duracion_min'],'number',min=30,step=15),field('j-canal','Canal de contacto','Correo',options=options(['Correo','Teléfono','WhatsApp']),searchable=False),html.P('Verifica si la duración total es suficiente. Se comprobará la capacidad de la jornada. La visita original permanece confirmada hasta que el cliente acepte la ampliación.'),action('ampliar-visita',context['key'],'Preparar ampliación y contactar','success')]
    if kind in ('schedule','contact','reschedule'):
        from components.comunes import client_options
        old=None; aid=None; aids=[]; remote=False; channel='Correo'; d=str(hoy()+timedelta(days=1)); j='Mañana'; motive='Visita técnica'
        if kind=='reschedule':
            with connection() as con:
                old=dict(con.execute('SELECT * FROM agenda WHERE id_visita=?',(first,)).fetchone()); cid=old['id_cliente']
            motive=old['motivo']; d=old['fecha']; j=jornada_hora(old['hora'])
        elif kind=='contact':
            cid=first; channel=parts[1] if len(parts)>1 else 'Correo'; aid=parts[2] if len(parts)>2 else None
            if aid:
                with connection() as con:
                    r=con.execute('SELECT tipo_alerta FROM alertas WHERE id_alerta=? AND id_cliente=?',(aid,cid)).fetchone()
                    if r: motive=r[0]
            else: motive='Coordinación de intervención'
            aids=parts[4].split(',') if len(parts)>4 and parts[4] else ([aid] if aid else [])
            if aids:
                with connection() as con:
                    rr=casos_validos(con,cid,aids)
                remote=any(x['tipo_alerta']=='Sin comunicación' for x in rr) and not any(x['tipo_alerta']=='Interrupción de generación' for x in rr)
                if remote: aids=[x['id_alerta'] for x in rr if x['tipo_alerta']=='Sin comunicación']
                else: motive=' / '.join(x['tipo_alerta'] for x in rr)
            if remote:
                with connection() as con:
                    preparar_esquema(con)
                    pending=con.execute("SELECT id FROM jornada_solicitudes WHERE cid=? AND estado='Pendiente'",(cid,)).fetchone()
                if pending:
                    return 'Solicitud existente',[html.P('Ya existe una solicitud pendiente.'),opener('respuesta-jornada',pending[0],'Continuar gestión','success')]
                return 'Verificación remota',[html.P('Se solicitará comprobar la conectividad. No se agendará una visita.'),field('j-cliente','Cliente',cid,options=client_options(),searchable=True,disabled=True),field('j-canal','Canal',channel,options=options(['WhatsApp','Correo','Teléfono']),searchable=False),action('crear-remota',','.join(aids),'Aprobar y preparar contacto','success')]
        else:
            cid=None if first=='day' else first; d=parts[1] if len(parts)>1 else d; j=parts[2] if len(parts)>2 and parts[2] in VENTANAS else 'Mañana'
        if cid:
            with connection() as con:
                preparar_esquema(con)
                pending=con.execute("SELECT id FROM jornada_solicitudes WHERE cid=? AND estado='Pendiente'",(cid,)).fetchone()
                estimate=duracion_cliente(get_client(cid,con))
            if pending:
                return 'Solicitud existente',[html.P('Este cliente ya tiene una solicitud pendiente. Continúa o modifica esa gestión.'),opener('respuesta-jornada',pending[0],'Gestionar solicitud','success'),opener('editar-solicitud',pending[0],'Editar solicitud',outline=True),opener('cancelar-solicitud',pending[0],'Cancelar solicitud','danger',outline=True)]
        else: estimate=None
        return 'Proponer ventana de atención',[field('j-cliente' ,'Cliente',cid,options=client_options(),searchable=True,disabled=bool(aids or old)),field('j-fecha','Fecha propuesta de visita',d,'date'),jf(value=j),field('j-duracion','Duración estimada de intervención (min)',old['duracion_min'] if old else estimate,'number',min=30,step=15),field('j-motivo','Motivo',motive),field('j-canal','Canal',channel,options=options(['WhatsApp','Correo','Teléfono']),searchable=False),html.P('Se comunicará una ventana, no una hora exacta. Guardar crea una solicitud pendiente; no envía mensajes reales ni reserva capacidad.'),action('crear-jornada',f"{','.join(aids)}|{first if old else ''}",'Guardar y continuar contacto','success')]
    if kind=='respuesta-jornada':
        with connection() as con:
            preparar_esquema(con); r=con.execute('SELECT * FROM jornada_solicitudes WHERE id=?',(first,)).fetchone()
            remote=es_remota(con,r['id']); text=mensaje(con,r)
        choices=['Sin respuesta','Conectividad restablecida','Persiste el problema'] if remote else ['Aceptada','Rechazada','Postergada','Sin respuesta']
        with connection() as con:
            c=get_client(r['cid'],con)
        canal=r['canal']
        destino=c.get('correo' if canal=='Correo' else 'telefono') or ''
        asunto='Solar Manager · '+r['motivo']
        controls=[]
        if canal in ('Correo','WhatsApp'):
            controls=[
                dcc.Store(id='com-canal',data=canal),
                field('com-destino','Correo del destinatario' if canal=='Correo' else 'Teléfono internacional',destino),
                html.Div(field('com-asunto','Asunto',asunto),style={} if canal=='Correo' else {'display':'none'}),
                field('com-mensaje','Mensaje',text,typ='textarea',rows=6),
                html.Div(id='com-aviso',className='small muted mb-2'),
                html.A('Abrir Gmail' if canal=='Correo' else 'Abrir WhatsApp',id='com-abrir',target='_blank',rel='noopener noreferrer',className='btn btn-outline-success mb-2',style={'display':'none'}),
                html.P('Edita los datos para una prueba con un compañero que haya aceptado participar. El destinatario de la ficha no cambia. Revisa y envía el borrador en el canal externo.',className='small muted'),
                action('registrar-envio',first,'Registrar que envié el mensaje','secondary'),
            ]
        else:
            controls=[html.P('Llama al cliente y registra directamente su respuesta.'),html.P('Teléfono de ficha: '+str(destino or 'Sin teléfono registrado'))]
        with connection() as con:
            sent=con.execute("SELECT name FROM sqlite_master WHERE name='comunicaciones_envio'").fetchone()
            count=con.execute('SELECT COUNT(*) FROM comunicaciones_envio WHERE sid=?',(r['id'],)).fetchone()[0] if sent else 0
            _,ini,fin,_=ventana(con,to_date(r['fecha']),r['jornada']) if not remote else (None,'','',None)
        header=[html.H5(c['nombre_completo']),html.P('Verificación remota' if remote else f"{to_date(r['fecha']):%d/%m/%Y} · {r['jornada']} ({ini}–{fin}) · {r['duracion']} min estimados"),html.P(f"{r['motivo']} · {canal} · {r['estado']}"),html.Small(f'Envíos registrados: {count}',className='muted') if canal!='Teléfono' else html.Div(),html.Div([opener('editar-solicitud',first,'Editar / cambiar canal',outline=True),opener('cancelar-solicitud',first,'Cancelar solicitud','danger',outline=True)],className='d-flex gap-2 mb-3')]
        return 'Gestionar comunicación',[*header,*controls,html.Hr(),field('j-respuesta','Respuesta recibida',None,options=options(choices),searchable=False),field('j-nota','Observación',typ='textarea',rows=2),action('resolver-jornada',first,'Guardar respuesta','success')]
    if kind=='resultado-solicitud':
        with connection() as con:
            r=con.execute('SELECT * FROM jornada_solicitudes WHERE id=?',(first,)).fetchone()
            if not r: raise ValueError('Solicitud no encontrada.')
            c=get_client(r['cid'],con)
        body=[html.H5(c['nombre_completo']),html.P(f"Solicitud {first} · {r['estado']}"),html.P(r['motivo'])]
        if r['estado']=='Aceptada' and r['visita']:
            body += [html.P(f"Visita {r['visita']} · {to_date(r['fecha']):%d/%m/%Y} · {r['jornada']}"),opener('day',r['fecha'],'Ver jornada confirmada','success'),opener('pauta-tecnica',f"{r['cid']}|visita|{r['visita']}",'Ver pauta / PDF',outline=True,className='ms-2')]
        elif r['estado']=='Pendiente': body.append(opener('respuesta-jornada',first,'Continuar contacto','success'))
        else: body.append(html.P('Revisa los casos abiertos para decidir la siguiente acción.'))
        return 'Resultado de la gestión',body
    if kind=='config-jornada':
        return 'Configurar disponibilidad',[field('j-dia','Día','0',options=[{'label':v,'value':str(i)} for i,v in enumerate(['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'])],searchable=False),jf(),field('j-activa','Habilitada','Sí',options=options(['Sí','No']),searchable=False),field('j-inicio','Inicio','08:30','time'),field('j-fin','Fin','13:00','time'),field('j-max','Máximo de visitas',3,'number',min=1,max=10),action('guardar-jornada','new','Guardar','success')]
    if kind=='bloquear-jornada':
        return 'Bloqueo de jornada',[field('j-fecha','Fecha',str(hoy()),'date'),field('jornada','Jornada','Día completo',options=options(['Día completo', *VENTANAS]),searchable=False),field('j-bloqueo','Acción','Bloquear',options=options(['Bloquear','Desbloquear']),searchable=False),action('guardar-bloqueo','new','Guardar','success')]
    return None

def accion_jornada(con,kind,key,f):
    esquema(con)
    if kind=='editar-solicitud':
        editar_solicitud(con,int(key),f.get('j-fecha'),f.get('jornada'),f.get('j-duracion'),f.get('j-motivo'),f['j-canal'])
        return {'kind':'respuesta-jornada','key':key},'Solicitud actualizada. Comunica los cambios al cliente.'
    if kind=='cancelar-solicitud':
        cancelar_solicitud(con,int(key),f.get('j-nota'))
        return {'kind':'resultado-solicitud','key':key},'Solicitud cancelada; se conserva el historial.'
    if kind=='ampliar-visita':
        vid,ids=key.split('|',1)
        sid=ampliar_visita(con,vid,ids.split(','),f.get('j-duracion'),f['j-canal'])
        return {'kind':'respuesta-jornada','key':str(sid)},'Ampliación preparada. La visita original se conserva hasta recibir aceptación.'
    if kind=='crear-remota':
        sid=iniciar(con,f['j-cliente'],key.split(','),True,None,None,None,'',f['j-canal'])
        return {'kind':'respuesta-jornada','key':str(sid)},'Gestión remota preparada; no reserva una visita.'
    if kind=='crear-jornada':
        aid,old=key.split('|'); cid=f.get('j-cliente')
        if not cid: raise ValueError('Selecciona un cliente.')
        if old:
            r=con.execute('SELECT id_cliente FROM agenda WHERE id_visita=?',(old,)).fetchone()
            if not r or r[0]!=cid: raise ValueError('No se puede cambiar el cliente de una visita.')
        sid=iniciar(con,cid,aid.split(',') if aid else [],False,f['j-fecha'],f['jornada'],f.get('j-duracion'),f.get('j-motivo') or 'Visita técnica',f['j-canal'],old or None)
        return {'kind':'respuesta-jornada','key':str(sid)},'Solicitud guardada. Pendiente de respuesta.'
    if kind=='registrar-envio':
        registrar_envio(con,int(key),f.get('com-destino'),f.get('com-asunto'),f.get('com-mensaje'))
        return {'kind':'respuesta-jornada','key':str(key)},'Envío registrado por el técnico; pendiente de respuesta.'
    if kind=='resolver-jornada':
        if not f.get('j-respuesta'): raise ValueError('Selecciona la respuesta del cliente.')
        vid=resolver(con,int(key),f['j-respuesta'],f.get('j-nota'))
        return {'kind':'resultado-solicitud','key':key},'Respuesta registrada.'+(' Visita confirmada.' if vid else '')
    if kind=='guardar-jornada':
        day=int(f['j-dia']); j=f['jornada']; ini=f['j-inicio']; fin=f['j-fin']; maximum=int(f['j-max']); a,b=map(minutes,(ini,fin))
        if not (0<=day<=6 and 1<=maximum<=10 and a<b and (b<=780 if j=='Mañana' else a>=840)): raise ValueError('Horario o capacidad inválidos.')
        # No modificar compromisos existentes con una configuración incompatible.
        con.execute('INSERT OR REPLACE INTO jornada_config VALUES (?,?,?,?,?,?)',(day,j,int(f['j-activa']=='Sí'),ini,fin,maximum))
        dates=con.execute("SELECT DISTINCT fecha FROM agenda WHERE estado IN ('Confirmada','Agendada') AND fecha>=?",(str(hoy()),)).fetchall()
        for r in dates:
            d=to_date(r[0]); x=capacidad(con,d,j)
            if d.weekday()==day and x['n']: raise ValueError('La configuración afectaría visitas confirmadas. Reagéndalas primero.')
        return None,'Disponibilidad guardada.'
    if kind=='guardar-bloqueo':
        cambiar_bloqueo(con, f['j-fecha'], f['jornada'], f['j-bloqueo'])
        return None,'Bloqueo actualizado.'
    raise ValueError('Acción desconocida.')
