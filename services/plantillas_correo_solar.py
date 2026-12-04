"""Correos HTML de Solar Manager, sin imágenes externas ni formularios en el correo."""
from html import escape
from urllib.parse import urlencode, quote
import unicodedata

REMITENTE = 'solar.manager.contacto@gmail.com'


def _norm(s):
    return ''.join(c for c in unicodedata.normalize('NFD', str(s).lower()) if unicodedata.category(c) != 'Mn')


def contenido(motivo, remota=False):
    m = _norm(motivo)
    problemas = []
    if 'interrupcion' in m:
        problemas.append(('Interrupción de generación', 'El monitoreo ha registrado períodos sin producción de energía cuando se esperaba generación. Es necesario revisar la instalación para determinar la causa.'))
    if 'bajo rendimiento' in m:
        problemas.append(('Producción inferior a la esperada', 'La energía registrada ha sido inferior a la referencia durante varios días. Queremos evaluar el rendimiento de su sistema e identificar posibles causas.'))
    if 'comunicacion' in m or 'conectividad' in m or remota:
        problemas.append(('Comunicación con el inversor', 'Hemos dejado de recibir información de su inversor. Esto no significa necesariamente que su sistema haya dejado de producir energía.'))
    if 'mantencion vencida' in m:
        problemas.append(('Mantención preventiva pendiente', 'La fecha prevista para la mantención preventiva de su instalación ya pasó. Recomendamos coordinar una revisión de su equipo.'))
    elif 'mantencion proxima' in m or 'preventiv' in m:
        problemas.append(('Mantención preventiva', 'Se aproxima la mantención preventiva de su instalación. Queremos coordinarla para mantener el sistema en buenas condiciones.'))
    if not problemas:
        problemas.append(('Revisión técnica de su instalación', 'Queremos coordinar una revisión de su sistema fotovoltaico.'))
    titulo = 'Revisión de conectividad' if remota else ('Revisión y mantención de su sistema solar' if len(problemas)>1 else problemas[0][0])
    return titulo, problemas


def plantilla(*, nombre, motivo, fecha='', jornada='', inicio='', fin='', remota=False, ampliacion=False, token=None, demo=True):
    titulo, problemas = contenido(motivo, remota)
    if ampliacion:
        titulo = 'Actualización de su visita técnica'
    subject = 'Solar Manager | ' + titulo + (f' [SM-{token}]' if token else '')
    pregunta = ('¿Ha recuperado la comunicación de su inversor?' if remota else
                '¿Acepta incorporar estas actividades a la visita ya acordada?' if ampliacion else
                '¿Confirma su disponibilidad para esta jornada?')
    opciones = [('SI','Sí, volvió la conexión' if remota else 'Sí, confirmo','#176F53'),('NO','No, sigue sin conexión' if remota else 'No estoy disponible','#52616B'),('CONTACTARME','Prefiero que me contacten','#315B79')]
    intro = 'Le contactamos desde Solar Manager, el servicio de seguimiento y mantención de su instalación fotovoltaica.'
    if remota:
        bloque = 'Por favor, compruebe únicamente si su conexión habitual a Internet funciona. No manipule el inversor ni las conexiones eléctricas. Si necesita ayuda, solicite que le contactemos.'
    else:
        bloque = f'Fecha propuesta: {fecha}\nJornada: {jornada}, entre {inicio} y {fin}\nLa hora exacta dependerá de los trabajos y traslados de la jornada.'
        if ampliacion:
            bloque += '\nSu visita original se mantiene mientras coordinamos esta actualización.'
    plain = '\n\n'.join([f'Estimado/a {nombre}:',intro,*[a+'\n'+b for a,b in problemas],bloque,pregunta,'Responda a este correo escribiendo SI, NO o CONTACTARME en la primera línea.','Equipo Solar Manager · Gestión fotovoltaica', 'Demostración académica · datos sintéticos.' if demo else ''])
    def boton(code,label,color):
        if token:
            # Abre el cliente de correo configurado, sin confirmar hasta que el cliente envíe.
            href = 'mailto:' + quote(REMITENTE, safe='@') + '?' + urlencode(
                {'subject': f'SM-RESP {token} {code}', 'body': code},
                quote_via=quote,
            )
            return f'<a href="{escape(href,quote=True)}" style="display:block;text-decoration:none;background:{color};color:#fff;padding:13px 16px;border-radius:6px;font-weight:bold;text-align:center;font-size:15px">{escape(label)}</a>'
        return f'<span style="display:block;background:{color};color:#fff;padding:13px 16px;border-radius:6px;font-weight:bold;text-align:center;font-size:15px">{escape(label)}</span>'
    items = ''.join(f'<tr><td style="padding:12px 15px;border-left:3px solid #D5A13E;background:#F5F7F5"><strong style="color:#214D42">{escape(a)}</strong><br><span style="font-size:15px">{escape(b)}</span></td></tr><tr><td height="8"></td></tr>' for a,b in problemas)
    buttons = ''.join(f'<tr><td style="padding:4px 0">{boton(*o)}</td></tr>' for o in opciones)
    texto_fecha = escape(bloque).replace('\n','<br>')
    html = f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head><body style="margin:0;background:#EFF3F1;color:#273A35;font-family:Arial,sans-serif;font-size:16px;line-height:1.55"><table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#EFF3F1"><tr><td align="center" style="padding:18px 8px"><table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;background:#fff;border:1px solid #D8E2DD;border-radius:12px;overflow:hidden"><tr><td style="background:#164D3D;color:#fff;padding:23px 26px"><div style="font-size:23px;font-weight:bold"><span style="color:#F1C45A">&#9728;</span> Solar Manager</div><div style="font-size:13px;color:#D7E9DF">GESTIÓN FOTOVOLTAICA</div></td></tr><tr><td style="padding:24px 26px 28px"><div style="font-size:12px;letter-spacing:1px;color:#667E73;text-transform:uppercase">Servicio técnico</div><h1 style="font-size:23px;line-height:1.3;margin:8px 0 20px;color:#164D3D">{escape(titulo)}</h1><p>Estimado/a {escape(nombre)}:</p><p>{escape(intro)}</p><h2 style="font-size:17px;color:#164D3D;margin:24px 0 10px">¿Qué hemos detectado?</h2><table role="presentation" width="100%" cellspacing="0" cellpadding="0">{items}</table><h2 style="font-size:17px;color:#164D3D;margin:22px 0 10px">{'¿Qué necesitamos verificar?' if remota else 'Propuesta de atención'}</h2><div style="padding:14px 16px;background:#E7F0EB;border:1px solid #D5E3DB;border-radius:7px">{texto_fecha}</div><h2 style="font-size:18px;color:#164D3D;margin:24px 0 10px">{escape(pregunta)}</h2><table role="presentation" width="100%" cellspacing="0" cellpadding="0">{buttons}</table><p style="color:#60716A;font-size:13px;margin-top:12px">Al seleccionar una opción se abrirá su aplicación de correo, si está configurada. Envíe el mensaje preparado desde la misma cuenta que recibió esta solicitud. Si no se abre, pulse Responder en este correo y escriba SI, NO o CONTACTARME en la primera línea, sin cambiar el asunto.</p><p>Gracias por su colaboración.<br><strong>Equipo Solar Manager</strong></p></td></tr><tr><td style="border-top:1px solid #D8E2DD;background:#F7F9F7;padding:16px 26px;color:#60716A;font-size:12px">Solar Manager · Gestión fotovoltaica<br>{escape(REMITENTE)}{'<br>Demostración académica · datos sintéticos.' if demo else ''}</td></tr></table></td></tr></table></body></html>'''
    return subject, plain, html
