"""Reglas explicables y exploración retrospectiva, sin usar causas simuladas."""

import pandas as pd
from config import FIN
from database import read
from services.alertas import alert_view
from services.clientes import cartera

ACCIONES = {
    "Bajo rendimiento": "Revisar la evolución y evaluar una inspección o mantención anticipada.",
    "Interrupción de generación": "Contactar al cliente y priorizar una revisión técnica.",
    "Sin comunicación": "Verificar conectividad antes de decidir una visita.",
    "Mantención vencida": "Contactar para coordinar la mantención preventiva.",
    "Mantención próxima": "Consultar disponibilidad y preparar la mantención preventiva.",
}
GESTIONES = [
    "Pendiente",
    "En revisión",
    "Aprobada",
    "En seguimiento",
    "Descartada",
    "Atendida",
]


def recomendacion(tipo):
    return ACCIONES.get(tipo, "Revisar la evidencia y decidir una acción técnica.")


def casos(criterio="tecnico", gestion="abiertas"):
    a = alert_view()
    if gestion == "historial_operativo":
        a = a[~a.estado.eq("Activa") | a.gestion.isin(["Descartada", "Atendida"])].copy()
    elif gestion == "historial":
        a = a[
            a.gestion.isin(["Aprobada", "En seguimiento", "Descartada", "Atendida"])
        ].copy()
    else:
        a = a[a.estado.eq("Activa")].copy()
    if gestion == "pendientes":
        a = a[a.gestion.isin(["Pendiente", "En revisión"])]
    elif gestion in ("historial", "historial_operativo"):
        pass
    elif gestion == "abiertas":
        a = a[~a.gestion.isin(["Descartada", "Atendida"])]
    elif gestion != "todas":
        a = a[a.gestion.eq(gestion)]
    c = cartera(include_loss=False)
    a = a.merge(
        c[
            [
                "id_cliente",
                "dias_para_mantencion",
                "calle",
                "numero_sintetico",
                "estado_cliente",
            ]
        ],
        on="id_cliente",
        how="left",
    )
    if gestion not in ("historial", "historial_operativo"):
        a = a[~a.estado_cliente.eq("Inactivo")].copy()
    from services.monitoreo_vivo import ultimo_dia_monitoreo
    cierre = ultimo_dia_monitoreo()
    m = read("monitoreo")
    m = m[
        m.fecha.astype(str).str[:10].between(str(cierre - pd.Timedelta(days=6)), str(cierre))
        & m.energia_observada_kwh.notna()
    ].copy()
    m["deficit"] = (m.energia_esperada_kwh - m.energia_observada_kwh).clip(lower=0)
    a["deficit_7d"] = a.id_instalacion.map(m.groupby("id_instalacion").deficit.sum())
    a["dias_validos"] = (
        a.id_instalacion.map(m.groupby("id_instalacion").size()).fillna(0).astype(int)
    )
    a["recomendacion"] = a.tipo_alerta.map(recomendacion)
    a["vencimiento"] = a.dias_para_mantencion.where(
        a.origen.eq("Mantenimiento preventivo")
    )
    cols = {
        "tecnico": ["orden", "deficit_7d", "fecha_deteccion"],
        "energia": ["deficit_7d", "orden", "fecha_deteccion"],
        "preventivo": ["vencimiento", "orden", "fecha_deteccion"],
    }
    asc = {
        "tecnico": [True, False, True],
        "energia": [False, True, True],
        "preventivo": [True, True, True],
    }
    criterio = criterio if criterio in cols else "tecnico"
    return a.sort_values(cols[criterio], ascending=asc[criterio], na_position="last")


def detectar(m, perdida=15, dias=3):
    """Episodios retrospectivos. No anticipa detección; no une días discontinuos."""
    if not 0 < float(perdida) < 100 or not 1 <= int(dias) <= 30:
        raise ValueError("Parámetros de detección inválidos.")
    m = m.copy()
    m["fecha"] = pd.to_datetime(m.fecha).dt.normalize()
    m = m.sort_values(["id_instalacion", "fecha"])
    records = []
    for iid, g in m.groupby("id_instalacion"):
        e, o = g.energia_esperada_kwh, g.energia_observada_kwh
        masks = [
            ("Interrupción de generación", e.ge(1) & o.eq(0), 1),
            ("Sin comunicación", o.isna(), 2),
            (
                "Bajo rendimiento",
                e.ge(1) & o.gt(0) & o.lt(e * (1 - float(perdida) / 100)),
                int(dias),
            ),
        ]
        for tipo, mask, n in masks:
            dates = g.loc[mask, "fecha"]
            for _, run in dates.groupby(dates.diff().ne(pd.Timedelta(days=1)).cumsum()):
                if len(run) >= n:
                    records.append(
                        dict(
                            id_instalacion=iid,
                            tipo_alerta=tipo,
                            inicio=run.iloc[0],
                            deteccion=run.iloc[n - 1],
                            fin=run.iloc[-1],
                            dias=len(run),
                        )
                    )
    return pd.DataFrame(
        records,
        columns=["id_instalacion", "tipo_alerta", "inicio", "deteccion", "fin", "dias"],
    )


def guardar_decision(con, aid, status, note="", *, manual=False, conservar_nota=False):
    from database import event
    from services.fechas import hoy

    a = con.execute("SELECT * FROM alertas WHERE id_alerta=?", (aid,)).fetchone()
    if not a or status not in GESTIONES:
        raise ValueError("Selecciona una decisión válida.")
    from database import get_client
    if get_client(a["id_cliente"], con).get("estado_cliente") == "Inactivo":
        raise ValueError("La ficha está archivada.")
    note_original = note
    note = str(note or "").strip()
    if status == "Descartada" and not note:
        raise ValueError("Justifica por qué descartas la recomendación.")
    con.execute(
        "INSERT INTO gestion_alertas VALUES (?,?,?,?) ON CONFLICT(id_alerta) DO UPDATE SET gestion=excluded.gestion,fecha=excluded.fecha,nota=excluded.nota",
        (aid, status, str(hoy()), note),
    )
    event(
        con,
        a["id_cliente"],
        a["id_instalacion"],
        hoy(),
        "Gestión de alerta",
        a["tipo_alerta"],
        status if manual or conservar_nota else f"{status}. {note}",
        aid, manuales=[("Nota de seguimiento",note_original)] if manual else (), alerta=aid,
    )
    return a["id_cliente"]


def criterio_actual(con=None):
    from database import connection

    if con is None:
        with connection() as c:
            return criterio_actual(c)
    exists = con.execute(
        "SELECT 1 FROM sqlite_master WHERE name='criterio_detector'"
    ).fetchone()
    if exists:
        row = con.execute(
            "SELECT perdida,dias FROM criterio_detector WHERE id=1"
        ).fetchone()
        if row:
            return float(row[0]), int(row[1])
    return 15, 3


def vista_previa(perdida, dias, con=None):
    from database import connection

    if con is None:
        with connection() as c:
            return vista_previa(perdida, dias, c)
    from services.monitoreo_vivo import ultimo_dia_monitoreo
    cierre = ultimo_dia_monitoreo(con)
    activos = set(r[0] for r in con.execute("SELECT id_instalacion FROM clientes WHERE COALESCE(estado_cliente,'Activo')<>'Inactivo'"))
    m = read("monitoreo", con)
    episodes = detectar(m[m.id_instalacion.isin(activos)], perdida, dias)
    episodes = episodes[
        episodes.tipo_alerta.eq("Bajo rendimiento") & episodes.fin.eq(pd.Timestamp(cierre))
    ]
    old = read("alertas", con)
    old = old[
        old.estado.eq("Activa")
        & old.tipo_alerta.eq("Bajo rendimiento")
        & old.origen.eq("Monitoreo energético")
    ]

    def sig(i, s, d):
        return (i, str(s)[:10], str(d)[:10])

    existing = {
        sig(r.id_instalacion, r.fecha_inicio, r.fecha_deteccion): r
        for r in old.itertuples()
    }
    proposed = {
        sig(r.id_instalacion, r.inicio, r.deteccion): r for r in episodes.itertuples()
    }
    return existing, proposed


def aplicar_criterio(perdida, dias):
    from database import connection, insert, new_id, event
    from services.fechas import hoy

    with connection() as con:
        con.execute("BEGIN IMMEDIATE")
        old, new = vista_previa(perdida, dias, con)
        con.execute(
            "CREATE TABLE IF NOT EXISTS criterio_detector (id INTEGER PRIMARY KEY, perdida REAL, dias INTEGER)"
        )
        con.execute(
            "INSERT INTO criterio_detector VALUES (1,?,?) ON CONFLICT(id) DO UPDATE SET perdida=excluded.perdida,dias=excluded.dias",
            (float(perdida), int(dias)),
        )
        for key in old.keys() - new.keys():
            r = old[key]
            con.execute(
                "UPDATE alertas SET estado='No vigente',fecha_cierre=? WHERE id_alerta=?",
                (str(hoy()), r.id_alerta),
            )
            event(
                con,
                r.id_cliente,
                r.id_instalacion,
                hoy(),
                "Criterio de detección",
                "Caso retirado por cambio de criterio",
                f"{perdida}% / {dias} días; no implica recuperación energética.",
                r.id_alerta,
            )
        for key in new.keys() - old.keys():
            r = new[key]
            client = con.execute(
                "SELECT id_cliente FROM clientes WHERE id_instalacion=?",
                (r.id_instalacion,),
            ).fetchone()
            if not client:
                continue
            aid = new_id(con, "alertas", "id_alerta", "ALT")
            insert(
                con,
                "alertas",
                dict(
                    id_alerta=aid,
                    id_instalacion=r.id_instalacion,
                    id_cliente=client[0],
                    fecha_inicio=str(r.inicio.date()),
                    fecha_deteccion=str(r.deteccion.date()),
                    fecha_cierre=None,
                    tipo_alerta=r.tipo_alerta,
                    origen="Monitoreo energético",
                    prioridad="Media",
                    estado="Activa",
                    descripcion=f"Bajo rendimiento: {r.dias} días consecutivos; criterio {perdida}% / {dias} días.",
                ),
            )
            event(
                con,
                client[0],
                r.id_instalacion,
                hoy(),
                "Criterio de detección",
                "Caso incorporado por cambio de criterio",
                f"{perdida}% / {dias} días; análisis retrospectivo.",
                aid,
            )
        return len(new.keys() - old.keys()), len(old.keys() - new.keys())
