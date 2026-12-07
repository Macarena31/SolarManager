"""Reloj operativo separado del cierre del historial energético."""
from datetime import date, datetime
import re
from zoneinfo import ZoneInfo
import pandas as pd
from config import CORTE

_fecha_operativa = CORTE
_modo = 'demostración'


def hoy():
    return datetime.now(ZoneInfo("America/Santiago")).date() if _modo == "real" else _fecha_operativa


def modo_reloj():
    return _modo


def configurar_fecha(fecha=None, *, real=False):
    global _fecha_operativa, _modo
    d = datetime.now(ZoneInfo("America/Santiago")).date() if real else to_date(fecha)
    if d is None or d < CORTE:
        raise ValueError(f'La fecha operativa debe ser igual o posterior a {CORTE}.')
    _fecha_operativa = d
    _modo = 'real' if real else 'demostración'
    return d


def to_date(x):
    if x is None or pd.isna(x) or not str(x).strip():
        return None
    return pd.Timestamp(x).date()


def fecha_visible(valor):
    """Fecha legible en español, sin depender de la configuración regional."""
    d = to_date(valor)
    if d is None:
        return "Sin fecha"
    dias = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
    return f"{dias[d.weekday()]} {d:%d/%m/%Y}"


def evidencia_fecha_visible(texto):
    """Formatea solo la fecha estructurada de la evidencia preventiva."""
    if not isinstance(texto, str):
        return texto
    def convertir(m):
        valor = m.group(2)
        try:
            d = datetime.strptime(valor, "%d/%m/%Y" if "/" in valor else "%Y-%m-%d").date()
        except ValueError:
            return m.group(0)
        return m.group(1) + fecha_visible(d)
    return re.sub(r"(Fecha preventiva: )(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})(?!\d)", convertir, texto)


def fecha_evento(fecha, registrada=None):
    """Fecha operativa y hora real de registro, solo si se conoce."""
    base=fecha_visible(fecha)
    if registrada is None or pd.isna(registrada) or not str(registrada).strip(): return base
    try:
        t=datetime.fromisoformat(str(registrada)).astimezone(ZoneInfo('America/Santiago'))
        return f'{base} · {t:%H:%M:%S}' if t.date()==to_date(fecha) else f'{base} · Registro: {t:%d/%m/%Y %H:%M:%S}'
    except (ValueError,TypeError): return base
