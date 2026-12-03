"""Solar Manager: services/alertas.py (refactorizacion sin cambios de reglas)."""

from database import read, read_filtered


def active_alerts(con=None, cid=None):
    a = read_filtered("alertas", client=cid, con=con)
    return a[a["estado"].eq("Activa")].copy()


def alert_view(cid=None):
    a = read_filtered("alertas", client=cid)
    g = read("gestion_alertas")
    a = a.merge(g[["id_alerta", "gestion", "nota"]], on="id_alerta", how="left")
    a["gestion"] = a["gestion"].fillna("Pendiente")
    a = a.merge(
        read_filtered("clientes", client=cid)[
            ["id_cliente", "nombre_completo", "comuna"]
        ],
        on="id_cliente",
        how="left",
    )
    a["orden"] = a["prioridad"].map({"Alta": 0, "Media": 1, "Baja": 2}).fillna(3)
    return a.sort_values(["orden", "fecha_deteccion"], ascending=[True, False])
