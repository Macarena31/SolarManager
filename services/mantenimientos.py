"""Solar Manager: services/mantenimientos.py (refactorizacion sin cambios de reglas)."""

import pandas as pd
from database import event, get_client, insert, new_id
from services.fechas import hoy, to_date

def sync_maintenance(con, cid):
    client = get_client(cid, con)
    if client.get("estado_cliente") == "Inactivo":
        return
    iid = client["id_instalacion"]
    install = con.execute(
        "SELECT fecha_instalacion FROM instalaciones WHERE id_instalacion=?", (iid,)
    ).fetchone()[0]
    m = pd.read_sql_query(
        "SELECT * FROM mantenimientos WHERE id_cliente=? AND fecha<=?",
        con,
        params=(cid, str(hoy())),
    )
    m["fecha"] = pd.to_datetime(m["fecha"])
    last = m["fecha"].max()
    prev = m.loc[m["tipo_mantenimiento"].eq("Preventivo"), "fecha"].max()
    clean = m.loc[m["limpieza_paneles"].isin([1, True, "True", "1"]), "fecha"].max()
    base = prev if pd.notna(prev) else pd.Timestamp(client.get("base_preventiva_heredada") or install)
    due = (base + pd.DateOffset(months=12)).date()
    delta = (due - hoy()).days
    status = "Vencido" if delta < 0 else "Próximo a vencer" if delta <= 30 else "Al día"
    iso = lambda x: None if pd.isna(x) else str(x.date())
    old = con.execute(
        "SELECT perfil_mantenimiento FROM estado_mantenimiento WHERE id_cliente=?",
        (cid,),
    ).fetchone()
    con.execute("DELETE FROM estado_mantenimiento WHERE id_cliente=?", (cid,))
    insert(
        con,
        "estado_mantenimiento",
        dict(
            id_cliente=cid,
            id_instalacion=iid,
            fecha_instalacion=str(to_date(install)),
            perfil_mantenimiento=old[0] if old else "Sin clasificar",
            ultima_mantencion=iso(last),
            ultima_preventiva=iso(prev),
            ultima_limpieza=iso(clean),
            proxima_preventiva=str(due),
            dias_para_mantencion=delta,
            estado_preventivo=status,
            fecha_referencia=str(hoy()),
        ),
    )
    desired = {
        "Vencido": "Mantención vencida",
        "Próximo a vencer": "Mantención próxima",
    }.get(status)
    oldalerts = con.execute(
        "SELECT id_alerta,tipo_alerta,descripcion FROM alertas WHERE id_cliente=? AND origen='Mantenimiento preventivo' AND estado='Activa'",
        (cid,),
    ).fetchall()
    descripcion = f"Fecha preventiva: {due:%d/%m/%Y}"
    conservada = False
    for a in oldalerts:
        if a["tipo_alerta"] == desired and not conservada and a["descripcion"] == descripcion:
            conservada = True
        else:
            con.execute(
                "UPDATE alertas SET estado='No vigente',fecha_cierre=? WHERE id_alerta=?",
                (str(hoy()), a["id_alerta"]),
            )
    if desired and not conservada:
        aid = new_id(con, "alertas", "id_alerta", "ALT")
        insert(
            con,
            "alertas",
            dict(
                id_alerta=aid,
                id_cliente=cid,
                id_instalacion=iid,
                fecha_inicio=str(hoy()),
                fecha_deteccion=str(hoy()),
                fecha_cierre=None,
                tipo_alerta=desired,
                origen="Mantenimiento preventivo",
                prioridad="Media" if status == "Vencido" else "Baja",
                estado="Activa",
                descripcion=descripcion,
            ),
        )
        event(con, cid, iid, hoy(), "Alerta", desired, f"Vencimiento: {due}.", aid)


def register_maintenance(
    con, cid, kind, fecha, diagnostic, work, note, clean, vid=None, *, manuales=()
):
    c = get_client(cid, con)
    if c.get("estado_cliente") == "Inactivo":
        raise ValueError("La ficha está archivada.")
    iid = c["id_instalacion"]
    d = to_date(fecha)
    start = to_date(
        con.execute(
            "SELECT fecha_instalacion FROM instalaciones WHERE id_instalacion=?", (iid,)
        ).fetchone()[0]
    )
    if not d or d < start or d > hoy():
        raise ValueError(
            "La mantención debe estar entre la instalación y el día de trabajo."
        )
    if kind not in ["Preventivo", "Correctivo", "Preventiva parcial", "Inspección"] or not str(work or "").strip():
        raise ValueError("Indica el tipo y los trabajos realizados.")
    if vid:
        v = con.execute("SELECT * FROM agenda WHERE id_visita=?", (vid,)).fetchone()
        if (
            not v
            or v["id_cliente"] != cid
            or v["estado"] not in ("Confirmada", "Agendada")
            or to_date(v["fecha"]) != d
        ):
            raise ValueError(
                "La visita no corresponde a una cita pendiente de esa fecha."
            )
    mid = new_id(con, "mantenimientos", "id_mantenimiento", "MANT")
    insert(
        con,
        "mantenimientos",
        dict(
            id_mantenimiento=mid,
            id_cliente=cid,
            id_instalacion=iid,
            fecha=str(d),
            tipo_mantenimiento=kind,
            motivo="Intervención registrada",
            diagnostico=diagnostic or "Sin diagnóstico adicional",
            trabajos_realizados=work,
            nota_tecnica=note or "",
            limpieza_paneles=int(bool(clean)),
            estado="Realizado",
        ),
    )
    event(con, cid, iid, d, "Mantenimiento", kind, f"{work}. {note or ''}", mid, manuales=manuales, vid=vid, mantenimiento=mid)
    if vid:
        con.execute(
            "UPDATE agenda SET estado='Realizada',id_mantenimiento=? WHERE id_visita=?",
            (mid, vid),
        )
    sync_maintenance(con, cid)
    return mid


def sincronizar_cartera(con):
    """Actualiza vencimientos y antigüedad sin cambiar las mediciones históricas."""
    clientes = con.execute("SELECT id_cliente,id_instalacion FROM clientes WHERE COALESCE(estado_cliente,'Activo')<>'Inactivo' ORDER BY id_cliente").fetchall()
    for c in clientes:
        sync_maintenance(con, c["id_cliente"])
    con.execute("UPDATE instalaciones SET antiguedad_dias=CAST(julianday(?) - julianday(substr(fecha_instalacion,1,10)) AS INTEGER), antiguedad_meses=ROUND((julianday(?) - julianday(substr(fecha_instalacion,1,10)))/30.4375,1) WHERE id_instalacion IN (SELECT id_instalacion FROM clientes WHERE COALESCE(estado_cliente,'Activo')<>'Inactivo')", (str(hoy()),str(hoy())))
    return len(clientes)
