"""Solar Manager: services/fechas.py (refactorizacion sin cambios de reglas)."""

import pandas as pd
from config import CORTE

def hoy():
    # Reloj de trabajo reproducible para esta demostración. No es un servicio en vivo.
    return CORTE


def to_date(x):
    if x is None or pd.isna(x) or not str(x).strip():
        return None
    return pd.Timestamp(x).date()
