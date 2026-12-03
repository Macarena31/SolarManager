"""Solar Manager: services/contactos.py (refactorizacion sin cambios de reglas)."""

from database import event, get_client, insert, new_id
from services.fechas import hoy
from services.agenda import book

def register_contact(con, cid, channel, response, fecha, hora, note, aid=None):
    c = get_client(cid, con)
    iid = c["id_instalacion"]
    if channel not in ["WhatsApp", "Correo", "Teléfono"] or response not in [
        "Aceptada",
        "Rechazada",
        "Postergada",
        "Sin respuesta",
    ]:
        raise ValueError("Selecciona un canal y una respuesta.")
    motivo = "Coordinación de visita"
    if aid:
        a = con.execute(
            "SELECT tipo_alerta,id_cliente FROM alertas WHERE id_alerta=?", (aid,)
        ).fetchone()
        if not a or a["id_cliente"] != cid:
            raise ValueError("La alerta no corresponde al cliente.")
        motivo = a["tipo_alerta"]
    vid = None
    if response == "Aceptada":
        vid = book(
            con, cid, fecha, hora, 90, motivo, aid, "Aceptación simulada registrada."
        )
    coid = new_id(con, "contactos", "id_contacto", "CONT")
    detail = f"Respuesta simulada: {response}. Propuesta: {fecha or 'sin fecha'} {hora or ''}. {note or ''}"
    insert(
        con,
        "contactos",
        dict(
            id_contacto=coid,
            id_cliente=cid,
            id_instalacion=iid,
            fecha=str(hoy()),
            canal=channel,
            motivo=motivo,
            respuesta=response,
            nota=detail,
            id_mantenimiento=None,
            id_alerta=aid,
        ),
    )
    event(con, cid, iid, hoy(), "Comunicación", motivo, f"{channel}: {detail}", coid)
    return coid, vid
