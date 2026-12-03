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


def event(con, cid, iid, fecha, category, title, detail, source=None):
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
        ),
    )
    return eid


def get_client(cid, con=None):
    if con is None:
        with connection() as c:
            return get_client(cid, c)
    r = con.execute("SELECT * FROM clientes WHERE id_cliente=?", (cid,)).fetchone()
    if not r:
        raise ValueError("Cliente no encontrado.")
    return dict(r)
