"""Correos HTML de Solar Manager, sin imágenes externas ni formularios en el correo."""
from services.nomenclatura_jornadas import jornada_visible
from html import escape
from urllib.parse import urlencode, quote
import unicodedata
import os
import re
import json
import base64
from pathlib import Path
from services.fechas import fecha_visible
from email.utils import formataddr
from email.message import EmailMessage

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


# Recursos independientes aprobados; no se requieren servicios externos de imágenes.
RAIZ = Path(__file__).resolve().parents[1] / 'resources' / 'correos'
IMAGENES = {'logo': 'logo.png', 'refraccion': 'refraccion.png'}


def direccion_publica(c):
    calle = ' '.join(str(c.get(k) or '').strip() for k in ('calle','numero_sintetico')).strip()
    return ', '.join(str(x) for x in (calle,c.get('comuna')) if x) or 'Instalación registrada en ficha'


def _reemplazar(texto, datos, html=False):
    def sub(m):
        k=m.group(1)
        if k not in datos: raise ValueError(f'Variable de correo sin resolver: {k}')
        v=str(datos[k])
        return escape(v,quote=True) if html else v
    return re.sub(r'\{\{([a-z_]+)\}\}',sub,texto)


def _enlace(token, comando=None):
    if not token: return '#'
    asunto = f'SM-RESP {token} {comando}' if comando else f'Re: Solar Manager [SM-{token}]'
    body = comando or ''
    return 'mailto:'+quote(REMITENTE,safe='@')+'?'+urlencode({'subject':asunto,'body':body},quote_via=quote)


def datos_ventana(fecha,jornada,inicio,fin):
    return dict(fecha_visita=fecha_visible(fecha), jornada=jornada_visible(jornada), horario=f'{inicio}–{fin}')


def renderizar(codigo, *, nombre, motivo='', fecha='', jornada='', inicio='', fin='', direccion='', anterior=None, token=None, preview=False, ampliacion=False):
    catalogo=json.loads((RAIZ/'catalogo.json').read_text(encoding='utf-8'))
    item=next(x for x in catalogo if x['codigo']==codigo)
    titulo, problemas=contenido(motivo,codigo=='C07')
    # Solo textos públicos conocidos: nunca incluir notas internas o motivos libres literalmente.
    datos=dict(nombre_cliente=nombre, direccion_instalacion=direccion or 'Instalación registrada en ficha', motivo_breve=titulo, motivo_cliente=' '.join(x[1] for x in problemas),
        verificacion_cliente='Compruebe únicamente si su conexión habitual a Internet funciona. Indíquenos si se restableció la comunicación de la instalación, si el problema persiste o si necesita que le contactemos.',
        telefono_contacto=os.environ.get('SOLAR_TELEFONO_SERVICIO','').strip() or REMITENTE,
        url_aceptar=_enlace(token,'SI'),url_rechazar=_enlace(token,'NO'),url_responder=_enlace(token))
    if codigo!='C07': datos.update(datos_ventana(fecha,jornada,inicio,fin))
    if anterior:
        a=datos_ventana(**anterior)
        datos.update(fecha_anterior=a['fecha_visita'],jornada_anterior=a['jornada'],horario_anterior=a['horario'])
    for key,fn in IMAGENES.items():
        datos[key+'_src']='data:image/png;base64,'+base64.b64encode((RAIZ/'recursos'/fn).read_bytes()).decode('ascii') if preview else 'cid:solar-'+key
    asunto='Solar Manager | '+_reemplazar(item['asunto_propuesto'],datos)+(f' [SM-{token}]' if token else '')
    texto=(RAIZ/item['texto']).read_text(encoding='utf-8')
    html=(RAIZ/item['html']).read_text(encoding='utf-8')
    # El teléfono del diseño es provisional. Usar contacto real configurado o el correo de servicio.
    if datos['telefono_contacto']==REMITENTE:
        for old,new in [('al siguiente número:', 'por correo electrónico:'),('al {{telefono_contacto}}','por correo a {{telefono_contacto}}')]:
            texto=texto.replace(old,new); html=html.replace(old,new)
    if ampliacion:
        if codigo=='C01':
            texto=texto.replace('Propuesta de visita técnica','Propuesta de ampliación de visita técnica').replace('Le proponemos la siguiente jornada de atención:','Su visita original se mantiene mientras coordinamos la ampliación de actividades en la siguiente jornada:')
            html=html.replace('Propuesta de visita técnica','Propuesta de ampliación de visita técnica').replace('Le proponemos la siguiente jornada de atención:','Su visita original se mantiene mientras coordinamos la ampliación de actividades en la siguiente jornada:')
            asunto='Solar Manager | Propuesta de ampliación de visita técnica'+(f' [SM-{token}]' if token else '')
        elif codigo=='C02':
            texto=texto.replace('su visita técnica ha quedado confirmada','la ampliación de su visita técnica ha quedado confirmada')
            html=html.replace('su visita técnica ha quedado confirmada','la ampliación de su visita técnica ha quedado confirmada')
            asunto='Solar Manager | Ampliación de visita confirmada'
    if codigo in ('C01','C05','C07'):
        ayuda=('Si el botón no abre su correo, responda a este mensaje sin cambiar el asunto. Escriba SI (conectividad restablecida), NO (persiste el problema) o CONTACTARME en la primera línea.' if codigo=='C07' else 'Al pulsar un botón se abre un mensaje de correo que debe enviar. También puede responder a este correo sin cambiar el asunto, escribiendo SI, NO o CONTACTARME en la primera línea.')
        texto=texto.replace('Atentamente,',ayuda+'\n\nAtentamente,')
        # Inserción al lado de la firma, sin cambiar la estructura aprobada.
        html=html.replace('Atentamente,',escape(ayuda)+'<br><br>Atentamente,',1)
    return asunto,_reemplazar(texto,datos),_reemplazar(html,datos,True)


def plantilla(*, nombre, motivo, fecha='', jornada='', inicio='', fin='', remota=False, ampliacion=False, token=None, demo=True, direccion='', anterior=None, preview=False):
    codigo='C07' if remota else 'C05' if anterior and not ampliacion else 'C01'
    return renderizar(codigo,nombre=nombre,motivo=motivo,fecha=fecha,jornada=jornada,inicio=inicio,fin=fin,direccion=direccion,anterior=anterior,token=token,preview=preview,ampliacion=ampliacion)


def mensaje_mime(destino, asunto, texto, html, mid):
    msg=EmailMessage()
    msg['From']=formataddr(('Solar Manager',REMITENTE)); msg['To']=destino; msg['Subject']=asunto; msg['Message-ID']=mid; msg['Reply-To']=REMITENTE
    msg.set_content(texto); msg.add_alternative(html,subtype='html')
    parte=msg.get_payload()[-1]
    for key,fn in IMAGENES.items():
        if 'cid:solar-'+key in html:
            parte.add_related((RAIZ/'recursos'/fn).read_bytes(),maintype='image',subtype='png',cid='<solar-'+key+'>',filename=fn,disposition='inline')
    return msg
