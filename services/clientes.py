"""Solar Manager: services/clientes.py (refactorizacion sin cambios de reglas)."""

from datetime import timedelta
import numpy as np
from config import FIN

from database import read, read_filtered, event, insert, new_id
from services.alertas import active_alerts
from services.fechas import hoy, to_date
from services.formatos import as_num
from services.mantenimientos import sync_maintenance
from services.perfiles import actualizar, guardar
import math
import unicodedata
import pandas as pd
from database import connection


def cartera(cid=None, *, include_loss=True):
    c = read_filtered("clientes", client=cid)
    iid = c.iloc[0].id_instalacion if cid is not None and not c.empty else None
    i = read_filtered("instalaciones", installation=iid).drop(
        columns=["comuna"], errors="ignore"
    )
    e = read_filtered("estado_mantenimiento", client=cid).drop(
        columns=["id_instalacion", "fecha_instalacion"], errors="ignore"
    )
    df = c.merge(i, on="id_instalacion", how="left").merge(
        e, on="id_cliente", how="left"
    )
    a = active_alerts(cid=cid)
    a["rank"] = a["prioridad"].map({"Alta": 3, "Media": 2, "Baja": 1}).fillna(0)
    rank = a.groupby("id_cliente")["rank"].max()
    df["nivel"] = (
        df["id_cliente"]
        .map(rank)
        .fillna(0)
        .map({3: "Alta", 2: "Media", 1: "Baja", 0: "Sin alertas"})
    )
    df["n_alertas"] = (
        df["id_cliente"].map(a.groupby("id_cliente").size()).fillna(0).astype(int)
    )
    if include_loss:
        from services.monitoreo_vivo import ultimo_dia_monitoreo
        cierre = ultimo_dia_monitoreo()
        m = read_filtered(
            "monitoreo",
            installation=iid,
            start=cierre - timedelta(days=6),
            end=str(cierre) + "T23:59:59",
        )
        # Últimos siete días comunes: solo datos observados, no la verdad interna.
        recent = m[
            m["fecha"]
            .astype(str)
            .str[:10]
            .between(str(cierre - timedelta(days=6)), str(cierre))
        ]
        valid = recent[recent["energia_observada_kwh"].notna()]
        totals = valid.groupby("id_instalacion")[
            ["energia_esperada_kwh", "energia_observada_kwh"]
        ].sum()
        loss = (
            100
            * (
                1
                - totals["energia_observada_kwh"]
                / totals["energia_esperada_kwh"].replace(0, np.nan)
            )
        ).clip(lower=0)
        df["perdida_7d"] = df["id_instalacion"].map(loss)
    else:
        df["perdida_7d"] = np.nan
    df["orden"] = df["nivel"].map({"Alta": 0, "Media": 1, "Baja": 2, "Sin alertas": 3})
    return df.sort_values(
        ["orden", "perdida_7d", "nombre_completo"],
        ascending=[True, False, True],
        na_position="last",
    )


def add_client(con, f):
    name = str(f.get("name") or "").strip()
    comuna = str(f.get("comuna") or "").strip()
    if not name or not comuna:
        raise ValueError("Completa nombre y comuna.")
    power = as_num(f.get("power"))
    panels = as_num(f.get("panels"))
    lat = as_num(f.get("lat"))
    lon = as_num(f.get("lon"))
    d = to_date(f.get("install-date"))
    if (
        power is None
        or power <= 0
        or panels is None
        or panels < 1
        or panels != int(panels)
    ):
        raise ValueError("Indica potencia positiva y número entero de paneles.")
    if (lat is None) != (lon is None) or (
        lat is not None and not (-90 <= lat <= 90 and -180 <= lon <= 180)
    ):
        raise ValueError("Completa ambas coordenadas válidas o deja ambas vacías.")
    if not d or d > hoy():
        raise ValueError("Fecha de instalación inválida.")
    cid = new_id(con, "clientes", "id_cliente", "CLI", 3)
    iid = new_id(con, "instalaciones", "id_instalacion", "INST", 3)
    insert(
        con,
        "clientes",
        dict(
            id_cliente=cid,
            id_instalacion=iid,
            nombre=name,
            apellido_paterno=None,
            apellido_materno=None,
            nombre_completo=name,
            comuna=comuna,
            correo=f.get("email") or "",
            telefono=f.get("phone") or "",
        ),
    )
    insert(
        con,
        "instalaciones",
        dict(
            id_instalacion=iid,
            comuna=comuna,
            fecha_instalacion=str(d),
            cantidad_paneles=int(panels),
            potencia_instalacion_kw=power,
            lat=lat,
            lon=lon,
            fuente_ubicacion="Registro manual",
            antiguedad_dias=(hoy() - d).days,
            antiguedad_meses=round((hoy() - d).days / 30.4375, 1),
        ),
    )
    guardar(con, cid, {"perfil_origen": "Manual", "estado_cliente": "Activo"})
    actualizar(con, cid, f)
    event(
        con,
        cid,
        iid,
        d,
        "Instalación",
        "Puesta en marcha",
        "Registro manual. Sin serie energética simulada.",
        iid,
    )
    sync_maintenance(con, cid)
    return cid


# ---------- Consultas y filtros de cartera ----------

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
