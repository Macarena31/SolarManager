"""Representación de jornadas: los identificadores persistidos no se modifican."""
import re

_ETIQUETAS = {"Mañana": "AM", "Tarde": "PM"}


def jornada_visible(valor, *, compacto=False, inicio=None, fin=None):
    """Formatea un identificador; los horarios proceden del llamador, no de aquí."""
    if valor is None:
        return "Sin jornada"
    codigo = _ETIQUETAS.get(valor)
    etiqueta = (codigo if compacto else f"Jornada {codigo}") if codigo else str(valor)
    return f"{etiqueta} · {inicio}–{fin}" if codigo and inicio and fin else etiqueta


def preferencia_visible(valor):
    """Solo transforma las preferencias estructuradas del catálogo existente."""
    return {f"Lunes a viernes · {j.lower()}": f"Lunes a viernes · {jornada_visible(j)}"
            for j in _ETIQUETAS}.get(valor, valor)


def opciones_jornadas(valores):
    return [{"label": jornada_visible(j), "value": j} for j in valores]


def opciones_preferencias(valores):
    return [{"label": preferencia_visible(v), "value": v} for v in valores]


def valor_personal_visible(campo, valor):
    return preferencia_visible(valor) if campo == "perfil-disponibilidad_cliente" or campo == "disponibilidad_cliente" else valor


def respuesta_visible(texto):
    """Interpreta exclusivamente mensajes automáticos de confirmación conocidos."""
    if not isinstance(texto, str):
        return texto
    return re.sub(r"^(Visita VIS\d+ confirmada para \d{2}/\d{2}/\d{4}, )jornada de (mañana|tarde)\.$",
                  lambda m: m[1] + jornada_visible(m[2].capitalize()) + ".", texto)


def evento_visible(categoria, titulo, detalle):
    """Presenta registros históricos conocidos sin alterar observaciones ni SQLite."""
    if not isinstance(detalle, str):
        return detalle
    from services.fechas import fecha_visible
    def iso(m):
        try: return fecha_visible(m.group(0))
        except (ValueError,TypeError): return m.group(0)
    if categoria == "Comunicación" and titulo == "Respuesta Gmail":
        texto=respuesta_visible(detalle)
        return re.sub(r"(confirmada para )(\d{2}/\d{2}/\d{4})(, )",lambda m:m[1]+fecha_visible('/'.join(reversed(m[2].split('/'))))+m[3],texto)
    if categoria == "Comunicación" and titulo == "Solicitud modificada":
        return re.sub(r"((?:Anterior|Nueva): \d{4}-\d{2}-\d{2} / )(Mañana|Tarde)( / \d+ min / )", lambda m: m[1]+jornada_visible(m[2])+m[3], detalle)
    if categoria != "Agenda":
        return detalle
    j = r"(Mañana|Tarde)"
    fecha = r"\d{4}-\d{2}-\d{2}"
    if titulo == "Solicitud preparada":
        texto=re.sub(rf"^({fecha} · ){j}( · )", lambda m: m[1]+jornada_visible(m[2])+m[3], detalle)
        return re.sub(rf"^{fecha}",iso,texto)
    if titulo == "Respuesta a solicitud":
        texto=re.sub(rf"^((?:Aceptada|Rechazada|Postergada): {fecha} ){j}$", lambda m: m[1]+jornada_visible(m[2]), detalle)
        return re.sub(rf"(?<=: ){fecha}",iso,texto,count=1)
    if titulo == "Visita reprogramada":
        texto=re.sub(rf"( · ){j}( \(\d{{2}}:\d{{2}}\))", lambda m: m[1]+jornada_visible(m[2])+m[3], detalle)
        return re.sub(r"(Jornada (?:AM|PM)) \(\d{2}:\d{2}\)",r"\1",texto)
    if titulo == "Visita cancelada":
        return re.sub(rf"^{fecha}",iso,detalle).replace("Bloque liberado.","Capacidad de la jornada liberada.")
    return detalle
