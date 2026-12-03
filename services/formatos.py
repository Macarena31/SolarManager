"""Solar Manager: services/formatos.py (refactorizacion sin cambios de reglas)."""

import pandas as pd
import numpy as np

def as_num(v, default=None):
    try:
        x = float(v)
        return x if np.isfinite(x) else default
    except (TypeError, ValueError):
        return default


def txt(v, default="Sin registro"):
    return default if v is None or pd.isna(v) or str(v).strip() == "" else str(v)


def fmt(v, digits=1, suffix=""):
    x = as_num(v)
    return (
        "Sin datos"
        if x is None
        else f"{x:,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")
        + suffix
    )
