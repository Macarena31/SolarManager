"""Solar Manager: database.py (refactorizacion sin cambios de reglas)."""

from contextlib import contextmanager, closing
import sqlite3
import pandas as pd
from config import DB, DATA, FILES
from services.perfiles import migrar


@contextmanager
def connection():
    con = sqlite3.connect(DB, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def read(table, con=None):
    if table not in FILES + ["gestion_alertas"]:
        raise ValueError("Tabla no permitida")
    if con is not None:
        return pd.read_sql_query(f'SELECT * FROM "{table}"', con)
    with connection() as c:
        return read(table, c)


def read_filtered(
    table, *, client=None, installation=None, start=None, end=None, con=None
):
    """Consultas parametrizadas, con columnas de filtro fijas."""
    if table not in FILES:
        raise ValueError("Tabla no permitida")
    conditions, params = [], []
    for column, value, op in [
        ("id_cliente", client, "="),
        ("id_instalacion", installation, "="),
        ("fecha", start, ">="),
        ("fecha", end, "<="),
    ]:
        if value is not None:
            conditions.append(f'"{column}" {op} ?')
            params.append(str(value))
    sql = f'SELECT * FROM "{table}"' + (
        " WHERE " + " AND ".join(conditions) if conditions else ""
    )
    if con is not None:
        return pd.read_sql_query(sql, con, params=params)
    with connection() as c:
        return pd.read_sql_query(sql, c, params=params)


def init_db():
    if DB.exists():
        with connection() as c:
            ok = c.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='sm_metadata'"
            ).fetchone()
            if not ok:
                raise RuntimeError(
                    "La base integrada existe pero no tiene el esquema esperado. Renómbrala para conservarla y vuelve a ejecutar."
                )
            migrar(c)
            esquema_notas(c)
        return
    missing = [
        str(DATA / (t + ".csv")) for t in FILES if not (DATA / (t + ".csv")).is_file()
    ]
    if missing:
        raise FileNotFoundError("Faltan los CSV:\n" + "\n".join(missing))
    temp = DB.with_suffix(".tmp.sqlite")
    if temp.exists():
        temp.unlink()
    try:
        with closing(sqlite3.connect(temp)) as c, c:
            for t in FILES:
                df = pd.read_csv(DATA / (t + ".csv"), encoding="utf-8-sig")
                df.to_sql(t, c, index=False, if_exists="fail")
            for t, k in [
                ("clientes", "id_cliente"),
                ("clientes", "id_instalacion"),
                ("instalaciones", "id_instalacion"),
                ("mantenimientos", "id_mantenimiento"),
                ("incidentes", "id_incidente"),
                ("alertas", "id_alerta"),
                ("contactos", "id_contacto"),
                ("agenda", "id_visita"),
                ("bitacora", "id_evento"),
                ("estado_mantenimiento", "id_cliente"),
            ]:
                c.execute(f'CREATE UNIQUE INDEX "ux_{t}_{k}" ON "{t}"("{k}")')
            c.execute("CREATE INDEX ix_mon ON monitoreo(id_instalacion, fecha)")
            c.execute("CREATE INDEX ix_bit ON bitacora(id_cliente, fecha)")
            c.execute("CREATE INDEX ix_ag ON agenda(fecha, hora)")
            c.execute(
                "CREATE TABLE gestion_alertas (id_alerta TEXT PRIMARY KEY, gestion TEXT, fecha TEXT, nota TEXT)"
            )
            c.execute("CREATE TABLE sm_metadata (version INTEGER)")
            c.execute("INSERT INTO sm_metadata VALUES (1)")
            migrar(c)
            esquema_notas(c)
        temp.replace(DB)
    except Exception:
        if temp.exists():
            temp.unlink()
        raise


def new_id(con, table, col, prefix, width=4):
    n = (
        con.execute(
            f'SELECT MAX(CAST(SUBSTR("{col}", ?) AS INTEGER)) FROM "{table}"',
            (len(prefix) + 1,),
        ).fetchone()[0]
        or 0
    )
    return f"{prefix}{n + 1:0{width}d}"


def insert(con, table, values):
    cols = ",".join('"' + k + '"' for k in values)
    sql = f'INSERT INTO "{table}" ({cols}) VALUES ({",".join("?" for _ in values)})'
    con.execute(sql, tuple(values.values()))


def esquema_notas(con):
    columnas_evento = {r[1] for r in con.execute("PRAGMA table_info(bitacora)")}
    if columnas_evento and "registrada" not in columnas_evento:
        con.execute("ALTER TABLE bitacora ADD COLUMN registrada TEXT")
    columnas = {r[1] for r in con.execute('PRAGMA table_info(contactos)')}
    if columnas:
        for k,t in [('sid','INTEGER'),('vid','TEXT'),('registrada','TEXT'),('origen_registro','TEXT')]:
            if k not in columnas:
                con.execute(f'ALTER TABLE contactos ADD COLUMN {k} {t}')
        con.execute('CREATE INDEX IF NOT EXISTS ix_contactos_sid ON contactos(sid)')
    con.execute("""CREATE TABLE IF NOT EXISTS bitacora_notas (
        id INTEGER PRIMARY KEY, evento TEXT NOT NULL, registrada TEXT NOT NULL,
        campo TEXT NOT NULL, texto TEXT NOT NULL, sid INTEGER, vid TEXT,
        contacto TEXT, mantenimiento TEXT, alerta TEXT,
        FOREIGN KEY(evento) REFERENCES bitacora(id_evento))""")
    con.execute("CREATE INDEX IF NOT EXISTS ix_notas_evento ON bitacora_notas(evento)")
    con.execute("CREATE INDEX IF NOT EXISTS ix_notas_sid ON bitacora_notas(sid)")
    con.execute("CREATE INDEX IF NOT EXISTS ix_notas_vid ON bitacora_notas(vid)")


def notas_manuales(con, *, evento=None, cid=None, sid=None, vid=None, contacto=None, mantenimiento=None, alerta=None):
    # Do not migrate on reads; a pre-existing database remains readable.
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bitacora_notas'").fetchone():
        return []
    clauses, params = [], []
    for col, value in [('n.evento', evento), ('b.id_cliente', cid), ('n.sid', sid),
                       ('n.vid', vid), ('n.contacto', contacto), ('n.mantenimiento', mantenimiento), ('n.alerta', alerta)]:
        if value is not None:
            if col == 'n.vid' and con.execute("SELECT 1 FROM sqlite_master WHERE name='jornada_solicitudes'").fetchone():
                clauses.append("(n.vid=? OR n.sid IN (SELECT id FROM jornada_solicitudes WHERE visita=? AND estado='Aceptada'))")
                params.extend([value, value])
            else:
                clauses.append(col+'=?'); params.append(value)
    if not clauses:
        raise ValueError('Indica el contexto de las notas.')
    return [dict(r) for r in con.execute("SELECT n.*,b.titulo,b.categoria,b.id_origen FROM bitacora_notas n JOIN bitacora b ON b.id_evento=n.evento WHERE "+' AND '.join(clauses)+" ORDER BY n.registrada DESC,n.id DESC", params)]


def instante_registro():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("America/Santiago")).isoformat(timespec="seconds")


def contactos_solicitud(con, sid):
    if 'sid' not in {r[1] for r in con.execute('PRAGMA table_info(contactos)')}:
        return []
    return [dict(r) for r in con.execute('SELECT * FROM contactos WHERE sid=? ORDER BY registrada DESC,id_contacto DESC',(sid,))]


def event(con, cid, iid, fecha, category, title, detail, source=None, *, manuales=(), sid=None, vid=None, contacto=None, mantenimiento=None, alerta=None):
    esquema_notas(con)
    registrada = instante_registro()
    eid = new_id(con, "bitacora", "id_evento", "EVT", 5)
    insert(
        con,
        "bitacora",
        dict(
            id_evento=eid,
            id_cliente=cid,
            id_instalacion=iid,
            fecha=str(fecha),
            categoria=category,
            titulo=title,
            detalle=detail,
            id_origen=source or eid,
            registrada=registrada,
        ),
    )
    notas = [(str(campo), str(texto)) for campo, texto in manuales if texto is not None and str(texto).strip()]
    if notas:
        con.executemany("INSERT INTO bitacora_notas(evento,registrada,campo,texto,sid,vid,contacto,mantenimiento,alerta) VALUES (?,?,?,?,?,?,?,?,?)",
            [(eid,registrada,campo,texto,sid,vid,contacto,mantenimiento,alerta) for campo,texto in notas])
    return eid


def get_client(cid, con=None):
    if con is None:
        with connection() as c:
            return get_client(cid, c)
    r = con.execute("SELECT * FROM clientes WHERE id_cliente=?", (cid,)).fetchone()
    if not r:
        raise ValueError("Cliente no encontrado.")
    return dict(r)
