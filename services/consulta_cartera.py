"""Consulta administrativa de la cartera, sin alterar alertas ni datos."""

import math
import unicodedata
import pandas as pd
from database import connection
from services.clientes import cartera
from services.alertas import active_alerts

TIPOS = ("Interrupción de generación", "Sin comunicación", "Bajo rendimiento")


def normalizar(texto):
    return "".join(
        c
        for c in unicodedata.normalize("NFD", str(texto).casefold())
        if not unicodedata.combining(c)
    )


def datos_cartera():
    c = cartera(include_loss=False).copy()
    a = active_alerts()
    tipos = (
        a[a.tipo_alerta.isin(TIPOS)]
        .groupby("id_instalacion")
        .tipo_alerta.agg(set)
        .to_dict()
    )
    with connection() as con:
        observadas = {
            r[0]
            for r in con.execute(
                "SELECT DISTINCT id_instalacion FROM monitoreo WHERE energia_observada_kwh IS NOT NULL"
            )
        }

    def estados(iid):
        t = tipos.get(iid, set())
        return tuple(x for x in TIPOS if x in t) or (
            ("Sin alertas energéticas",)
            if iid in observadas
            else ("Sin datos observados",)
        )

    c["estado_tecnico"] = c.id_instalacion.map(estados)
    c["potencia_mostrada"] = pd.to_numeric(
        c["potencia_dc_kwp"], errors="coerce"
    ).fillna(pd.to_numeric(c["potencia_instalacion_kw"], errors="coerce"))
    return c


def filtrar_cartera(c, search=None, town=None, estado="todos", orden="nombre"):
    c = c.copy()
    if search:
        q = normalizar(search).strip()
        mask = c.id_cliente.astype(str).map(normalizar).str.contains(
            q, regex=False
        ) | c.nombre_completo.astype(str).map(normalizar).str.contains(q, regex=False)
        c = c[mask].copy()
    if town:
        c = c[c.comuna.eq(town)].copy()
    if estado in ("Activo", "Inactivo"):
        c = c[c.estado_cliente.eq(estado)].copy()
    c["_nombre"] = c.nombre_completo.map(normalizar)
    column, asc = {
        "nombre": ("_nombre", True),
        "nombre_desc": ("_nombre", False),
        "potencia": ("potencia_mostrada", True),
        "potencia_desc": ("potencia_mostrada", False),
        "paneles": ("cantidad_paneles", True),
        "paneles_desc": ("cantidad_paneles", False),
    }.get(orden, ("_nombre", True))
    cols = [column] + ([] if column == "_nombre" else ["_nombre"]) + ["id_cliente"]
    return c.sort_values(
        cols, ascending=[asc] + [True] * (len(cols) - 1), na_position="last"
    ).drop(columns="_nombre")


def paginar(c, page=1, size=10):
    size = int(size) if str(size) in ("5", "10", "20", "50") else 10
    pages = max(1, math.ceil(len(c) / size))
    page = max(1, min(int(page or 1), pages))
    start = (page - 1) * size
    return c.iloc[start : start + size], page, pages, start
