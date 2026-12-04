"""Reloj operativo separado del cierre del historial energético."""
from datetime import date, datetime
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
