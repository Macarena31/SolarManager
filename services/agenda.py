"""Solar Manager: services/agenda.py (refactorizacion sin cambios de reglas)."""

from datetime import datetime
from database import event, get_client, insert, new_id, read
from services.fechas import hoy, to_date

def minutes(h):
    try:
        p = datetime.strptime(str(h)[:5], "%H:%M")
        return p.hour * 60 + p.minute
    except Exception:
        raise ValueError("Indica una hora válida (HH:MM).")


def hhmm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def check_slot(con, fecha, hora, duration=90, exclude=None, cid=None):
    d = to_date(fecha)
    if d is None or d < hoy():
        raise ValueError("Selecciona una fecha desde el día de trabajo.")
    if d.weekday() >= 5:
        raise ValueError("La jornada de demostración es de lunes a viernes.")
    start = minutes(hora)
    from services.feriados_chile import restriccion_feriado
    from services.capacidad_jornadas import jornada_hora
    restriccion = restriccion_feriado(con, d, jornada_hora(hora), hoy())
    if restriccion:
        raise ValueError(restriccion)
    from services.tiempo_agenda import ahora, instante
    if instante(d,hora) <= ahora():
        raise ValueError("El horario ya comenzó o terminó. Selecciona un horario futuro.")
    duration = int(duration)
    if duration < 30 or duration > 480 or start + duration > 24 * 60:
        raise ValueError("Duración u horario fuera del rango permitido.")
    rows = con.execute(
        "SELECT * FROM agenda WHERE substr(fecha,1,10)=? AND estado IN ('Confirmada','Agendada','Realizada')",
        (str(d),),
    ).fetchall()
    for r in rows:
        if r["id_visita"] == exclude:
            continue
        a = minutes(r["hora"])
        b = a + int(r["duracion_min"])
        if start < b and start + duration > a:
            raise ValueError(
                f"Horario ocupado por {r['id_visita']} ({hhmm(a)}–{hhmm(b)})."
            )
    return str(d), hhmm(start), duration


def book(
    con,
    cid,
    fecha,
    hora,
    duration=90,
    motivo="Visita técnica",
    aid=None,
    note="Visita coordinada por el técnico.",
    *, manuales=(),
):
    client = get_client(cid, con)
    if client.get("estado_cliente") == "Inactivo":
        raise ValueError("La ficha está archivada.")
    from services.capacidad_jornadas import validar_visita_vigente
    validar_visita_vigente(con,cid)
    d, h, duration = check_slot(con, fecha, hora, duration, cid=cid)
    vid = new_id(con, "agenda", "id_visita", "VIS")
    insert(
        con,
        "agenda",
        dict(
            id_visita=vid,
            id_cliente=cid,
            id_instalacion=client["id_instalacion"],
            fecha=d,
            hora=h,
            duracion_min=duration,
            motivo=motivo,
            estado="Confirmada",
            id_mantenimiento=None,
            id_alerta=aid,
            nota=note,
        ),
    )
    event(
        con,
        cid,
        client["id_instalacion"],
        hoy(),
        "Agenda",
        "Visita confirmada",
        f"{d} a las {h}. {motivo}.",
        vid, manuales=manuales, vid=vid, alerta=aid,
    )
    return vid


def visit_change(con, vid, action, fecha=None, hora=None, *, nota=None):
    r = con.execute("SELECT * FROM agenda WHERE id_visita=?", (vid,)).fetchone()
    if not r or r["estado"] not in ("Confirmada", "Agendada"):
        raise ValueError("Solo se pueden modificar visitas confirmadas o agendadas.")
    if action == "cancel":
        if not str(nota or "").strip(): raise ValueError("Indica el motivo de cancelación.")
        from services.confirmacion_visitas import encolar_cancelacion
        encolar_cancelacion(con,r)
        con.execute("UPDATE agenda SET estado='Cancelada' WHERE id_visita=?", (vid,))
        title = "Visita cancelada"
        from services.capacidad_jornadas import etiqueta_visita
        from services.fechas import fecha_visible
        detail = f"{fecha_visible(r['fecha'])} · {etiqueta_visita(vid,r['hora'],r['fecha'],con=con)}. Capacidad de la jornada liberada."
    elif action == "reschedule":
        d, h, _ = check_slot(con, fecha, hora, r["duracion_min"], exclude=vid)
        con.execute("UPDATE agenda SET fecha=?,hora=? WHERE id_visita=?", (d, h, vid))
        title = "Visita reprogramada"
        detail = f"De {r['fecha']} {r['hora']} a {d} {h}."
    else:
        raise ValueError("Acción desconocida.")
    event(
        con, r["id_cliente"], r["id_instalacion"], hoy(), "Agenda", title, detail, vid, manuales=[("Motivo de cancelación",nota)] if action=="cancel" else (),vid=vid,alerta=r["id_alerta"]
    )


def day_agenda(d):
    a = read("agenda")
    a = a[a.fecha.astype(str).str[:10].eq(str(d))].sort_values("hora")
    return a.merge(
        read("clientes")[["id_cliente", "nombre_completo"]], on="id_cliente", how="left"
    )
