# -*- coding: utf-8 -*-
"""Solar Manager | avance funcional (datos sintéticos).
Ejecutar desde el repositorio: python solarmanager.py
CSV de origen: ingenieria_datos/datos_sinteticos/
SQLite local: solarmanager_integrado.db (se inicializa una sola vez).
"""

from datetime import date, datetime, timedelta
from pathlib import Path
from contextlib import contextmanager, closing
import calendar
import html as html_escape
import sqlite3
import sys
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "ingenieria_datos" / "datos_sinteticos"
DB = ROOT / "solarmanager_integrado.db"
CORTE = date(2026, 12, 1)
INICIO = date(2025, 12, 1)
FIN = date(2026, 11, 30)
GREEN = "#16845b"
COLORS = {
    "Alta": "#c43c3c",
    "Media": "#d99321",
    "Baja": "#23825c",
    "Sin alertas": "#7a8b85",
}
HORARIOS = ["09:00", "11:00", "14:00", "16:00"]
MESES = [
    "",
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
]
FILES = [
    "clientes",
    "instalaciones",
    "ubicaciones_referencia",
    "mantenimientos",
    "estado_mantenimiento",
    "meteorologia",
    "monitoreo",
    "incidentes",
    "control_simulacion",
    "alertas",
    "contactos",
    "agenda",
    "bitacora",
    "disponibilidad",
]


# ---------- Datos y reglas de negocio (independientes de Dash) ----------
def hoy():
    # Reloj de trabajo reproducible para esta demostración. No es un servicio en vivo.
    return CORTE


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


def to_date(x):
    if x is None or pd.isna(x) or not str(x).strip():
        return None
    return pd.Timestamp(x).date()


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


def active_alerts(con=None):
    a = read("alertas", con)
    return a[a["estado"].eq("Activa")].copy()


def alert_view():
    a = read("alertas")
    g = read("gestion_alertas")
    a = a.merge(g[["id_alerta", "gestion", "nota"]], on="id_alerta", how="left")
    a["gestion"] = a["gestion"].fillna("Pendiente")
    a = a.merge(
        read("clientes")[["id_cliente", "nombre_completo", "comuna"]],
        on="id_cliente",
        how="left",
    )
    a["orden"] = a["prioridad"].map({"Alta": 0, "Media": 1, "Baja": 2}).fillna(3)
    return a.sort_values(["orden", "fecha_deteccion"], ascending=[True, False])


def cartera():
    c = read("clientes")
    i = read("instalaciones").drop(columns=["comuna"], errors="ignore")
    e = read("estado_mantenimiento").drop(
        columns=["id_instalacion", "fecha_instalacion"], errors="ignore"
    )
    df = c.merge(i, on="id_instalacion", how="left").merge(
        e, on="id_cliente", how="left"
    )
    a = active_alerts()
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
    m = read("monitoreo")
    # Últimos siete días comunes: solo datos observados, no la verdad interna.
    recent = m[
        m["fecha"].astype(str).str[:10].between(str(FIN - timedelta(days=6)), str(FIN))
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
    df["orden"] = df["nivel"].map({"Alta": 0, "Media": 1, "Baja": 2, "Sin alertas": 3})
    return df.sort_values(
        ["orden", "perdida_7d", "nombre_completo"],
        ascending=[True, False, True],
        na_position="last",
    )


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
):
    client = get_client(cid, con)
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
        vid,
    )
    return vid


def visit_change(con, vid, action, fecha=None, hora=None):
    r = con.execute("SELECT * FROM agenda WHERE id_visita=?", (vid,)).fetchone()
    if not r or r["estado"] not in ("Confirmada", "Agendada"):
        raise ValueError("Solo se pueden modificar visitas confirmadas o agendadas.")
    if action == "cancel":
        con.execute("UPDATE agenda SET estado='Cancelada' WHERE id_visita=?", (vid,))
        title = "Visita cancelada"
        detail = f"{r['fecha']} a las {r['hora']}. Bloque liberado."
    elif action == "reschedule":
        d, h, _ = check_slot(con, fecha, hora, r["duracion_min"], exclude=vid)
        con.execute("UPDATE agenda SET fecha=?,hora=? WHERE id_visita=?", (d, h, vid))
        title = "Visita reprogramada"
        detail = f"De {r['fecha']} {r['hora']} a {d} {h}."
    else:
        raise ValueError("Acción desconocida.")
    event(
        con, r["id_cliente"], r["id_instalacion"], hoy(), "Agenda", title, detail, vid
    )


def sync_maintenance(con, cid):
    client = get_client(cid, con)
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
    base = prev if pd.notna(prev) else pd.Timestamp(install)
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
        "SELECT id_alerta,tipo_alerta FROM alertas WHERE id_cliente=? AND origen='Mantenimiento preventivo' AND estado='Activa'",
        (cid,),
    ).fetchall()
    for a in oldalerts:
        if a["tipo_alerta"] != desired:
            con.execute(
                "UPDATE alertas SET estado='No vigente',fecha_cierre=? WHERE id_alerta=?",
                (str(hoy()), a["id_alerta"]),
            )
    if desired and not any(a["tipo_alerta"] == desired for a in oldalerts):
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
                descripcion=f"Fecha preventiva: {due:%d/%m/%Y}",
            ),
        )
        event(con, cid, iid, hoy(), "Alerta", desired, f"Vencimiento: {due}.", aid)


def register_maintenance(
    con, cid, kind, fecha, diagnostic, work, note, clean, vid=None
):
    c = get_client(cid, con)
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
    if kind not in ["Preventivo", "Correctivo"] or not str(work or "").strip():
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
    event(con, cid, iid, d, "Mantenimiento", kind, f"{work}. {note or ''}", mid)
    if vid:
        con.execute(
            "UPDATE agenda SET estado='Realizada',id_mantenimiento=? WHERE id_visita=?",
            (mid, vid),
        )
    sync_maintenance(con, cid)
    return mid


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


# ---------- Interfaz Dash ----------
# Los imports se dejan aquí para que la lógica de datos pueda probarse por separado.
if "--check-data" in sys.argv:
    init_db()
    print(
        "Clientes:",
        len(read("clientes")),
        " | Monitoreo:",
        len(read("monitoreo")),
        " | Alertas activas:",
        len(active_alerts()),
    )
    raise SystemExit(0)

from dash import Dash, Input, Output, State, ALL, dcc, html, ctx, no_update
import dash_bootstrap_components as dbc
import plotly.express as px
import plotly.graph_objects as go
import folium

app = Dash(
    __name__,
    external_stylesheets=[dbc.themes.BOOTSTRAP],
    suppress_callback_exceptions=True,
    title="Solar Manager",
)


def action(kind, key, label, color="primary", **kwargs):
    return dbc.Button(
        label,
        id={"type": "action", "kind": kind, "key": str(key)},
        n_clicks=0,
        color=color,
        size="sm",
        **kwargs,
    )


def opener(kind, key, label, color="secondary", **kwargs):
    return dbc.Button(
        label,
        id={"type": "open-modal", "kind": kind, "key": str(key)},
        n_clicks=0,
        color=color,
        size="sm",
        **kwargs,
    )


def field(name, label, value=None, typ="text", options=None, **kwargs):
    ident = {"type": "field", "name": name}
    if options is not None:
        control = dcc.Dropdown(
            id=ident, options=options, value=value, clearable=False, **kwargs
        )
    elif typ == "textarea":
        control = dbc.Textarea(id=ident, value=value, **kwargs)
    else:
        control = dbc.Input(id=ident, value=value, type=typ, **kwargs)
    return html.Div(
        [dbc.Label(label, className="small fw-semibold"), control], className="mb-2"
    )


def options(values):
    return [{"label": str(x), "value": str(x)} for x in values]


def client_options():
    return [
        {"label": f"{r.nombre_completo} · {r.comuna}", "value": r.id_cliente}
        for r in read("clientes").sort_values("nombre_completo").itertuples()
    ]


def panel(children, extra=""):
    return html.Div(children, className="panel " + extra)


def title(t, s=""):
    return html.Div([html.H3(t, className="mb-1"), html.P(s, className="muted mb-3")])


def kpi(label, value, sub=""):
    return dbc.Col(
        panel(
            [
                html.Div(label, className="muted small"),
                html.Div(str(value), className="kpi"),
                html.Div(sub, className="muted small"),
            ]
        ),
        xs=12,
        sm=6,
        lg=3,
    )


def badge(level):
    return html.Span(
        level,
        className="status",
        style={"backgroundColor": COLORS.get(level, "#64748b")},
    )


def table(headers, rows):
    return dbc.Table(
        [
            html.Thead(html.Tr([html.Th(h) for h in headers])),
            html.Tbody([html.Tr([html.Td(v) for v in row]) for row in rows]),
        ],
        hover=True,
        responsive=True,
        size="sm",
        className="align-middle mb-0",
    )


def empty(message="Sin registros disponibles."):
    return html.Div(message, className="muted p-3")


def stylefig(fig, height=340):
    return fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=20, r=20, t=25, b=25),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", y=-0.15),
    )


def energy_fig(iid=None, start=None, end=None):
    m = read("monitoreo")
    if iid:
        m = m[m["id_instalacion"].eq(iid)]
    m["fecha"] = pd.to_datetime(m["fecha"])
    if start:
        m = m[m["fecha"] >= pd.Timestamp(start)]
    if end:
        m = m[m["fecha"] <= pd.Timestamp(end)]
    if m.empty:
        return stylefig(
            go.Figure().add_annotation(
                text="Sin monitoreo para esta instalación", showarrow=False
            )
        )
    m = m.sort_values("fecha")
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=m["fecha"],
            y=m["energia_esperada_kwh"],
            name="Esperada",
            line=dict(color="#d69b2e", width=1.6),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=m["fecha"],
            y=m["energia_observada_kwh"],
            name="Observada",
            line=dict(color=GREEN, width=1.8),
            connectgaps=False,
        )
    )
    fig.update_yaxes(title="Energía (kWh)")
    fig.update_xaxes(title="Fecha")
    return stylefig(fig, 370)


def page_home():
    c = cartera()
    a = active_alerts()
    ag = read("agenda")
    op = a[a["origen"].eq("Monitoreo energético")]
    prev = a[a["origen"].eq("Mantenimiento preventivo")]
    future = ag[
        ag["estado"].eq("Confirmada") & ag["fecha"].astype(str).str[:10].ge(str(hoy()))
    ].sort_values(["fecha", "hora"])
    upcoming = future.head(6).merge(
        c[["id_cliente", "nombre_completo"]], on="id_cliente", how="left"
    )
    urgent = c[c["nivel"].isin(["Alta", "Media", "Baja"])].head(8)
    counts = a.groupby(["tipo_alerta", "prioridad"]).size().reset_index(name="cantidad")
    fig = (
        px.bar(
            counts,
            x="cantidad",
            y="tipo_alerta",
            color="prioridad",
            orientation="h",
            color_discrete_map=COLORS,
            labels={"cantidad": "Alertas", "tipo_alerta": "", "prioridad": "Prioridad"},
        )
        if len(counts)
        else go.Figure().add_annotation(text="Sin alertas activas", showarrow=False)
    )
    return [
        title(
            "Panel general",
        ),
        dbc.Row(
            [
                kpi("Instalaciones", len(c), "Cartera residencial"),
                kpi(
                    "Alertas operacionales",
                    len(op),
                    f"{int(op.prioridad.eq('Alta').sum())} de prioridad alta",
                ),
                kpi("Mantenciones pendientes", len(prev), "Vencidas o próximas"),
                kpi("Visitas confirmadas", len(future), "Agenda futura"),
            ],
            className="g-3 mb-3",
        ),
        dbc.Row(
            [
                dbc.Col(
                    panel(
                        [
                            html.H5("Alertas activas"),
                            dcc.Graph(
                                figure=stylefig(fig), config={"displayModeBar": False}
                            ),
                        ]
                    ),
                    lg=7,
                ),
                dbc.Col(
                    panel(
                        [
                            html.H5("Próximas visitas"),
                            table(
                                ["Fecha", "Cliente", "Hora"],
                                [
                                    [
                                        txt(r.fecha),
                                        opener(
                                            "client",
                                            f"{r.id_cliente}|home|{r.id_visita}",
                                            r.nombre_completo,
                                            outline=True,
                                        ),
                                        r.hora,
                                    ]
                                    for r in upcoming.itertuples()
                                ],
                            )
                            if not upcoming.empty
                            else empty(),
                        ]
                    ),
                    lg=5,
                ),
            ],
            className="g-3 mb-3",
        ),
        panel(
            [
                html.H5("Clientes que requieren atención"),
                table(
                    ["Cliente", "Comuna", "Prioridad", "Alertas"],
                    [
                        [
                            opener(
                                "client",
                                f"{r.id_cliente}|home2",
                                r.nombre_completo,
                                outline=True,
                            ),
                            r.comuna,
                            badge(r.nivel),
                            r.n_alertas,
                        ]
                        for r in urgent.itertuples()
                    ],
                ),
            ]
        ),
    ]


def page_clients():
    c = read("clientes")
    return [
        title("Clientes", "Cartera y fichas individuales."),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            dbc.Input(
                                id="client-search",
                                placeholder="Buscar por nombre o identificador",
                                debounce=True,
                            ),
                            md=6,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id="client-town",
                                options=options(sorted(c.comuna.dropna().unique())),
                                placeholder="Todas las comunas",
                            ),
                            md=4,
                        ),
                        dbc.Col(
                            opener(
                                "add",
                                "new",
                                "＋ Gestión de clientes",
                                "success",
                                className="w-100",
                            ),
                            md=2,
                        ),
                    ],
                    className="g-2",
                ),
                html.Div(id="client-list", className="mt-3"),
            ]
        ),
    ]


def client_list(search=None, town=None):
    c = cartera()
    if town:
        c = c[c.comuna.eq(town)]
    if search:
        q = str(search).strip()
        c = c[
            c.nombre_completo.str.contains(q, case=False, regex=False, na=False)
            | c.id_cliente.str.contains(q, case=False, regex=False, na=False)
        ]
    if c.empty:
        return empty("No se encontraron clientes.")
    return table(
        ["Cliente", "Comuna", "Paneles", "Potencia (kW)", "Prioridad", "Ficha"],
        [
            [
                opener(
                    "client",
                    f"{r.id_cliente}|name",
                    r.nombre_completo,
                    "link",
                    className="p-0 text-start fw-semibold",
                ),
                r.comuna,
                txt(r.cantidad_paneles),
                fmt(r.potencia_instalacion_kw, 2),
                badge(r.nivel),
                opener("client", r.id_cliente, "Ver ficha", outline=True),
            ]
            for r in c.itertuples()
        ],
    )


def page_diagnostic():
    c = cartera()
    p = c.copy()
    p["nivel_num"] = p["nivel"].map(
        {"Alta": 4, "Media": 3, "Baja": 2, "Sin alertas": 1}
    )
    p = p.sort_values(["nivel_num", "perdida_7d"], ascending=[True, True])
    fig = px.bar(
        p,
        x="nivel_num",
        y="nombre_completo",
        color="nivel",
        orientation="h",
        color_discrete_map=COLORS,
        labels={"nivel_num": "Nivel", "nombre_completo": "", "nivel": "Prioridad"},
        hover_data=["n_alertas"],
    )
    fig.update_xaxes(
        tickvals=[1, 2, 3, 4],
        ticktext=["Sin alertas", "Baja", "Media", "Alta"],
        range=[0, 4.3],
    )
    return [
        title(
            "Diagnóstico",
            "Prioridad basada en las alertas detectadas, no en un índice arbitrario.",
        ),
        panel(
            [
                html.Div(
                    [badge(k) for k in ["Alta", "Media", "Baja", "Sin alertas"]],
                    className="d-flex flex-wrap gap-2 mb-2",
                ),
                dcc.Graph(
                    figure=stylefig(fig, max(440, len(p) * 18)),
                    config={"displayModeBar": False},
                ),
                html.Small(
                    "La pérdida de los últimos 7 días usa únicamente días con producción observada.",
                    className="muted",
                ),
            ],
            "mb-3",
        ),
        panel(
            table(
                ["Cliente", "Prioridad", "Pérdida 7 días", "Preventiva", "Alertas"],
                [
                    [
                        opener("client", r.id_cliente, r.nombre_completo, "link"),
                        badge(r.nivel),
                        fmt(r.perdida_7d, 1, " %"),
                        txt(r.estado_preventivo),
                        r.n_alertas,
                    ]
                    for r in c.itertuples()
                ],
            )
        ),
    ]


def page_monitor():
    o = client_options()
    return [
        title(
            "Monitoreo energético",
            "Producción diaria esperada y observada simulada. Los datos faltantes se mantienen como vacíos.",
        ),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            dcc.Dropdown(
                                id="monitor-client",
                                options=o,
                                value=o[0]["value"] if o else None,
                                clearable=False,
                            ),
                            md=6,
                        ),
                        dbc.Col(
                            dcc.DatePickerRange(
                                id="monitor-range",
                                start_date=INICIO,
                                end_date=FIN,
                                min_date_allowed=INICIO,
                                max_date_allowed=FIN,
                                display_format="DD/MM/YYYY",
                            ),
                            md=6,
                        ),
                    ],
                    className="g-2",
                ),
                html.Div(id="monitor-content", className="mt-3"),
            ]
        ),
    ]


def monitor_content(cid, start, end):
    if not cid:
        return empty()
    c = get_client(cid)
    m = read("monitoreo")
    m = m[
        m.id_instalacion.eq(c["id_instalacion"])
        & m.fecha.astype(str).str[:10].between(str(start or INICIO), str(end or FIN))
    ]
    v = m[m.energia_observada_kwh.notna()]
    loss = (
        100 * (1 - v.energia_observada_kwh.sum() / v.energia_esperada_kwh.sum())
        if len(v) and v.energia_esperada_kwh.sum() > 0
        else None
    )
    return [
        dbc.Row(
            [
                kpi(
                    "Observada",
                    fmt(v.energia_observada_kwh.sum() if len(v) else None, 1, " kWh"),
                ),
                kpi(
                    "Esperada comparable",
                    fmt(v.energia_esperada_kwh.sum() if len(v) else None, 1, " kWh"),
                ),
                kpi("Pérdida comparable", fmt(loss, 1, " %")),
                kpi("Días sin datos", int(m.energia_observada_kwh.isna().sum())),
            ],
            className="g-2 mb-2",
        ),
        dcc.Graph(figure=energy_fig(c["id_instalacion"], start, end)),
        opener("client", cid, "Abrir ficha", outline=True),
    ]


def map_content(town=None, level=None):
    c = cartera()
    if town:
        c = c[c.comuna.eq(town)]
    if level:
        c = c[c.nivel.eq(level)]
    c = c.dropna(subset=["lat", "lon"])
    if c.empty:
        return empty("No hay coordenadas para este filtro.")
    m = folium.Map(
        location=[c.lat.mean(), c.lon.mean()], zoom_start=10, tiles="OpenStreetMap"
    )
    for r in c.itertuples():
        detail = f"<b>{html_escape.escape(str(r.id_instalacion))}</b><br>Cliente ficticio · {html_escape.escape(str(r.comuna))}<br>Prioridad: {html_escape.escape(str(r.nivel))}"
        folium.CircleMarker(
            [r.lat, r.lon],
            radius=7,
            color=COLORS[r.nivel],
            fill=True,
            fill_opacity=0.85,
            tooltip=r.id_instalacion,
            popup=folium.Popup(detail, max_width=220),
        ).add_to(m)
    if len(c) > 1:
        m.fit_bounds(c[["lat", "lon"]].values.tolist())
    fig = px.scatter(
        c,
        x="lon",
        y="lat",
        color="nivel",
        color_discrete_map=COLORS,
        hover_name="id_instalacion",
        labels={"lon": "Longitud", "lat": "Latitud", "nivel": "Prioridad"},
    )
    return [
        html.Iframe(
            srcDoc=m.get_root().render(),
            style={
                "width": "100%",
                "height": "520px",
                "border": "0",
                "borderRadius": "10px",
            },
            title="Mapa de instalaciones",
        ),
        html.Small(
            "Cartografía © OpenStreetMap contributors. Ubicaciones de referencia, no clientes reales.",
            className="muted",
        ),
        html.Details(
            [
                html.Summary(
                    "Vista alternativa de coordenadas (si no carga el mapa base)"
                ),
                dcc.Graph(figure=stylefig(fig)),
            ]
        ),
        table(
            ["Instalación", "Comuna", "Prioridad"],
            [
                [
                    opener("client", r.id_cliente, r.id_instalacion, "link"),
                    r.comuna,
                    badge(r.nivel),
                ]
                for r in c.itertuples()
            ],
        ),
    ]


def page_map():
    return [
        title(
            "Mapa de instalaciones",
            "Ubicaciones de referencia y prioridad de atención.",
        ),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            dcc.Dropdown(
                                id="map-town",
                                options=options(
                                    sorted(read("clientes").comuna.dropna().unique())
                                ),
                                placeholder="Todas las comunas",
                            ),
                            md=6,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id="map-level",
                                options=options(COLORS),
                                placeholder="Todas las prioridades",
                            ),
                            md=6,
                        ),
                    ],
                    className="g-2 mb-3",
                ),
                html.Div(id="map-content"),
            ]
        ),
    ]


def page_alerts():
    return [
        title(
            "Alertas",
            "Distingue los problemas de generación y comunicación de los recordatorios preventivos.",
        ),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            dcc.Dropdown(
                                id="alert-filter",
                                options=options(["Activa", "No vigente", "Todas"]),
                                value="Activa",
                                clearable=False,
                            ),
                            md=4,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id="alert-origin",
                                options=options(
                                    ["Monitoreo energético", "Mantenimiento preventivo"]
                                ),
                                placeholder="Todos los orígenes",
                            ),
                            md=4,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id="alert-level",
                                options=options(["Alta", "Media", "Baja"]),
                                placeholder="Todas las prioridades",
                            ),
                            md=4,
                        ),
                    ],
                    className="g-2 mb-3",
                ),
                html.Div(id="alert-list"),
            ]
        ),
    ]


def alerts_content(status, origin, level):
    a = alert_view()
    if status and status != "Todas":
        a = a[a.estado.eq(status)]
    if origin:
        a = a[a.origen.eq(origin)]
    if level:
        a = a[a.prioridad.eq(level)]
    return (
        table(
            [
                "Cliente",
                "Alerta",
                "Detectada",
                "Prioridad",
                "Detección",
                "Gestión",
                "Acción",
            ],
            [
                [
                    opener(
                        "client",
                        f"{r.id_cliente}|{r.id_alerta}",
                        txt(r.nombre_completo),
                        "link",
                    ),
                    r.tipo_alerta,
                    r.fecha_deteccion,
                    badge(r.prioridad),
                    r.estado,
                    r.gestion,
                    opener("alert", r.id_alerta, "Gestionar", outline=True),
                ]
                for r in a.itertuples()
            ],
        )
        if len(a)
        else empty()
    )


def page_requests():
    c = cartera()
    a = active_alerts()
    c = c[c.id_cliente.isin(a.id_cliente)]
    contacts = (
        read("contactos")
        .merge(
            read("clientes")[["id_cliente", "nombre_completo"]],
            on="id_cliente",
            how="left",
        )
        .sort_values("fecha", ascending=False)
    )
    return [
        title(
            "Solicitudes y comunicaciones",
            "Preparar mensajes y registrar respuestas. No se envían mensajes reales en la demostración.",
        ),
        panel(
            [
                html.H5("Clientes con alertas activas"),
                table(
                    ["Cliente", "Prioridad", "Canales"],
                    [
                        [
                            opener("client", r.id_cliente, r.nombre_completo, "link"),
                            badge(r.nivel),
                            html.Div(
                                [
                                    opener(
                                        "contact",
                                        f"{r.id_cliente}|WhatsApp",
                                        "WhatsApp",
                                        "success",
                                        outline=True,
                                    ),
                                    opener(
                                        "contact",
                                        f"{r.id_cliente}|Correo",
                                        "Correo",
                                        "secondary",
                                        outline=True,
                                    ),
                                ],
                                className="d-flex gap-1 flex-wrap",
                            ),
                        ]
                        for r in c.itertuples()
                    ],
                ),
            ],
            "mb-3",
        ),
        panel(
            [
                html.H5("Historial de contactos"),
                table(
                    ["Fecha", "Cliente", "Canal", "Respuesta", "Nota"],
                    [
                        [
                            r.fecha,
                            txt(r.nombre_completo),
                            r.canal,
                            r.respuesta,
                            txt(r.nota),
                        ]
                        for r in contacts.itertuples()
                    ],
                ),
            ]
        ),
    ]


def day_agenda(d):
    a = read("agenda")
    a = a[a.fecha.astype(str).str[:10].eq(str(d))].sort_values("hora")
    return a.merge(
        read("clientes")[["id_cliente", "nombre_completo"]], on="id_cliente", how="left"
    )


def day_rows(d):
    a = day_agenda(d)
    rows = []
    for r in a.itertuples():
        buttons = [
            opener(
                "client",
                f"{r.id_cliente}|{r.id_visita}",
                txt(r.nombre_completo),
                "link",
            )
        ]
        ops = []
        if r.estado in ["Confirmada", "Agendada"]:
            ops = [
                opener("reschedule", r.id_visita, "Reagendar", outline=True),
                opener("cancel", r.id_visita, "Cancelar", "danger", outline=True),
            ]
            if to_date(r.fecha) <= hoy():
                ops.append(
                    opener(
                        "maintenance",
                        f"{r.id_cliente}|{r.id_visita}",
                        "Registrar mantención",
                        "success",
                    )
                )
        rows.append(
            [
                r.hora,
                f"{r.duracion_min} min",
                buttons[0],
                r.motivo,
                r.estado,
                html.Div(ops, className="d-flex flex-wrap gap-1"),
            ]
        )
    return (
        table(["Hora", "Duración", "Cliente", "Motivo", "Estado", "Acciones"], rows)
        if rows
        else empty("No hay visitas registradas para este día.")
    )


def calendar_content(mode, anchor):
    d = to_date(anchor) or hoy()
    a = read("agenda")
    a = a.merge(
        read("clientes")[["id_cliente", "nombre_completo"]], on="id_cliente", how="left"
    )
    if mode == "Día":
        return [
            html.H5(f"{d:%d/%m/%Y}"),
            opener("day", str(d), "Abrir detalle del día", "success", className="mb-2"),
            table(
                ["Hora", "Cliente", "Estado"],
                [
                    [r.hora, txt(r.nombre_completo), r.estado]
                    for r in day_agenda(d).itertuples()
                ],
            ),
        ]
    if mode == "Semana":
        first = d - timedelta(days=d.weekday())
        weeks = [[first + timedelta(days=i) for i in range(7)]]
    else:
        weeks = calendar.Calendar().monthdatescalendar(d.year, d.month)
    grid = [
        html.Div(
            [
                html.Div(x, className="weekday")
                for x in ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
            ],
            className="calendar-grid",
        )
    ]
    for week in weeks:
        cells = []
        for day in week:
            subset = a[a.fecha.astype(str).str[:10].eq(str(day))].sort_values("hora")
            entries = [
                html.Div(
                    f"{r.hora} · {txt(r.nombre_completo)}",
                    className="day-event cancelled"
                    if r.estado == "Cancelada"
                    else "day-event",
                )
                for r in subset.head(3).itertuples()
            ]
            if len(subset) > 3:
                entries.append(html.Small(f"+{len(subset) - 3} visitas"))
            cells.append(
                html.Button(
                    [html.Strong(str(day.day)), *entries],
                    id={"type": "open-modal", "kind": "day", "key": str(day)},
                    n_clicks=0,
                    className="day-cell"
                    + (" other-month" if mode == "Mes" and day.month != d.month else "")
                    + (" current-day" if day == hoy() else ""),
                )
            )
        grid.append(html.Div(cells, className="calendar-grid"))
    return [
        html.H5(
            f"{MESES[d.month]} {d.year}"
            if mode == "Mes"
            else f"Semana {weeks[0][0]:%d/%m} – {weeks[0][-1]:%d/%m}"
        ),
        *grid,
    ]


def page_calendar():
    return [
        title(
            "Calendario",
            "Haz clic en un día para ampliar sus visitas, agendar, reagendar o cancelar.",
        ),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            dcc.RadioItems(
                                id="calendar-mode",
                                options=options(["Mes", "Semana", "Día"]),
                                value="Mes",
                                inline=True,
                                inputStyle={"marginRight": "5px"},
                                labelStyle={"marginRight": "15px"},
                            ),
                            md=5,
                        ),
                        dbc.Col(
                            dcc.DatePickerSingle(
                                id="calendar-anchor",
                                date=hoy(),
                                display_format="DD/MM/YYYY",
                            ),
                            md=4,
                        ),
                        dbc.Col(
                            dbc.Button(
                                "Hoy",
                                id="calendar-today",
                                color="secondary",
                                outline=True,
                                size="sm",
                            ),
                            md=3,
                        ),
                    ],
                    className="g-2 mb-3",
                ),
                html.Div(id="calendar-content"),
            ]
        ),
    ]


def page_optimization():
    return [
        title(
            "Planificación de jornada",
            "Propón una lista de visitas según prioridad y disponibilidad. No se reserva sin confirmación.",
        ),
        panel(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                dbc.Label("Fecha"),
                                dcc.DatePickerSingle(
                                    id="opt-date",
                                    date=hoy() + timedelta(days=1),
                                    display_format="DD/MM/YYYY",
                                ),
                            ],
                            md=3,
                        ),
                        dbc.Col(
                            [
                                dbc.Label("Inicio del bloque"),
                                dbc.Input(id="opt-start", type="time", value="09:00"),
                            ],
                            md=3,
                        ),
                        dbc.Col(
                            [
                                dbc.Label("Fin del bloque"),
                                dbc.Input(id="opt-end", type="time", value="13:00"),
                            ],
                            md=3,
                        ),
                        dbc.Col(
                            [
                                dbc.Label("Duración (min)"),
                                dbc.Input(
                                    id="opt-duration",
                                    type="number",
                                    min=30,
                                    max=240,
                                    step=15,
                                    value=90,
                                ),
                            ],
                            md=3,
                        ),
                    ],
                    className="g-2",
                ),
                dbc.Button(
                    "Proponer jornada", id="opt-run", color="success", className="mt-3"
                ),
                html.Div(id="opt-results", className="mt-3"),
            ]
        ),
    ]


def plan(d, start, end, duration):
    try:
        d = to_date(d)
        s = minutes(start)
        e = minutes(end)
        dur = int(duration)
        if not d or d < hoy() or d.weekday() >= 5 or not 30 <= dur <= 240 or e <= s:
            raise ValueError("Revisa fecha, bloque y duración.")
        a = read("agenda")
        booked = set(
            a.loc[
                a.estado.isin(["Confirmada", "Agendada"])
                & a.fecha.astype(str).str[:10].ge(str(hoy())),
                "id_cliente",
            ]
        )
        c = cartera()
        c = c[c.n_alertas.gt(0) & ~c.id_cliente.isin(booked)]
        latest = (
            read("contactos")
            .sort_values(["fecha", "id_contacto"])
            .drop_duplicates("id_cliente", keep="last")
            .set_index("id_cliente")["respuesta"]
        )
        # No recomendar clientes que rechazaron la última solicitud.
        c = c[~c.id_cliente.map(latest).eq("Rechazada")]
        slots = []
        with connection() as con:
            t = s
            while t + dur <= e:
                try:
                    check_slot(con, d, hhmm(t), dur)
                    slots.append(t)
                    t += dur + 30
                except ValueError:
                    t += 15
        rows = []
        for r, t in zip(c.itertuples(), slots):
            key = f"{r.id_cliente}|{d}|{hhmm(t)}|{dur}"
            rows.append(
                [
                    hhmm(t),
                    hhmm(t + dur),
                    r.nombre_completo,
                    r.comuna,
                    badge(r.nivel),
                    opener("schedule", key, "Coordinar visita", outline=True),
                ]
            )
        return [
            html.P(
                f"{len(rows)} propuestas · intervalo de 30 minutos entre propuestas; no se calcula una ruta.",
                className="muted",
            ),
            table(["Inicio", "Fin", "Cliente", "Comuna", "Prioridad", "Acción"], rows)
            if rows
            else empty("No hay candidatos o bloques disponibles."),
        ]
    except (ValueError, TypeError) as ex:
        return dbc.Alert(str(ex), color="warning")


def page_results():
    m = read("monitoreo")
    v = m[m.energia_observada_kwh.notna()].copy()
    v["mes"] = v.fecha.astype(str).str[:7]
    g = v.groupby("mes", as_index=False)[
        ["energia_esperada_kwh", "energia_observada_kwh"]
    ].sum()
    fig = go.Figure(
        [
            go.Bar(
                x=g.mes,
                y=g.energia_esperada_kwh,
                name="Esperada comparable",
                marker_color="#d9a441",
            ),
            go.Bar(
                x=g.mes, y=g.energia_observada_kwh, name="Observada", marker_color=GREEN
            ),
        ]
    )
    fig.update_layout(barmode="group")
    fig.update_yaxes(title="kWh")
    ag = read("agenda")
    ag["mes"] = ag.fecha.astype(str).str[:7]
    gr = ag.groupby(["mes", "estado"]).size().reset_index(name="visitas")
    visits = px.bar(
        gr,
        x="mes",
        y="visitas",
        color="estado",
        barmode="stack",
        color_discrete_map={
            "Realizada": GREEN,
            "Confirmada": "#4383b8",
            "Cancelada": "#a5aeb0",
        },
    )
    total = v.energia_esperada_kwh.sum()
    gap = 100 * (1 - v.energia_observada_kwh.sum() / total) if total > 0 else None
    return [
        title(
            "Resultados", "Indicadores del escenario sintético y actividad del técnico."
        ),
        dbc.Row(
            [
                kpi(
                    "Generación observada",
                    fmt(v.energia_observada_kwh.sum(), 0, " kWh"),
                ),
                kpi("Pérdida comparable", fmt(gap, 1, " %")),
                kpi(
                    "Cobertura", fmt(100 * len(v) / len(m) if len(m) else None, 2, " %")
                ),
                kpi("Visitas realizadas", int(ag.estado.eq("Realizada").sum())),
            ],
            className="g-3 mb-3",
        ),
        panel(
            [
                html.H5("Producción mensual"),
                dcc.Graph(figure=stylefig(fig, 360)),
                html.Small(
                    "Comparación solo en registros con observación disponible.",
                    className="muted",
                ),
            ],
            "mb-3",
        ),
        panel(
            [
                html.H5("Actividad de visitas por mes"),
                dcc.Graph(figure=stylefig(visits, 330)),
            ]
        ),
    ]


# ---------- Ventanas modales ----------
def nav_back(cid):
    return opener(
        "client", f"{cid}|back-modal", "← Volver a la ficha", "secondary", outline=True
    )


def client_modal(cid):
    c = cartera()
    r = c[c.id_cliente.eq(cid)]
    if r.empty:
        raise ValueError("Cliente no encontrado.")
    r = r.iloc[0]
    iid = r["id_instalacion"]
    b = read("bitacora")
    b = b[b.id_cliente.eq(cid)].sort_values(["fecha", "id_evento"], ascending=False)
    a = alert_view()
    a = a[a.id_cliente.eq(cid) & a.estado.eq("Activa")]
    ag = read("agenda")
    ag = ag[ag.id_cliente.eq(cid)].sort_values(["fecha", "hora"], ascending=False)

    def info(label, value):
        return dbc.Col(
            html.Div(
                [html.Small(label, className="muted d-block"), html.Strong(value)]
            ),
            xs=6,
            md=4,
            className="mb-3",
        )

    attrs = [
        ("Cliente", cid),
        ("Instalación", iid),
        ("Comuna", txt(r.get("comuna"))),
        ("Paneles", txt(r.get("cantidad_paneles"))),
        ("Modelo de panel", txt(r.get("modelo_panel"))),
        ("Inversor", txt(r.get("modelo_inversor"))),
        ("Potencia DC", fmt(r.get("potencia_dc_kwp"), 2, " kWp")),
        ("Potencia AC", fmt(r.get("potencia_ac_kw"), 2, " kW")),
        ("Potencia instalada", fmt(r.get("potencia_instalacion_kw"), 2, " kW")),
        ("Orientación", txt(r.get("orientacion"))),
        ("Inclinación", fmt(r.get("inclinacion_grados"), 0, "°")),
        ("Antigüedad", fmt(r.get("antiguedad_meses"), 1, " meses")),
        ("Fecha instalación", txt(r.get("fecha_instalacion"))),
        ("Última mantención", txt(r.get("ultima_mantencion"))),
        ("Próxima preventiva", txt(r.get("proxima_preventiva"))),
        ("Estado preventivo", txt(r.get("estado_preventivo"))),
        ("Correo", txt(r.get("correo"))),
        ("Teléfono", txt(r.get("telefono"))),
    ]
    actions = html.Div(
        [
            opener("edit", cid, "Editar contacto", outline=True),
            opener("note", cid, "＋ Agregar nota", "success"),
            opener("maintenance", cid, "Registrar mantención", "success", outline=True),
            opener(
                "schedule",
                f"{cid}|{hoy()}|09:00|90|ficha",
                "Agendar visita",
                outline=True,
            ),
            opener(
                "contact", f"{cid}|WhatsApp||ficha", "WhatsApp", "success", outline=True
            ),
            opener("contact", f"{cid}|Correo||ficha", "Correo", outline=True),
        ],
        className="d-flex flex-wrap gap-2 mb-3",
    )
    history = (
        html.Div(
            [
                html.Div(
                    [
                        html.Small(
                            f"{txt(x.fecha)} · {x.categoria}", className="muted"
                        ),
                        html.H6(x.titulo, className="mt-1 mb-1"),
                        html.P(txt(x.detalle, ""), className="mb-1"),
                        html.Small(txt(x.id_origen, ""), className="muted"),
                    ],
                    className="timeline-event",
                )
                for x in b.itertuples()
            ],
            className="timeline",
        )
        if len(b)
        else empty()
    )
    visits = (
        table(
            ["Fecha", "Hora", "Estado", "Motivo"],
            [[x.fecha, x.hora, x.estado, x.motivo] for x in ag.itertuples()],
        )
        if len(ag)
        else empty()
    )
    alerts = (
        table(
            ["Tipo", "Prioridad", "Gestión"],
            [
                [
                    x.tipo_alerta,
                    badge(x.prioridad),
                    opener("alert", f"{x.id_alerta}|ficha", x.gestion, outline=True),
                ]
                for x in a.itertuples()
            ],
        )
        if len(a)
        else empty("Sin alertas activas.")
    )
    tabs = dbc.Tabs(
        [
            dbc.Tab(
                [
                    dbc.Row([info(k, v) for k, v in attrs], className="mt-3"),
                    html.Small(
                        "Datos de demostración. No identifican a los habitantes reales.",
                        className="muted",
                    ),
                ],
                label="Ficha técnica",
            ),
            dbc.Tab(
                [
                    dcc.Graph(figure=energy_fig(iid)),
                    html.Small(
                        "Producción observada sintética; una interrupción de la línea indica datos faltantes.",
                        className="muted",
                    ),
                ],
                label="Monitoreo",
            ),
            dbc.Tab(history, label=f"Bitácora ({len(b)})"),
            dbc.Tab(alerts, label=f"Alertas ({len(a)})"),
            dbc.Tab(visits, label="Visitas"),
        ]
    )
    return [
        html.Div(
            [
                html.Span(f"{cid} · {txt(r.get('comuna'))}", className="muted"),
                badge(r["nivel"]),
            ],
            className="d-flex justify-content-between mb-3",
        ),
        actions,
        tabs,
    ]


def render_modal_content(context):
    if not context:
        return "", []
    kind = context["kind"]
    key = context["key"]
    parts = key.split("|")
    first = parts[0]
    if kind == "client":
        return get_client(first)["nombre_completo"], client_modal(first)
    if kind == "add":
        return "Gestión de clientes · Nueva instalación", [
            html.P(
                "Registra una instalación adicional. No se inventarán mediciones históricas para un nuevo cliente.",
                className="muted",
            ),
            dbc.Row(
                [
                    dbc.Col(field("name", "Nombre completo"), md=6),
                    dbc.Col(field("comuna", "Comuna"), md=6),
                    dbc.Col(field("email", "Correo de demostración"), md=6),
                    dbc.Col(field("phone", "Teléfono de demostración"), md=6),
                    dbc.Col(
                        field(
                            "panels", "Cantidad de paneles", 12, "number", min=1, step=1
                        ),
                        md=4,
                    ),
                    dbc.Col(
                        field(
                            "power",
                            "Potencia instalada (kW)",
                            5,
                            "number",
                            min=0.1,
                            step=0.1,
                        ),
                        md=4,
                    ),
                    dbc.Col(
                        field(
                            "install-date", "Fecha de instalación", str(hoy()), "date"
                        ),
                        md=4,
                    ),
                    dbc.Col(
                        field("lat", "Latitud (opcional)", None, "number", step="any"),
                        md=6,
                    ),
                    dbc.Col(
                        field("lon", "Longitud (opcional)", None, "number", step="any"),
                        md=6,
                    ),
                ],
                className="g-2",
            ),
            action("add", "new", "Guardar cliente", "success"),
        ]
    if kind == "edit":
        c = get_client(first)
        return "Editar datos de contacto", [
            field("name", "Nombre completo", c["nombre_completo"]),
            field("email", "Correo", c["correo"]),
            field("phone", "Teléfono", c["telefono"]),
            html.Div(
                [nav_back(first), action("edit", first, "Guardar cambios", "success")],
                className="d-flex gap-2",
            ),
        ]
    if kind == "note":
        return "Agregar nota técnica", [
            html.P(get_client(first)["nombre_completo"]),
            field("note-title", "Título", "Observación técnica"),
            field("note", "Nota", typ="textarea", rows=5),
            html.Div(
                [nav_back(first), action("note", first, "Guardar nota", "success")],
                className="d-flex gap-2",
            ),
        ]
    if kind == "maintenance":
        vid = parts[1] if len(parts) > 1 else None
        default_date = str(hoy())
        if vid:
            a = read("agenda")
            default_date = str(a.loc[a.id_visita.eq(vid), "fecha"].iloc[0])[:10]
        return "Registrar mantención", [
            html.P(get_client(first)["nombre_completo"]),
            field(
                "maint-kind",
                "Tipo",
                "Preventivo",
                options=options(["Preventivo", "Correctivo"]),
            ),
            field("maint-date", "Fecha", default_date, "date"),
            field("diagnostic", "Diagnóstico", typ="textarea", rows=2),
            field("work", "Trabajos realizados", typ="textarea", rows=3),
            field("note", "Nota técnica", typ="textarea", rows=2),
            field(
                "clean",
                "¿Se limpiaron los paneles?",
                "No",
                options=options(["No", "Sí"]),
            ),
            html.Div(
                [
                    nav_back(first),
                    action("maintenance", key, "Guardar intervención", "success"),
                ],
                className="d-flex gap-2",
            ),
        ]
    if kind == "alert":
        a = alert_view()
        r = a[a.id_alerta.eq(first)].iloc[0]
        cid = r.id_cliente
        return "Gestión de alerta", [
            html.H5(r.tipo_alerta),
            html.P(f"{r.nombre_completo} · {r.fecha_deteccion}"),
            badge(r.prioridad),
            html.P(txt(r.descripcion), className="mt-2"),
            html.P(
                f"Detección: {r.estado}. La gestión manual no altera la señal energética histórica.",
                className="muted",
            ),
            field(
                "alert-status",
                "Estado de gestión",
                r.gestion,
                options=options(["Pendiente", "En revisión", "Atendida"]),
            ),
            field("note", "Nota de seguimiento", txt(r.nota, ""), "textarea", rows=3),
            html.Div(
                [
                    action("alert", first, "Guardar gestión", "success"),
                    opener(
                        "contact",
                        f"{cid}|WhatsApp|{first}|alerta",
                        "WhatsApp",
                        "success",
                        outline=True,
                    ),
                    opener(
                        "contact",
                        f"{cid}|Correo|{first}|alerta",
                        "Correo",
                        outline=True,
                    ),
                    nav_back(cid),
                ],
                className="d-flex flex-wrap gap-2",
            ),
        ]
    if kind == "contact":
        cid = first
        channel = parts[1] if len(parts) > 1 else "WhatsApp"
        aid = parts[2] if len(parts) > 2 and parts[2] else None
        c = get_client(cid)
        message = f"Hola, {c['nombre_completo']}. Somos Solar Manager. Queremos coordinar una visita técnica a su instalación. ¿Podría confirmar su disponibilidad para el {hoy() + timedelta(days=1):%d/%m/%Y} a las 09:00? Gracias."
        return f"Contacto por {channel}", [
            dbc.Alert(
                "Modo demostración: los contactos son ficticios. Puedes copiar el mensaje, pero no se enviará ni se recibirá una respuesta real.",
                color="info",
            ),
            html.P(
                f"{c['nombre_completo']} · {txt(c['correo'] if channel == 'Correo' else c['telefono'])}"
            ),
            dbc.Row(
                [
                    dbc.Col(
                        field(
                            "contact-date",
                            "Fecha propuesta",
                            str(hoy() + timedelta(days=1)),
                            "date",
                        ),
                        md=6,
                    ),
                    dbc.Col(
                        field("contact-time", "Hora propuesta", "09:00", "time"), md=6
                    ),
                ],
                className="g-2",
            ),
            html.Div(
                [
                    html.Label("Mensaje de ejemplo", className="fw-semibold"),
                    dcc.Clipboard(
                        target_id="draft-text",
                        title="Copiar mensaje",
                        style={"float": "right", "cursor": "pointer"},
                    ),
                    html.Pre(message, id="draft-text", className="draft"),
                ]
            ),
            field(
                "contact-response",
                "Respuesta registrada",
                "Sin respuesta",
                options=options(
                    ["Sin respuesta", "Aceptada", "Rechazada", "Postergada"]
                ),
            ),
            field("note", "Observación", typ="textarea", rows=2),
            html.Small(
                "Si registras Aceptada se confirma una visita de 90 minutos, solo si el bloque está libre.",
                className="muted d-block mb-2",
            ),
            html.Div(
                [
                    nav_back(cid),
                    action("contact", key, "Registrar respuesta", "success"),
                ],
                className="d-flex gap-2",
            ),
        ]
    if kind == "day":
        d = to_date(first)
        a = day_agenda(d)
        occupied = a[a.estado.isin(["Confirmada", "Agendada", "Realizada"])]
        blocks = []
        for h in HORARIOS:
            free = True
            s = minutes(h)
            for r in occupied.itertuples():
                t = minutes(r.hora)
                free = free and not (s < t + int(r.duracion_min) and s + 90 > t)
            if d < hoy() or d.weekday() >= 5:
                free = False
            blocks.append(
                dbc.Col(
                    panel(
                        [
                            html.Strong(h),
                            html.Div(
                                "Disponible" if free else "No disponible",
                                className="small muted",
                            ),
                            opener(
                                "schedule",
                                f"day|{d}|{h}|90",
                                "Agendar",
                                "success",
                                disabled=not free,
                            ),
                        ],
                        "slot",
                    ),
                    xs=6,
                    md=3,
                )
            )
        return f"Agenda · {d:%d/%m/%Y}", [
            dbc.Row(blocks, className="g-2 mb-3"),
            html.Div(
                [
                    html.H5("Visitas del día"),
                    opener(
                        "schedule",
                        f"day|{d}|09:00|90|manual",
                        "＋ Agendar otro horario",
                        "success",
                        disabled=d < hoy() or d.weekday() >= 5,
                    ),
                ],
                className="d-flex justify-content-between mb-2",
            ),
            day_rows(d),
        ]
    if kind == "schedule":
        cid = None if first == "day" else first
        d = parts[1] if len(parts) > 1 else str(hoy())
        h = parts[2] if len(parts) > 2 else "09:00"
        duration = int(parts[3]) if len(parts) > 3 else 90
        return "Agendar visita", [
            field(
                "schedule-client",
                "Cliente",
                cid or (client_options()[0]["value"] if client_options() else None),
                options=client_options(),
            ),
            dbc.Row(
                [
                    dbc.Col(field("schedule-date", "Fecha", d, "date"), md=4),
                    dbc.Col(field("schedule-time", "Hora", h, "time"), md=4),
                    dbc.Col(
                        field(
                            "schedule-duration",
                            "Duración (min)",
                            duration,
                            "number",
                            min=30,
                            step=15,
                        ),
                        md=4,
                    ),
                ],
                className="g-2",
            ),
            field("schedule-motive", "Motivo", "Visita técnica"),
            field(
                "schedule-confirm",
                "¿El cliente confirmó la visita?",
                "No",
                options=options(["No", "Sí"]),
            ),
            field("note", "Nota", typ="textarea", rows=2),
            html.Small(
                "No se ocupará el bloque si el cliente aún no ha confirmado. Se comprueba el solapamiento con otras visitas.",
                className="muted d-block mb-2",
            ),
            html.Div(
                [
                    opener("day", f"{d}|back-modal", "← Ver día", outline=True),
                    action("schedule", key, "Confirmar y agendar", "success"),
                ],
                className="d-flex gap-2",
            ),
        ]
    if kind in ["reschedule", "cancel"]:
        a = read("agenda")
        r = a[a.id_visita.eq(first)].iloc[0]
        d = str(r.fecha)[:10]
        common = [
            html.P(
                f"{get_client(r.id_cliente)['nombre_completo']} · {d} · {r.hora} · {r.duracion_min} min"
            )
        ]
        if kind == "reschedule":
            common += [
                field("schedule-date", "Nueva fecha", d, "date"),
                field("schedule-time", "Nueva hora", r.hora, "time"),
            ]
        else:
            common += [
                dbc.Alert(
                    "La visita quedará en el historial como cancelada. El horario quedará libre.",
                    color="warning",
                )
            ]
        common += [
            html.Div(
                [
                    opener("day", f"{d}|back-modal", "← Ver día", outline=True),
                    action(
                        kind,
                        first,
                        "Guardar nueva fecha y hora"
                        if kind == "reschedule"
                        else "Confirmar cancelación",
                        "success" if kind == "reschedule" else "danger",
                    ),
                ],
                className="d-flex gap-2",
            )
        ]
        return (
            "Reagendar visita" if kind == "reschedule" else "Cancelar visita"
        ), common
    raise ValueError("Ventana desconocida.")


PAGES = {
    "Inicio": page_home,
    "Clientes": page_clients,
    "Mapa": page_map,
    "Diagnóstico": page_diagnostic,
    "Monitoreo": page_monitor,
    "Alertas": page_alerts,
    "Solicitudes": page_requests,
    "Optimización": page_optimization,
    "Calendario": page_calendar,
    "Resultados": page_results,
}
ICONS = {
    "Inicio": "⌂",
    "Clientes": "♙",
    "Mapa": "⌖",
    "Diagnóstico": "▥",
    "Monitoreo": "↗",
    "Alertas": "!",
    "Solicitudes": "✉",
    "Optimización": "⌁",
    "Calendario": "▦",
    "Resultados": "▤",
}

app.layout = html.Div(
    [
        dcc.Store(id="revision", data=0),
        dcc.Store(id="modal-context"),
        dbc.Row(
            [
                dbc.Col(
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Span("☀", className="brand-sun"),
                                    html.Div(
                                        [
                                            html.H4("Solar Manager", className="mb-0"),
                                            html.Small(
                                                "Gestión fotovoltaica",
                                                className="muted",
                                            ),
                                        ]
                                    ),
                                ],
                                className="brand",
                            ),
                            dcc.RadioItems(
                                id="page",
                                options=[
                                    {
                                        "label": html.Span(
                                            [
                                                html.Span(
                                                    ICONS[k], className="nav-symbol"
                                                ),
                                                k,
                                            ]
                                        ),
                                        "value": k,
                                    }
                                    for k in PAGES
                                ],
                                value="Inicio",
                                className="nav-menu",
                                inputClassName="nav-radio",
                                labelClassName="nav-label",
                            ),
                            html.Div(
                                "Escenario sintético · UV", className="sidebar-foot"
                            ),
                        ],
                        className="sidebar",
                    ),
                    xs=12,
                    md=3,
                    lg=2,
                ),
                dbc.Col(
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Div("Solar Manager", className="topbrand"),
                                    html.Span(
                                        "Demostración · 01/12/2026",
                                        className="demo-tag",
                                    ),
                                ],
                                className="topbar",
                            ),
                            html.Div(id="page-body", className="main-body"),
                        ],
                        className="main-area",
                    ),
                    xs=12,
                    md=9,
                    lg=10,
                ),
            ],
            className="g-0",
        ),
        dbc.Modal(
            [
                dbc.ModalHeader(dbc.ModalTitle(id="modal-title"), close_button=False),
                dbc.ModalBody(
                    [html.Div(id="modal-feedback"), html.Div(id="modal-body")]
                ),
                dbc.ModalFooter(
                    dbc.Button(
                        "Cerrar",
                        id="close-modal",
                        color="secondary",
                        outline=True,
                        n_clicks=0,
                    )
                ),
            ],
            id="detail-modal",
            size="xl",
            is_open=False,
            scrollable=True,
            backdrop="static",
            keyboard=False,
        ),
    ],
    className="app-shell",
)


@app.callback(
    Output("page-body", "children"), Input("page", "value"), Input("revision", "data")
)
def render_page(page, revision):
    return PAGES.get(page, page_home)()


@app.callback(
    Output("client-list", "children"),
    Input("client-search", "value"),
    Input("client-town", "value"),
)
def filter_clients(search, town):
    return client_list(search, town)


@app.callback(
    Output("monitor-content", "children"),
    Input("monitor-client", "value"),
    Input("monitor-range", "start_date"),
    Input("monitor-range", "end_date"),
)
def filter_monitor(cid, start, end):
    return monitor_content(cid, start, end)


@app.callback(
    Output("map-content", "children"),
    Input("map-town", "value"),
    Input("map-level", "value"),
)
def filter_map(town, level):
    return map_content(town, level)


@app.callback(
    Output("alert-list", "children"),
    Input("alert-filter", "value"),
    Input("alert-origin", "value"),
    Input("alert-level", "value"),
)
def filter_alerts(status, origin, level):
    return alerts_content(status, origin, level)


@app.callback(
    Output("calendar-content", "children"),
    Input("calendar-mode", "value"),
    Input("calendar-anchor", "date"),
)
def filter_calendar(mode, anchor):
    return calendar_content(mode, anchor)


@app.callback(
    Output("calendar-anchor", "date"),
    Input("calendar-today", "n_clicks"),
    prevent_initial_call=True,
)
def calendar_today(n):
    return str(hoy()) if n else no_update


@app.callback(
    Output("opt-results", "children"),
    Input("opt-run", "n_clicks"),
    State("opt-date", "date"),
    State("opt-start", "value"),
    State("opt-end", "value"),
    State("opt-duration", "value"),
    prevent_initial_call=True,
)
def optimize(n, d, s, e, dur):
    return plan(d, s, e, dur) if n else no_update


@app.callback(
    Output("draft-text", "children"),
    Input({"type": "field", "name": "contact-date"}, "value"),
    Input({"type": "field", "name": "contact-time"}, "value"),
    State("modal-context", "data"),
)
def update_draft(d, h, context):
    if not context or context["kind"] != "contact":
        return no_update
    c = get_client(context["key"].split("|")[0])
    day = to_date(d)
    return (
        f"Hola, {c['nombre_completo']}. Somos Solar Manager. Queremos coordinar una visita técnica a su instalación. ¿Podría confirmar su disponibilidad para el {day:%d/%m/%Y} a las {h}? Gracias."
        if day and h
        else "Selecciona fecha y hora para preparar el mensaje."
    )


@app.callback(
    Output("detail-modal", "is_open"),
    Output("modal-title", "children"),
    Output("modal-body", "children"),
    Input("modal-context", "data"),
    Input("revision", "data"),
)
def show_modal(context, revision):
    if not context:
        return False, "", []
    try:
        t, b = render_modal_content(context)
        return True, t, b
    except (ValueError, KeyError, IndexError) as exc:
        return True, "Aviso", dbc.Alert(str(exc), color="warning")


@app.callback(
    Output("modal-context", "data"),
    Output("revision", "data"),
    Output("modal-feedback", "children"),
    Input({"type": "open-modal", "kind": ALL, "key": ALL}, "n_clicks"),
    Input({"type": "action", "kind": ALL, "key": ALL}, "n_clicks"),
    Input("close-modal", "n_clicks"),
    State({"type": "field", "name": ALL}, "id"),
    State({"type": "field", "name": ALL}, "value"),
    State("modal-context", "data"),
    State("revision", "data"),
    prevent_initial_call=True,
)
def modal_actions(
    open_clicks, action_clicks, close_clicks, field_ids, field_values, context, rev
):
    trigger = ctx.triggered_id
    if trigger == "close-modal":
        return None, no_update, ""
    if not isinstance(trigger, dict):
        return no_update, no_update, no_update
    # Una actualización del layout también cambia el conjunto de IDs dinámicos.
    # Solo se procesa un clic verdadero del botón correspondiente.
    group = ctx.inputs_list[0 if trigger.get("type") == "open-modal" else 1]
    if not any(x.get("id") == trigger and x.get("value", 0) for x in group):
        return no_update, no_update, no_update
    kind = trigger.get("kind")
    key = str(trigger.get("key"))
    parts = key.split("|")
    first = parts[0]
    if trigger.get("type") == "open-modal":
        return {"kind": kind, "key": key}, no_update, ""
    f = {x["name"]: v for x, v in zip(field_ids, field_values)}

    def next_context(k, v):
        return {"kind": k, "key": str(v)}

    try:
        with connection() as con:
            # Serializa escrituras y validación de horarios.
            con.execute("BEGIN IMMEDIATE")
            newcontext = no_update
            message = "Cambios guardados."
            if kind == "add":
                cid = add_client(con, f)
                newcontext = next_context("client", cid)
                message = f"Cliente {cid} creado correctamente."
            elif kind == "edit":
                c = get_client(first, con)
                name = str(f.get("name") or "").strip()
                if not name:
                    raise ValueError("Indica un nombre.")
                con.execute(
                    "UPDATE clientes SET nombre_completo=?,correo=?,telefono=? WHERE id_cliente=?",
                    (name, f.get("email") or "", f.get("phone") or "", first),
                )
                event(
                    con,
                    first,
                    c["id_instalacion"],
                    hoy(),
                    "Cliente",
                    "Datos de contacto actualizados",
                    "Registro modificado por el técnico.",
                )
                newcontext = next_context("client", first)
            elif kind == "note":
                c = get_client(first, con)
                note = str(f.get("note") or "").strip()
                if not note:
                    raise ValueError("Escribe una nota.")
                event(
                    con,
                    first,
                    c["id_instalacion"],
                    hoy(),
                    "Nota técnica",
                    str(f.get("note-title") or "Observación técnica"),
                    note,
                )
                newcontext = next_context("client", first)
                message = "Nota agregada a la bitácora."
            elif kind == "maintenance":
                mid = register_maintenance(
                    con,
                    first,
                    f.get("maint-kind"),
                    f.get("maint-date"),
                    f.get("diagnostic"),
                    f.get("work"),
                    f.get("note"),
                    f.get("clean") == "Sí",
                    parts[1] if len(parts) > 1 else None,
                )
                newcontext = next_context("client", first)
                message = f"Mantención {mid} registrada. Estado preventivo actualizado."
            elif kind == "alert":
                a = con.execute(
                    "SELECT * FROM alertas WHERE id_alerta=?", (first,)
                ).fetchone()
                status = f.get("alert-status")
                if not a or status not in ["Pendiente", "En revisión", "Atendida"]:
                    raise ValueError("Selecciona una gestión válida.")
                note = f.get("note") or ""
                con.execute(
                    "INSERT INTO gestion_alertas VALUES (?,?,?,?) ON CONFLICT(id_alerta) DO UPDATE SET gestion=excluded.gestion,fecha=excluded.fecha,nota=excluded.nota",
                    (first, status, str(hoy()), note),
                )
                event(
                    con,
                    a["id_cliente"],
                    a["id_instalacion"],
                    hoy(),
                    "Gestión de alerta",
                    a["tipo_alerta"],
                    f"{status}. {note}",
                    first,
                )
                message = "Gestión registrada; se conserva el estado de detección."
                newcontext = next_context("client", a["id_cliente"])
            elif kind == "contact":
                coid, vid = register_contact(
                    con,
                    first,
                    parts[1],
                    f.get("contact-response"),
                    f.get("contact-date"),
                    f.get("contact-time"),
                    f.get("note"),
                    parts[2] if len(parts) > 2 and parts[2] else None,
                )
                message = f"Contacto simulado {coid} registrado." + (
                    f" Visita {vid} confirmada." if vid else ""
                )
                newcontext = next_context("client", first)
            elif kind == "schedule":
                if f.get("schedule-confirm") != "Sí":
                    raise ValueError("Registra primero la confirmación del cliente.")
                vid = book(
                    con,
                    f.get("schedule-client"),
                    f.get("schedule-date"),
                    f.get("schedule-time"),
                    f.get("schedule-duration"),
                    f.get("schedule-motive") or "Visita técnica",
                    note=f.get("note") or "Confirmación registrada por el técnico.",
                )
                message = f"Visita {vid} confirmada."
                newcontext = next_context("day", f.get("schedule-date"))
            elif kind in ["cancel", "reschedule"]:
                r = con.execute(
                    "SELECT fecha FROM agenda WHERE id_visita=?", (first,)
                ).fetchone()
                if not r:
                    raise ValueError("Visita no encontrada.")
                visit_change(
                    con, first, kind, f.get("schedule-date"), f.get("schedule-time")
                )
                newcontext = next_context(
                    "day",
                    f.get("schedule-date")
                    if kind == "reschedule"
                    else str(r["fecha"])[:10],
                )
                message = (
                    "Visita reprogramada."
                    if kind == "reschedule"
                    else "Visita cancelada. Bloque liberado."
                )
            else:
                raise ValueError("Acción desconocida.")
        return (
            newcontext,
            (rev or 0) + 1,
            dbc.Alert(message, color="success", className="mb-3"),
        )
    except (ValueError, TypeError, sqlite3.Error) as exc:
        return (
            no_update,
            no_update,
            dbc.Alert(str(exc), color="warning", className="mb-3"),
        )


# ---------- Estilos internos (se pueden mover a assets/ más adelante) ----------
app.index_string = """<!DOCTYPE html><html lang="es"><head>{%metas%}<title>{%title%}</title>{%favicon%}{%css%}
<style>
:root{--green:#16845b;--deep:#164d3a;--bg:#f3f7f5;--line:#dce7e1;--muted:#65776e}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:#24352c;font-family:Segoe UI,Arial,sans-serif}.app-shell{min-height:100vh}.sidebar{background:#fff;border-right:1px solid var(--line);min-height:100vh;padding:25px 14px;position:sticky;top:0;display:flex;flex-direction:column}.brand{display:flex;gap:10px;align-items:center;margin-bottom:30px}.brand h4{font-size:17px;font-weight:750;color:var(--deep)}.brand-sun{color:#e0aa35;font-size:34px}.muted{color:var(--muted)}.nav-menu{display:flex;flex-direction:column;gap:5px}.nav-radio{position:absolute;opacity:0;width:1px;height:1px}.nav-label{display:block;padding:11px 12px;border-radius:8px;cursor:pointer;font-size:14px;font-weight:600;color:#486255}.nav-label:hover{background:#edf5f0}.nav-label:has(input:checked){background:#deeee4;color:#126c4c}.nav-symbol{display:inline-block;width:24px;font-size:19px}.sidebar-foot{margin-top:auto;color:var(--muted);font-size:12px;padding:25px 8px 0}.main-area{min-height:100vh}.topbar{display:flex;align-items:center;justify-content:space-between;padding:17px 26px;background:#fff;border-bottom:1px solid var(--line)}.topbrand{font-weight:700;color:var(--deep)}.demo-tag{background:#edf5f0;color:#47715c;font-size:12px;padding:7px 10px;border-radius:18px}.main-body{padding:24px;max-width:1600px;margin:auto}.panel{background:#fff;border:1px solid var(--line);border-radius:12px;padding:17px;box-shadow:0 2px 6px #123a2710;height:auto}.kpi{font-size:29px;font-weight:750;color:var(--deep);line-height:1.2;margin:7px 0}.status{color:white;display:inline-block;padding:4px 10px;border-radius:20px;font-size:12px;font-weight:650;white-space:nowrap}.table{font-size:13px;--bs-table-bg:transparent;--bs-table-hover-bg:#f2f7f3}.table thead th{color:#557062;background:#f0f6f2;font-size:12px;font-weight:650;white-space:nowrap}.table td,.table th{padding:10px 8px!important}.btn-success{--bs-btn-bg:#16845b;--bs-btn-border-color:#16845b;--bs-btn-hover-bg:#116344;--bs-btn-hover-border-color:#116344}.btn-link{color:#146b4b;text-decoration:none}.calendar-grid{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:5px;margin-bottom:5px}.weekday{text-align:center;font-weight:600;color:var(--muted);font-size:12px;padding:6px}.day-cell{min-height:112px;text-align:left;padding:8px;background:#fff;color:#24352c;border:1px solid var(--line);border-radius:8px;overflow:hidden;vertical-align:top;display:flex;flex-direction:column;gap:4px;cursor:pointer}.day-cell:hover{background:#edf5f0;border-color:var(--green)}.current-day{border:2px solid var(--green)}.other-month{opacity:.45}.day-event{background:#e3f1e8;border-left:3px solid #16845b;border-radius:3px;font-size:11px;padding:4px;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.cancelled{background:#f0f0f0;border-left-color:#999;text-decoration:line-through}.timeline{border-left:2px solid #c7e3d3;margin:20px 8px;padding-left:19px}.timeline-event{position:relative;background:#f5f9f6;border:1px solid var(--line);border-radius:8px;margin:0 0 12px;padding:12px}.timeline-event:before{content:'';position:absolute;left:-26px;top:18px;width:12px;height:12px;border-radius:50%;background:#16845b;border:2px solid white}.timeline-event p{white-space:pre-wrap}.draft{white-space:pre-wrap;background:#f3f7f5;padding:14px;border:1px solid var(--line);border-radius:8px;font-family:inherit;font-size:14px}.slot{display:flex;flex-direction:column;gap:5px}.modal-content{border-radius:12px}.nav-tabs .nav-link{color:var(--deep)}@media(max-width:767px){.sidebar{min-height:auto;position:static;padding:12px}.brand{margin-bottom:10px}.nav-menu{flex-direction:row;overflow-x:auto}.nav-label{white-space:nowrap;padding:8px}.sidebar-foot{display:none}.main-body{padding:12px}.topbar{padding:12px}.day-cell{min-height:68px;padding:3px}.day-event{font-size:9px}}
</style></head><body>{%app_entry%}<footer>{%config%}{%scripts%}{%renderer%}</footer></body></html>"""

if __name__ == "__main__":
    init_db()
    print(f"Solar Manager · {DB.name} · {len(read('clientes'))} clientes")
    # Dash 2 y 3/4: usar run() cuando está disponible.
    app.run(host="127.0.0.1", port=8050, debug=False)
