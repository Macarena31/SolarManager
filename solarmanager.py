# -*- coding: utf-8 -*-
"""
SolarManager
Aplicación de gestión y optimización de mantenimiento de instalaciones solares.

Instalación:
    pip install dash dash-bootstrap-components pandas plotly

Ejecución:
    python solarmanager_estilo_solar.py

Luego abrir en el navegador: http://127.0.0.1:8050
La información se guarda localmente en solarmanager.db (SQLite).
"""

from datetime import date, datetime, timedelta
import calendar
import math
import sqlite3

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from dash import Dash, Input, Output, State, ALL, dash_table, dcc, html, ctx, no_update
import dash_bootstrap_components as dbc


# ============================================================
# 1. CONFIGURACIÓN GENERAL Y BASE DE DATOS
# ============================================================

DB_NAME = "solarmanager.db"
PURPLE = "#16845b"
DARK = "#f3f7f5"
PANEL = "#ffffff"
BORDER = "#dce7e1"
MUTED = "#64748b"

def get_connection():
    return sqlite3.connect(DB_NAME, timeout=10)

def init_db():
    with get_connection() as con:
        cur = con.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                correo TEXT,
                telefono TEXT,
                direccion TEXT,
                comuna TEXT,
                lat REAL,
                lon REAL,
                paneles INTEGER DEFAULT 0,
                potencia REAL DEFAULT 0,
                ultima_mantencion TEXT,
                perdida REAL DEFAULT 0,
                suciedad REAL DEFAULT 0,
                duracion REAL DEFAULT 1,
                costo REAL DEFAULT 0,
                estado TEXT DEFAULT 'Pendiente'
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                fecha TEXT NOT NULL,
                hora TEXT NOT NULL,
                duracion REAL DEFAULT 1,
                estado TEXT DEFAULT 'Agendada',
                notas TEXT,
                FOREIGN KEY(client_id) REFERENCES clients(id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                fecha_aviso TEXT NOT NULL,
                respuesta TEXT DEFAULT 'Sin respuesta',
                FOREIGN KEY(client_id) REFERENCES clients(id)
            )
        """)
        con.commit()

    # Cargar datos demostrativos solo cuando la base está vacía.
    with get_connection() as con:
        count = con.execute("SELECT COUNT(*) FROM clients").fetchone()[0]
        if count == 0:
            demo = [
                ("Ana Torres", "ana.torres@email.com", "+56 9 1111 1111", "Av. Los Pinos 120", "La Ligua", -32.452, -71.231, 18, 7.2, "2026-05-10", 24, 85, 2.0, 95000, "Pendiente"),
                ("Carlos Muñoz", "c.munoz@email.com", "+56 9 2222 2222", "Calle Central 45", "La Ligua", -32.466, -71.225, 12, 5.0, "2026-08-20", 12, 45, 1.5, 70000, "Pendiente"),
                ("Fernanda Rojas", "f.rojas@email.com", "+56 9 3333 3333", "Camino El Sol 890", "Papudo", -32.506, -71.447, 24, 9.6, "2026-03-15", 31, 92, 2.5, 120000, "Pendiente"),
                ("Diego Pérez", "diego.p@email.com", "+56 9 4444 4444", "Pasaje Norte 22", "Zapallar", -32.553, -71.461, 10, 4.0, "2026-09-05", 8, 30, 1.0, 60000, "Pendiente"),
                ("Camila Silva", "camila.s@email.com", "+56 9 5555 5555", "Los Aromos 330", "La Ligua", -32.438, -71.218, 16, 6.4, "2026-04-22", 27, 76, 2.0, 90000, "Pendiente"),
                ("Jorge Díaz", "jorge.d@email.com", "+56 9 6666 6666", "Ruta E-30-F km 3", "Papudo", -32.517, -71.435, 20, 8.0, "2026-07-01", 15, 58, 1.8, 85000, "Pendiente"),
                ("Valentina Soto", "v.soto@email.com", "+56 9 7777 7777", "Calle Mirador 70", "Zapallar", -32.548, -71.455, 14, 5.6, "2026-02-10", 35, 95, 2.5, 125000, "Pendiente"),
                ("Matías López", "matias.l@email.com", "+56 9 8888 8888", "Av. Costanera 510", "Papudo", -32.508, -71.443, 8, 3.2, "2026-10-01", 5, 20, 1.0, 55000, "Pendiente"),
            ]
            con.executemany("""
                INSERT INTO clients
                (nombre,correo,telefono,direccion,comuna,lat,lon,paneles,potencia,
                 ultima_mantencion,perdida,suciedad,duracion,costo,estado)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, demo)
            con.commit()

def read_clients():
    with get_connection() as con:
        return pd.read_sql_query("SELECT * FROM clients ORDER BY id", con)

def read_appointments():
    with get_connection() as con:
        return pd.read_sql_query("""
            SELECT a.*, c.nombre, c.comuna
            FROM appointments a JOIN clients c ON a.client_id=c.id
            ORDER BY a.fecha, a.hora
        """, con)

def read_requests():
    with get_connection() as con:
        return pd.read_sql_query("""
            SELECT r.*, c.nombre, c.correo
            FROM requests r JOIN clients c ON r.client_id=c.id
            ORDER BY r.id DESC
        """, con)

def priority_score(df):
    """Índice 0-100: pérdida de rendimiento, antigüedad y suciedad."""
    if df.empty:
        return df.assign(prioridad=pd.Series(dtype=float))
    today = date.today()
    last = pd.to_datetime(df["ultima_mantencion"], errors="coerce")
    days = (pd.Timestamp(today) - last).dt.days.fillna(365).clip(lower=0)
    # Escalas normalizadas para que los criterios sean comparables.
    antiguedad = (days / 365 * 100).clip(0, 100)
    perdida = pd.to_numeric(df["perdida"], errors="coerce").fillna(0).clip(0, 100)
    suciedad = pd.to_numeric(df["suciedad"], errors="coerce").fillna(0).clip(0, 100)
    result = df.copy()
    result["dias_desde_mantencion"] = days
    result["prioridad"] = (0.4 * perdida + 0.3 * antiguedad + 0.3 * suciedad).round(1)
    return result

def haversine(lat1, lon1, lat2, lon2):
    """Distancia aproximada en kilómetros entre dos coordenadas."""
    r = 6371
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))

def optimize_jobs(hours):
    """
    Selección tipo mochila 0-1 mediante programación dinámica discreta
    (resolución de 0,1 horas), seguida de una ruta voraz por vecino más cercano.
    La ruta es una heurística y no garantiza el óptimo global del TSP.
    """
    df = priority_score(read_clients())
    if df.empty:
        return df, 0.0, []
    candidates = df[df["estado"].isin(["Aceptada", "Pendiente"])].copy()
    candidates["duracion"] = pd.to_numeric(candidates["duracion"], errors="coerce").fillna(1).clip(lower=0.1)
    candidates = candidates.sort_values("prioridad", ascending=False)
    capacity = max(0, int(round(float(hours) * 10)))
    items = [(int(row.id), int(round(row.duracion * 10)), float(row.prioridad))
             for row in candidates.itertuples()]
    # DP: maximiza prioridad total sin superar las horas disponibles.
    dp = [0.0] * (capacity + 1)
    chosen = [[ ] for _ in range(capacity + 1)]
    for cid, weight, value in items:
        if weight > capacity:
            continue
        for cap in range(capacity, weight - 1, -1):
            candidate = dp[cap - weight] + value
            if candidate > dp[cap]:
                dp[cap] = candidate
                chosen[cap] = chosen[cap - weight] + [cid]
    best_cap = max(range(capacity + 1), key=lambda c: dp[c])
    selected_ids = chosen[best_cap]
    selected = candidates[candidates["id"].isin(selected_ids)].copy()

    # Ruta por vecino más cercano: punto inicial = primera instalación seleccionada.
    route = []
    if not selected.empty:
        remaining = selected.to_dict("records")
        current = remaining.pop(0)
        route.append(current)
        while remaining:
            nxt = min(remaining, key=lambda x: haversine(
                current["lat"], current["lon"], x["lat"], x["lon"]))
            remaining.remove(nxt)
            route.append(nxt)
            current = nxt
    selected = pd.DataFrame(route)
    total_hours = float(selected["duracion"].sum()) if not selected.empty else 0.0
    return selected, total_hours, route


# ============================================================
# 2. INICIALIZACIÓN Y COMPONENTES VISUALES
# ============================================================

init_db()
app = Dash(__name__, external_stylesheets=[dbc.themes.BOOTSTRAP],
           suppress_callback_exceptions=True)
app.title = "SolarManager"

def card(title, value, subtitle="", accent=PURPLE):
    return dbc.Card(
        dbc.CardBody([
            html.Div(title, className="kpi-title"),
            html.Div(value, className="kpi-value", style={"color": accent}),
            html.Div(subtitle, className="kpi-subtitle")
        ]),
        className="kpi-card h-100"
    )

def section_title(title, subtitle=None):
    return html.Div([
        html.H3(title, className="section-title"),
        html.P(subtitle, className="section-subtitle") if subtitle else None
    ])

def make_table(df, columns, table_id, editable=False, page_size=8):
    return dash_table.DataTable(
        id=table_id,
        data=df.to_dict("records"),
        columns=[{"name": label, "id": key, "editable": editable and key not in ["id"]} for key, label in columns],
        editable=editable,
        row_selectable="single",
        page_size=page_size,
        sort_action="native",
        filter_action="native",
        style_table={"overflowX": "auto"},
        style_header={"backgroundColor": "#eaf5ef", "color": "#176b4b", "fontWeight": "700",
                      "border": f"1px solid {BORDER}", "padding": "12px"},
        style_cell={"backgroundColor": PANEL, "color": "#26352e", "border": f"1px solid {BORDER}",
                    "padding": "10px", "fontFamily": "Segoe UI", "fontSize": "13px",
                    "textAlign": "left", "minWidth": "90px", "maxWidth": "220px",
                    "whiteSpace": "normal", "height": "auto"},
        style_data_conditional=[
            {"if": {"state": "selected"}, "backgroundColor": "#e4f4eb", "border": f"1px solid {PURPLE}"}
        ]
    )

def build_home():
    clients = priority_score(read_clients())
    appointments = read_appointments()
    pending = int((clients["estado"] == "Pendiente").sum()) if not clients.empty else 0
    urgent = int((clients["prioridad"] >= 70).sum()) if not clients.empty else 0
    today = date.today().isoformat()
    today_visits = int((appointments["fecha"] == today).sum()) if not appointments.empty else 0
    completed = int((appointments["estado"] == "Completada").sum()) if not appointments.empty else 0

    if not clients.empty:
        top = clients.sort_values("prioridad", ascending=False).head(6)
        fig = px.bar(top.sort_values("prioridad"), x="prioridad", y="nombre", orientation="h",
                     color="prioridad", color_continuous_scale=["#b7e4c7", "#16845b"],
                     labels={"prioridad": "Prioridad", "nombre": "Cliente"})
        fig.update_layout(template="plotly_white", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          margin=dict(l=10, r=10, t=20, b=10), coloraxis_showscale=False,
                          xaxis=dict(range=[0, 100], gridcolor=BORDER),
                          yaxis=dict(title=""))
    else:
        fig = go.Figure()
    upcoming = appointments[appointments["fecha"] >= today].head(5) if not appointments.empty else appointments
    upcoming_view = html.Div("No hay visitas próximas.", className="empty-state") if upcoming.empty else dbc.ListGroup([
        dbc.ListGroupItem([
            html.Div([
                html.Strong(row["nombre"]),
                html.Span(f'{row["fecha"]} · {row["hora"]}', className="float-end small-muted")
            ]),
            html.Div(f'{row["comuna"]} · {row["duracion"]} h · {row["estado"]}', className="small-muted")
        ], className="list-dark") for _, row in upcoming.iterrows()
    ], flush=True)

    return html.Div([
        html.Div([
            html.Div("ENERGÍA LIMPIA · PLANIFICACIÓN INTELIGENTE", className="hero-kicker"),
            html.H2("Haz que cada visita cuente", className="hero-title"),
            html.P("Organiza tus mantenciones y aprovecha mejor cada jornada solar.", className="hero-copy")
        ], className="solar-hero"),
        section_title("Panel general", "Resumen de tu cartera de instalaciones y actividades."),
        dbc.Row([
            dbc.Col(card("Instalaciones registradas", len(clients), "Clientes en la cartera"), md=3),
            dbc.Col(card("Mantenciones pendientes", pending, "Requieren planificación", "#c4b5fd"), md=3),
            dbc.Col(card("Prioridad alta", urgent, "Índice igual o superior a 70", "#f0b56b"), md=3),
            dbc.Col(card("Visitas para hoy", today_visits, f"{completed} mantenciones completadas", "#83d6b0"), md=3),
        ], className="g-3 mb-4"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Instalaciones con mayor prioridad", className="card-heading"),
                dcc.Graph(figure=fig, config={"displayModeBar": False}, style={"height": "330px"})
            ]), className="content-card"), md=7),
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Próximas visitas", className="card-heading"),
                upcoming_view
            ]), className="content-card"), md=5)
        ], className="g-3")
    ])

def build_clients():
    df = read_clients()
    cols = [("id", "ID"), ("nombre", "Cliente"), ("correo", "Correo"), ("telefono", "Teléfono"),
            ("comuna", "Comuna"), ("paneles", "Paneles"), ("potencia", "kW"),
            ("ultima_mantencion", "Última mantención"), ("estado", "Estado")]
    return html.Div([
        section_title("Gestión de clientes", "Registra instalaciones y mantén actualizada la información de contacto."),
        dbc.Card(dbc.CardBody([
            html.H5("Agregar una instalación", className="card-heading"),
            dbc.Row([
                dbc.Col([dbc.Label("Nombre del cliente"), dbc.Input(id="new-name", placeholder="Nombre y apellido")], md=4),
                dbc.Col([dbc.Label("Correo electrónico"), dbc.Input(id="new-email", type="email", placeholder="correo@ejemplo.cl")], md=4),
                dbc.Col([dbc.Label("Teléfono"), dbc.Input(id="new-phone", placeholder="+56 9 ...")], md=4),
                dbc.Col([dbc.Label("Dirección"), dbc.Input(id="new-address", placeholder="Calle y número")], md=4),
                dbc.Col([dbc.Label("Comuna"), dbc.Input(id="new-town", placeholder="Comuna")], md=4),
                dbc.Col([dbc.Label("Cantidad de paneles"), dbc.Input(id="new-panels", type="number", min=0, value=12)], md=4),
                dbc.Col([dbc.Label("Potencia (kW)"), dbc.Input(id="new-power", type="number", min=0, value=5.0, step=0.1)], md=3),
                dbc.Col([dbc.Label("Pérdida de rendimiento (%)"), dbc.Input(id="new-loss", type="number", min=0, max=100, value=10)], md=3),
                dbc.Col([dbc.Label("Suciedad (0-100)"), dbc.Input(id="new-dirt", type="number", min=0, max=100, value=30)], md=3),
                dbc.Col([dbc.Label("Duración (horas)"), dbc.Input(id="new-duration", type="number", min=0.1, value=1.5, step=0.1)], md=3),
                dbc.Col([dbc.Label("Última mantención"), dcc.DatePickerSingle(id="new-last", date=date.today() - timedelta(days=180), display_format="DD/MM/YYYY", className="date-picker")], md=4),
                dbc.Col([dbc.Label("Latitud"), dbc.Input(id="new-lat", type="number", value=-32.45, step=0.001)], md=4),
                dbc.Col([dbc.Label("Longitud"), dbc.Input(id="new-lon", type="number", value=-71.23, step=0.001)], md=4),
            ], className="g-3"),
            html.Div([
                dbc.Button("＋ Agregar cliente", id="add-client", color="primary", className="mt-3"),
                html.Span(id="client-feedback", className="feedback ms-3")
            ])
        ]), className="content-card mb-4"),
        dbc.Card(dbc.CardBody([
            html.Div([
                html.H5("Cartera de instalaciones", className="card-heading mb-0"),
                dbc.Button("Eliminar seleccionado", id="delete-client", color="danger", outline=True, size="sm")
            ], className="d-flex justify-content-between align-items-center mb-3"),
            make_table(df, cols, "clients-table", editable=True, page_size=8),
            html.Div("Puedes editar directamente las celdas de la tabla. Los cambios se guardan al presionar «Guardar cambios».", className="small-muted mt-2"),
            dbc.Button("Guardar cambios", id="save-clients", color="secondary", outline=True, className="mt-2"),
            html.Span(id="save-feedback", className="feedback ms-3")
        ]), className="content-card")
    ])

def build_diagnostics():
    df = priority_score(read_clients())
    if not df.empty:
        plot = px.bar(df.sort_values("prioridad", ascending=True), x="prioridad", y="nombre",
                      orientation="h", color="prioridad", color_continuous_scale=["#b7e4c7", "#16845b"],
                      labels={"prioridad": "Índice de prioridad", "nombre": "Cliente"})
        plot.update_layout(template="plotly_white", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                           margin=dict(l=10, r=10, t=20, b=10), coloraxis_showscale=False,
                           xaxis=dict(range=[0, 100], gridcolor=BORDER), yaxis=dict(title=""))
    else:
        plot = go.Figure()
    cols = [("nombre", "Cliente"), ("perdida", "Pérdida (%)"), ("dias_desde_mantencion", "Días desde visita"),
            ("suciedad", "Suciedad"), ("prioridad", "Prioridad"), ("estado", "Estado")]
    return html.Div([
        section_title("Diagnóstico y prioridades", "El índice permite ordenar las instalaciones según su necesidad de mantenimiento."),
        dbc.Card(dbc.CardBody([
            html.Div("Índice propuesto: P = 0,4 · pérdida + 0,3 · antigüedad normalizada + 0,3 · suciedad",
                     className="formula-text"),
            html.Div("Los tres componentes se expresan en una escala de 0 a 100.", className="small-muted")
        ]), className="content-card mb-3"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody(dcc.Graph(figure=plot, config={"displayModeBar": False},
                                                     style={"height": "390px"})), className="content-card"), md=7),
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Interpretación", className="card-heading"),
                html.Div([html.Span("80–100", className="priority-tag high"), " Atención prioritaria"]),
                html.Div([html.Span("50–79", className="priority-tag medium"), " Atención media"], className="mt-3"),
                html.Div([html.Span("0–49", className="priority-tag low"), " Seguimiento"], className="mt-3"),
                html.Hr(className="divider"),
                html.P("La ponderación es configurable a nivel de modelo. Para esta primera versión se utilizan pesos 0,4; 0,3 y 0,3.")
            ]), className="content-card"), md=5)
        ], className="g-3"),
        dbc.Card(dbc.CardBody([
            html.H5("Detalle por instalación", className="card-heading"),
            make_table(df, cols, "diagnostic-table", page_size=8)
        ]), className="content-card mt-3")
    ])

def build_requests():
    clients = read_clients()
    requests = read_requests()
    client_options = [{"label": f'{r.nombre} · {r.comuna}', "value": int(r.id)} for r in clients.itertuples()]
    cols = [("id", "Solicitud"), ("nombre", "Cliente"), ("fecha_aviso", "Fecha de aviso"), ("respuesta", "Respuesta")]
    return html.Div([
        section_title("Solicitudes de mantenimiento", "Registra los avisos enviados y la respuesta de cada cliente."),
        dbc.Card(dbc.CardBody([
            html.H5("Registrar aviso", className="card-heading"),
            dbc.Row([
                dbc.Col([dbc.Label("Cliente"), dcc.Dropdown(id="request-client", options=client_options,
                                                            placeholder="Selecciona un cliente", className="dark-dropdown")], md=5),
                dbc.Col([dbc.Label("Fecha del aviso"), dcc.DatePickerSingle(id="request-date", date=date.today(),
                                                                           display_format="DD/MM/YYYY", className="date-picker")], md=3),
                dbc.Col([dbc.Label("Respuesta"), dcc.Dropdown(id="request-status",
                    options=[{"label": x, "value": x} for x in ["Sin respuesta", "Aceptada", "Rechazada"]],
                    value="Sin respuesta", clearable=False, className="dark-dropdown")], md=4)
            ], className="g-3"),
            dbc.Button("Guardar solicitud", id="save-request", color="primary", className="mt-3"),
            html.Span(id="request-feedback", className="feedback ms-3")
        ]), className="content-card mb-4"),
        dbc.Card(dbc.CardBody([
            html.H5("Historial de solicitudes", className="card-heading"),
            make_table(requests, cols, "requests-table")
        ]), className="content-card")
    ])

def next_week_monday():
    today = date.today()
    return today + timedelta(days=(7 - today.weekday()))


def build_optimization():
    df = priority_score(read_clients())
    pending_count = int(df["estado"].isin(["Aceptada", "Pendiente"]).sum()) if not df.empty else 0
    monday = next_week_monday()
    day_names = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    day_keys = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    schedule_rows = []
    for i, (name, key) in enumerate(zip(day_names, day_keys)):
        d = monday + timedelta(days=i)
        schedule_rows.append(dbc.Col(dbc.Card(dbc.CardBody([
            html.Div(name, className="fw-bold mb-1"),
            html.Div(d.strftime("%d/%m/%Y"), className="small-muted mb-2"),
            dcc.Checklist(id={"type": "workday-enabled", "day": key},
                          options=[{"label": "Trabajo este día", "value": "yes"}], value=[]),
            dbc.Label("Horas disponibles", className="mt-2"),
            dbc.Input(id={"type": "workday-hours", "day": key}, type="number",
                      min=0.5, max=9, step=0.5, value=6),
            dbc.Label("Jornada", className="mt-2"),
            dcc.Dropdown(id={"type": "workday-shift", "day": key},
                         options=[{"label": "Día · 08:00 a 17:00", "value": "dia"},
                                  {"label": "Tarde · 14:00 a 22:00", "value": "tarde"}],
                         value="dia", clearable=False, className="dark-dropdown")
        ]), className="content-card h-100"), xs=12, sm=6, md=4, lg=3))

    return html.Div([
        section_title("Planificación y optimización semanal",
                      "Organiza la próxima semana: activa tus días de trabajo, define las horas y elige la jornada."),
        dbc.Card(dbc.CardBody([
            html.Div([
                html.Div([html.H5("Disponibilidad de la próxima semana", className="card-heading mb-1"),
                          html.Div(f"Semana del {monday.strftime('%d/%m/%Y')} al {(monday + timedelta(days=6)).strftime('%d/%m/%Y')}", className="small-muted")]),
                html.Span(f"{pending_count} instalaciones pendientes o aceptadas", className="small-muted")
            ], className="d-flex justify-content-between align-items-center flex-wrap mb-3"),
            dbc.Row(schedule_rows, className="g-3"),
            dbc.Button("Optimizar y agendar semana", id="run-optimization", color="primary", className="w-100 mt-4"),
            html.Div("La aplicación distribuirá los trabajos priorizados sin superar las horas disponibles de cada día. Las visitas generadas se guardarán en el calendario mensual.", className="small-muted mt-2")
        ]), className="content-card mb-4"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Criterio del modelo", className="card-heading"),
                html.P("1. Prioridad: combina pérdida de rendimiento, antigüedad y suciedad."),
                html.P("2. Asignación: selecciona trabajos de mayor prioridad que quepan en la disponibilidad diaria."),
                html.P("3. Horario: ordena los trabajos dentro de cada jornada y asigna horas consecutivas."),
                html.P("4. Restricción: las horas de mantenimiento de cada día no superan las horas indicadas."),
                html.Div("Los tiempos de traslado no están incluidos en la capacidad horaria; se pueden incorporar como mejora del modelo.", className="small-muted")
            ]), className="content-card"), md=12)
        ], className="g-3"),
        html.Div(id="optimization-output", className="mt-4")
    ])

def build_calendar(year=None, month=None):
    year = year or date.today().year
    month = month or date.today().month
    appointments = read_appointments()
    cal = calendar.Calendar(firstweekday=0)
    weeks = cal.monthdayscalendar(year, month)
    weekdays = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
    cells = [dbc.Col(html.Div(day, className="calendar-weekday"), width=True) for day in weekdays]
    grid = [dbc.Row(cells, className="g-1 mb-2")]
    for week in weeks:
        row = []
        for day in week:
            if day == 0:
                row.append(dbc.Col(html.Div(className="calendar-empty"), width=True))
                continue
            current = date(year, month, day).isoformat()
            day_events = appointments[appointments["fecha"] == current] if not appointments.empty else appointments
            event_nodes = []
            for _, event in day_events.iterrows():
                event_nodes.append(html.Div([
                    html.Div(str(event["hora"]), className="event-time"),
                    html.Div(str(event["nombre"]), className="event-name"),
                    html.Div(str(event["estado"]), className="event-status")
                ], className="calendar-event"))
            row.append(dbc.Col(html.Div([
                html.Div(str(day), className="calendar-day-number"),
                html.Div(event_nodes, className="calendar-events")
            ], className="calendar-day" + (" today" if current == date.today().isoformat() else "")), width=True))
        grid.append(dbc.Row(row, className="g-1 mb-1"))
    month_name = calendar.month_name[month]
    # Nombre del mes en español.
    months_es = ["", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
                 "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
    appointments_options = [{"label": f'{r.nombre} · {r.fecha} {r.hora} · #{r.id}', "value": int(r.id)}
                            for r in appointments.itertuples()]
    month_prefix = f"{year:04d}-{month:02d}"
    month_rows = appointments[appointments["fecha"].str.startswith(month_prefix)] if not appointments.empty else appointments
    month_listing = (html.Div("No hay visitas agendadas para este mes.", className="empty-state")
                     if month_rows.empty else dbc.Table([
        html.Thead(html.Tr([html.Th("Fecha"), html.Th("Hora"), html.Th("Cliente"),
                            html.Th("Comuna"), html.Th("Duración"), html.Th("Estado")])),
        html.Tbody([html.Tr([html.Td(r.fecha), html.Td(r.hora), html.Td(r.nombre),
                             html.Td(r.comuna), html.Td(f"{r.duracion} h"), html.Td(r.estado)])
                    for r in month_rows.itertuples()])
    ], bordered=False, hover=True, responsive=True, className="dark-table"))
    clients = read_clients()
    client_options = [{"label": f'{r.nombre} · {r.comuna}', "value": int(r.id)} for r in clients.itertuples()]
    return html.Div([
        section_title("Calendario de mantenimiento", "Vista mensual de las visitas agendadas. Puedes crear y reagendar citas."),
        dbc.Card(dbc.CardBody([
            html.Div([
                dbc.Button("‹", id="calendar-prev", color="secondary", outline=True, className="month-nav"),
                html.H4(f"{months_es[month]} {year}", id="calendar-month-title", className="calendar-month-title"),
                dbc.Button("›", id="calendar-next", color="secondary", outline=True, className="month-nav"),
                dbc.Button("Hoy", id="calendar-today", color="secondary", outline=True, size="sm", className="ms-auto")
            ], className="d-flex align-items-center gap-3 mb-3"),
            html.Div(grid, id="calendar-grid")
        ]), className="content-card mb-4"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Agendar visita", className="card-heading"),
                dbc.Label("Cliente"),
                dcc.Dropdown(id="appointment-client", options=client_options, placeholder="Selecciona cliente", className="dark-dropdown"),
                dbc.Row([
                    dbc.Col([dbc.Label("Fecha"), dcc.DatePickerSingle(id="appointment-date", date=date.today(),
                        display_format="DD/MM/YYYY", className="date-picker")], md=6),
                    dbc.Col([dbc.Label("Hora"), dbc.Input(id="appointment-time", type="time", value="09:00")], md=6)
                ], className="g-2 mt-1"),
                dbc.Label("Duración (horas)", className="mt-2"),
                dbc.Input(id="appointment-duration", type="number", min=0.5, step=0.5, value=1.5),
                dbc.Button("＋ Agendar visita", id="create-appointment", color="primary", className="mt-3"),
                html.Div(id="appointment-feedback", className="feedback mt-2")
            ]), className="content-card"), md=6),
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Reagendar una visita", className="card-heading"),
                dbc.Label("Visita que deseas modificar"),
                dcc.Dropdown(id="reschedule-appointment", options=appointments_options,
                             placeholder="Selecciona una visita", className="dark-dropdown"),
                dbc.Row([
                    dbc.Col([dbc.Label("Nueva fecha"), dcc.DatePickerSingle(id="reschedule-date",
                        date=date.today(), display_format="DD/MM/YYYY", className="date-picker")], md=6),
                    dbc.Col([dbc.Label("Nueva hora"), dbc.Input(id="reschedule-time", type="time", value="09:00")], md=6)
                ], className="g-2 mt-1"),
                dbc.Button("Guardar nueva fecha y hora", id="save-reschedule", color="secondary", className="mt-3"),
                html.Div(id="reschedule-feedback", className="feedback mt-2")
            ]), className="content-card"), md=6)
        ], className="g-3"),
        dbc.Card(dbc.CardBody([
            html.H5("Visitas del mes", className="card-heading"),
            html.Div(month_listing, id="month-appointments")
        ]), className="content-card mt-4")
    ])

def build_results():
    appointments = read_appointments()
    clients = priority_score(read_clients())
    if appointments.empty:
        return html.Div([
            section_title("Resultados e informes", "Indicadores de la planificación."),
            dbc.Alert("Todavía no hay visitas registradas. Agenda visitas para comenzar a generar resultados.", color="secondary")
        ])
    total = len(appointments)
    completed = int((appointments["estado"] == "Completada").sum())
    hours = float(appointments["duracion"].sum())
    fig = px.pie(appointments, names="estado", hole=0.55,
                 color_discrete_sequence=["#a78bfa", "#7b5bb5", "#4d3b68", "#83d6b0"])
    fig.update_layout(template="plotly_white", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      margin=dict(l=10, r=10, t=20, b=10), legend_title="")
    return html.Div([
        section_title("Resultados e informes", "Seguimiento de la actividad de mantenimiento."),
        dbc.Row([
            dbc.Col(card("Visitas registradas", total, "Total histórico"), md=4),
            dbc.Col(card("Visitas completadas", completed, "Mantenciones realizadas", "#83d6b0"), md=4),
            dbc.Col(card("Horas agendadas", f"{hours:.1f} h", "Duración acumulada", "#c4b5fd"), md=4)
        ], className="g-3 mb-4"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Estado de las visitas", className="card-heading"),
                dcc.Graph(figure=fig, config={"displayModeBar": False}, style={"height": "330px"})
            ]), className="content-card"), md=5),
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Historial de visitas", className="card-heading"),
                make_table(appointments, [("id", "ID"), ("nombre", "Cliente"), ("fecha", "Fecha"),
                    ("hora", "Hora"), ("duracion", "Horas"), ("estado", "Estado")], "results-table")
            ]), className="content-card"), md=7)
        ], className="g-3")
    ])


# ============================================================
# 3. ESTRUCTURA PRINCIPAL
# ============================================================

NAV_ITEMS = [
    ("home", "⌂", "Inicio"),
    ("clients", "♙", "Clientes"),
    ("diagnostics", "◈", "Diagnóstico"),
    ("requests", "✉", "Solicitudes"),
    ("optimization", "⌁", "Optimización"),
    ("calendar", "▦", "Calendario"),
    ("results", "▤", "Resultados"),
]

def make_layout():
    return dbc.Container([
        dcc.Store(id="active-page", data="home"),
        dcc.Store(id="calendar-state", data={"year": date.today().year, "month": date.today().month}),
        dbc.Row([
            dbc.Col([
                html.Div([
                    html.Div("☀", className="brand-icon"),
                    html.Div([html.Div("SolarManager", className="brand-name"),
                              html.Div("GESTIÓN SOLAR", className="brand-subtitle")])
                ], className="brand-block"),
                html.Div("MENÚ PRINCIPAL", className="nav-label"),
                html.Div([
                    dbc.Button([html.Span(icon, className="nav-icon"), label],
                               id=f"nav-{key}", color="link",
                               className="nav-button active" if key == "home" else "nav-button",
                               n_clicks=0)
                    for key, icon, label in NAV_ITEMS
                ], className="nav-list"),
                html.Div([
                    html.Div("SolarManager", className="sidebar-footer-title"),
                    html.Div("Planifica mejor. Mantén más.", className="sidebar-footer-text")
                ], className="sidebar-footer")
            ], width=12, lg=2, className="sidebar"),
            dbc.Col([
                html.Div([
                    html.Div([html.Div("Plataforma de mantenimiento", className="top-eyebrow"),
                              html.H4("Panel de control", className="top-title")]),
                    html.Div([html.Span("●", className="online-dot"), " Sistema operativo"],
                             className="system-status")
                ], className="topbar"),
                html.Div(id="page-content", className="page-content")
            ], width=12, lg=10, className="main-area")
        ], className="g-0")
    ], fluid=True, className="app-shell")


app.layout = make_layout()


# ============================================================
# 4. NAVEGACIÓN
# ============================================================

@app.callback(
    Output("active-page", "data"),
    [Input(f"nav-{key}", "n_clicks") for key, _, _ in NAV_ITEMS],
    prevent_initial_call=True
)
def change_page(*clicks):
    triggered = ctx.triggered_id
    if triggered and triggered.startswith("nav-"):
        return triggered.replace("nav-", "")
    return no_update

@app.callback(
    Output("page-content", "children"),
    [Input("active-page", "data"), Input("calendar-state", "data")]
)
def render_page(page, cal_state):
    builders = {
        "home": build_home,
        "clients": build_clients,
        "diagnostics": build_diagnostics,
        "requests": build_requests,
        "optimization": build_optimization,
        "calendar": lambda: build_calendar(cal_state["year"], cal_state["month"]),
        "results": build_results
    }
    return builders.get(page, build_home)()

@app.callback(
    [Output(f"nav-{key}", "className") for key, _, _ in NAV_ITEMS],
    Input("active-page", "data")
)
def update_nav(active):
    return [("nav-button active" if key == active else "nav-button") for key, _, _ in NAV_ITEMS]


# ============================================================
# 5. CLIENTES: AGREGAR, EDITAR Y ELIMINAR
# ============================================================

@app.callback(
    [Output("client-feedback", "children"), Output("clients-table", "data")],
    Input("add-client", "n_clicks"),
    [State("new-name", "value"), State("new-email", "value"), State("new-phone", "value"),
     State("new-address", "value"), State("new-town", "value"), State("new-panels", "value"),
     State("new-power", "value"), State("new-loss", "value"), State("new-dirt", "value"),
     State("new-duration", "value"), State("new-last", "date"), State("new-lat", "value"),
     State("new-lon", "value")],
    prevent_initial_call=True
)
def add_client(n, name, email, phone, address, town, panels, power, loss, dirt,
              duration, last, lat, lon):
    if not name or not name.strip():
        return "Escribe el nombre del cliente.", no_update
    with get_connection() as con:
        con.execute("""
            INSERT INTO clients
            (nombre,correo,telefono,direccion,comuna,paneles,potencia,perdida,suciedad,
             duracion,ultima_mantencion,lat,lon,estado)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'Pendiente')
        """, (name.strip(), email or "", phone or "", address or "", town or "",
              panels or 0, power or 0, loss or 0, dirt or 0, duration or 1,
              last or date.today().isoformat(), lat or -32.45, lon or -71.23))
        con.commit()
    return "Cliente agregado correctamente.", read_clients().to_dict("records")

@app.callback(
    Output("save-feedback", "children"),
    Input("save-clients", "n_clicks"),
    State("clients-table", "data"),
    prevent_initial_call=True
)
def save_client_edits(n, rows):
    if not rows:
        return "No hay datos para guardar."
    editable = ["nombre", "correo", "telefono", "direccion", "comuna", "paneles",
                "potencia", "ultima_mantencion", "perdida", "suciedad", "duracion", "costo", "estado"]
    with get_connection() as con:
        for row in rows:
            fields = [f for f in editable if f in row]
            assignments = ", ".join([f"{f}=?" for f in fields])
            values = [row.get(f) for f in fields] + [row["id"]]
            con.execute(f"UPDATE clients SET {assignments} WHERE id=?", values)
        con.commit()
    return "Cambios guardados."

@app.callback(
    [Output("client-feedback", "children", allow_duplicate=True),
     Output("clients-table", "data", allow_duplicate=True)],
    Input("delete-client", "n_clicks"),
    State("clients-table", "selected_rows"),
    State("clients-table", "data"),
    prevent_initial_call=True
)
def delete_client(n, selected, rows):
    if not selected:
        return "Selecciona un cliente de la tabla.", no_update
    client_id = rows[selected[0]]["id"]
    with get_connection() as con:
        con.execute("DELETE FROM appointments WHERE client_id=?", (client_id,))
        con.execute("DELETE FROM requests WHERE client_id=?", (client_id,))
        con.execute("DELETE FROM clients WHERE id=?", (client_id,))
        con.commit()
    return "Cliente y sus registros asociados eliminados.", read_clients().to_dict("records")


# ============================================================
# 6. SOLICITUDES
# ============================================================

@app.callback(
    [Output("request-feedback", "children"), Output("requests-table", "data")],
    Input("save-request", "n_clicks"),
    [State("request-client", "value"), State("request-date", "date"),
     State("request-status", "value")],
    prevent_initial_call=True
)
def save_request(n, client_id, request_date, status):
    if not client_id:
        return "Selecciona un cliente.", no_update
    with get_connection() as con:
        con.execute("INSERT INTO requests (client_id,fecha_aviso,respuesta) VALUES (?,?,?)",
                    (client_id, request_date or date.today().isoformat(), status or "Sin respuesta"))
        # La respuesta también actualiza el estado de mantenimiento del cliente.
        if status == "Aceptada":
            con.execute("UPDATE clients SET estado='Aceptada' WHERE id=?", (client_id,))
        elif status == "Rechazada":
            con.execute("UPDATE clients SET estado='Rechazada' WHERE id=?", (client_id,))
        con.commit()
    return "Solicitud registrada.", read_requests().to_dict("records")


# ============================================================
# 7. OPTIMIZACIÓN
# ============================================================

@app.callback(
    Output("optimization-output", "children"),
    Input("run-optimization", "n_clicks"),
    State({"type": "workday-enabled", "day": ALL}, "value"),
    State({"type": "workday-hours", "day": ALL}, "value"),
    State({"type": "workday-shift", "day": ALL}, "value"),
    prevent_initial_call=True
)
def run_optimization(n, enabled_values, hour_values, shift_values):
    day_names = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    day_keys = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    monday = next_week_monday()
    workdays = []
    for i, key in enumerate(day_keys):
        enabled = enabled_values[i] if i < len(enabled_values) else []
        if "yes" not in (enabled or []):
            continue
        hours = hour_values[i] if i < len(hour_values) else None
        shift = shift_values[i] if i < len(shift_values) else "dia"
        if hours is None or float(hours) <= 0:
            return dbc.Alert(f"Indica las horas disponibles para {day_names[i]}.", color="warning")
        shift_start, shift_end = ("08:00", "17:00") if shift == "dia" else ("14:00", "22:00")
        shift_limit = 9 if shift == "dia" else 8
        if float(hours) > shift_limit:
            return dbc.Alert(f"{day_names[i]}: las horas no pueden superar {shift_limit} h para la jornada elegida.", color="warning")
        workdays.append({"name": day_names[i], "date": monday + timedelta(days=i),
                         "hours": float(hours), "shift": shift,
                         "start": shift_start, "remaining": float(hours), "jobs": []})

    if not workdays:
        return dbc.Alert("Selecciona al menos un día de trabajo.", color="warning")

    df = priority_score(read_clients())
    if df.empty:
        return dbc.Alert("No hay instalaciones registradas.", color="warning")
    candidates = df[df["estado"].isin(["Aceptada", "Pendiente"])].copy()
    # Evitar volver a agendar clientes que ya tienen una visita futura activa.
    existing = read_appointments()
    if not existing.empty:
        active = existing[(existing["fecha"] >= date.today().isoformat()) & (existing["estado"] != "Cancelada")]
        candidates = candidates[~candidates["id"].isin(active["client_id"].tolist())]
    candidates["duracion"] = pd.to_numeric(candidates["duracion"], errors="coerce").fillna(1).clip(lower=0.1)
    candidates = candidates.sort_values("prioridad", ascending=False)

    # Mochila 0-1 diaria: para cada día se maximiza la prioridad total
    # sin superar sus horas disponibles. Los trabajos ya asignados se retiran
    # antes de optimizar el día siguiente.
    remaining_jobs = candidates.to_dict("records")
    for day in workdays:
        capacity = int(round(day["hours"] * 10))
        dp = [0.0] * (capacity + 1)
        chosen = [[] for _ in range(capacity + 1)]
        for row in remaining_jobs:
            weight = int(round(float(row["duracion"]) * 10))
            value = float(row["prioridad"])
            if weight > capacity:
                continue
            for cap in range(capacity, weight - 1, -1):
                candidate_value = dp[cap - weight] + value
                if candidate_value > dp[cap]:
                    dp[cap] = candidate_value
                    chosen[cap] = chosen[cap - weight] + [int(row["id"])]
        best_capacity = max(range(capacity + 1), key=lambda cap: dp[cap])
        selected_ids = set(chosen[best_capacity])
        selected_today = [row for row in remaining_jobs if int(row["id"]) in selected_ids]
        selected_today.sort(key=lambda row: float(row["prioridad"]), reverse=True)
        day["jobs"] = selected_today
        day["remaining"] = day["hours"] - sum(float(row["duracion"]) for row in selected_today)
        remaining_jobs = [row for row in remaining_jobs if int(row["id"]) not in selected_ids]
    not_assigned = remaining_jobs

    scheduled_rows = []
    total_hours = 0.0
    with get_connection() as con:
        for day in workdays:
            cursor_minutes = int(day["start"].split(":")[0]) * 60
            for row in day["jobs"]:
                start_time = f"{cursor_minutes // 60:02d}:{cursor_minutes % 60:02d}"
                duration = float(row["duracion"])
                end_minutes = cursor_minutes + int(round(duration * 60))
                end_time = f"{end_minutes // 60:02d}:{end_minutes % 60:02d}"
                con.execute("INSERT INTO appointments (client_id,fecha,hora,duracion,estado,notas) VALUES (?,?,?,?,?,?)",
                            (int(row["id"]), day["date"].isoformat(), start_time, duration,
                             "Agendada", "Generada por planificación semanal"))
                scheduled_rows.append({"Día": day["name"], "Fecha": day["date"].strftime("%d/%m/%Y"),
                                       "Inicio": start_time, "Término": end_time,
                                       "Cliente": row["nombre"], "Comuna": row["comuna"],
                                       "Prioridad": row["prioridad"], "Horas": duration})
                cursor_minutes = end_minutes
                total_hours += duration
        con.commit()

    if not scheduled_rows:
        return dbc.Alert("No hay trabajos que quepan en la disponibilidad seleccionada. Revisa las horas o agrega más días.", color="warning")

    table = pd.DataFrame(scheduled_rows)
    day_summaries = []
    for day in workdays:
        used = sum(float(job["duracion"]) for job in day["jobs"])
        if day["jobs"]:
            day_summaries.append(dbc.Col(dbc.Card(dbc.CardBody([
                html.Div(day["name"], className="fw-bold"),
                html.Div(day["date"].strftime("%d/%m/%Y"), className="small-muted"),
                html.H4(f"{used:.1f} / {day['hours']:.1f} h", className="mt-2 mb-1"),
                html.Div(f"{len(day['jobs'])} visitas · Jornada {('día' if day['shift']=='dia' else 'tarde')}", className="small-muted")
            ]), className="content-card h-100"), xs=12, sm=6, md=4))

    return html.Div([
        dbc.Alert(f"Plan semanal generado: {len(scheduled_rows)} visitas agendadas y {total_hours:.1f} horas de mantenimiento.", color="success"),
        dbc.Row(day_summaries, className="g-3 mb-3"),
        dbc.Card(dbc.CardBody([
            html.H5("Agenda semanal", className="card-heading"),
            dbc.Table.from_dataframe(table, striped=True, bordered=False, hover=True, responsive=True,
                                     className="solar-table")
        ]), className="content-card"),
        dbc.Alert(f"{len(not_assigned)} trabajos quedaron sin asignar por falta de horas disponibles." if not_assigned else "Todos los trabajos candidatos que cabían en la disponibilidad fueron asignados.",
                  color="info" if not_assigned else "success", className="mt-3"),
        html.Div("Las visitas ya quedaron guardadas en el calendario mensual. Puedes utilizar la sección Calendario para reagendarlas.", className="small-muted mt-2")
    ])


# ============================================================
# 8. CALENDARIO MENSUAL Y REAGENDAMIENTO
# ============================================================

@app.callback(
    Output("calendar-state", "data"),
    [Input("calendar-prev", "n_clicks"), Input("calendar-next", "n_clicks"),
     Input("calendar-today", "n_clicks")],
    State("calendar-state", "data"),
    prevent_initial_call=True
)
def change_month(prev, nxt, today_click, state):
    year, month = state["year"], state["month"]
    if ctx.triggered_id == "calendar-prev":
        month -= 1
        if month == 0:
            month, year = 12, year - 1
    elif ctx.triggered_id == "calendar-next":
        month += 1
        if month == 13:
            month, year = 1, year + 1
    else:
        year, month = date.today().year, date.today().month
    return {"year": year, "month": month}

@app.callback(
    [Output("appointment-feedback", "children"),
     Output("reschedule-appointment", "options")],
    Input("create-appointment", "n_clicks"),
    [State("appointment-client", "value"), State("appointment-date", "date"),
     State("appointment-time", "value"), State("appointment-duration", "value")],
    prevent_initial_call=True
)
def create_appointment(n, client_id, ap_date, ap_time, duration):
    if not client_id or not ap_date or not ap_time:
        return "Completa cliente, fecha y hora.", no_update
    with get_connection() as con:
        con.execute("""
            INSERT INTO appointments (client_id,fecha,hora,duracion,estado)
            VALUES (?,?,?,?,'Agendada')
        """, (client_id, ap_date, ap_time, duration or 1))
        con.commit()
    appointments = read_appointments()
    options = [{"label": f'{r.nombre} · {r.fecha} {r.hora} · #{r.id}', "value": int(r.id)}
               for r in appointments.itertuples()]
    return "Visita agendada correctamente.", options

@app.callback(
    [Output("reschedule-feedback", "children"),
     Output("reschedule-appointment", "options", allow_duplicate=True)],
    Input("save-reschedule", "n_clicks"),
    [State("reschedule-appointment", "value"), State("reschedule-date", "date"),
     State("reschedule-time", "value")],
    prevent_initial_call=True
)
def reschedule_appointment(n, appointment_id, new_date, new_time):
    if not appointment_id or not new_date or not new_time:
        return "Selecciona una visita e indica la nueva fecha y hora.", no_update
    with get_connection() as con:
        con.execute("UPDATE appointments SET fecha=?, hora=? WHERE id=?",
                    (new_date, new_time, appointment_id))
        con.commit()
    appointments = read_appointments()
    options = [{"label": f'{r.nombre} · {r.fecha} {r.hora} · #{r.id}', "value": int(r.id)}
               for r in appointments.itertuples()]
    return "La visita fue reagendada correctamente.", options



# ============================================================
# 9. ESTILOS
# ============================================================

app.index_string = """
<!DOCTYPE html>
<html>
<head>
    {%metas%}
    <title>SolarManager</title>
    {%favicon%}
    {%css%}
    <style>
    :root {
      --bg:#f3f7f5; --panel:#ffffff; --panel2:#edf5f0; --green:#16845b;
      --green-dark:#116344; --border:#dce7e1; --text:#24352c; --muted:#64756b;
    }
    * { box-sizing:border-box; }
    body { margin:0; background:var(--bg); color:var(--text); font-family:Segoe UI,Arial,sans-serif; }
    .app-shell { min-height:100vh; padding:0; max-width:100%; }
    .sidebar { background:#fff; border-right:1px solid var(--border); min-height:100vh; padding:28px 17px; position:relative; }
    .brand-block { display:flex; align-items:center; gap:12px; padding:4px 7px 35px; }
    .brand-icon { width:42px; height:42px; border-radius:13px; display:grid; place-items:center; background:#e2f3e9; color:var(--green); font-size:25px; }
    .brand-name { color:#183d2c; font-size:17px; font-weight:750; letter-spacing:-.4px; }
    .brand-subtitle { color:#6b8a78; font-size:9px; letter-spacing:2px; margin-top:3px; }
    .nav-label { color:#8a9b90; font-size:10px; font-weight:700; letter-spacing:1.5px; padding:0 10px 12px; }
    .nav-list { display:flex; flex-direction:column; gap:6px; }
    .nav-button { color:#52665a !important; text-align:left; border:0 !important; padding:12px !important; border-radius:9px !important; text-decoration:none !important; font-size:13px !important; width:100%; }
    .nav-button:hover { background:#f0f7f2 !important; color:#176b4b !important; }
    .nav-button.active { background:#e4f4eb !important; color:#176b4b !important; box-shadow:inset 3px 0 var(--green); }
    .nav-icon { display:inline-block; width:27px; font-size:17px; }
    .sidebar-footer { position:absolute; bottom:25px; left:25px; right:20px; border-top:1px solid var(--border); padding-top:18px; }
    .sidebar-footer-title { color:#176b4b; font-size:12px; font-weight:700; }
    .sidebar-footer-text { color:#829187; font-size:10px; margin-top:4px; }
    .main-area { padding:0 30px 35px; }
    .topbar { min-height:92px; border-bottom:1px solid var(--border); display:flex; align-items:center; justify-content:space-between; margin-bottom:28px; }
    .top-eyebrow { color:#718579; font-size:11px; margin-bottom:4px; }
    .top-title { color:#1e382a; font-size:21px; font-weight:650; margin:0; }
    .system-status { color:#52665a; font-size:11px; background:#fff; border:1px solid var(--border); padding:8px 12px; border-radius:20px; }
    .online-dot { color:#20a46b; margin-right:6px; }
    .page-content { max-width:1600px; }
    .solar-hero { min-height:220px; border-radius:18px; margin:0 0 28px; padding:35px 38px; display:flex; flex-direction:column; justify-content:center; overflow:hidden; position:relative; background-image:linear-gradient(90deg,rgba(12,42,31,.78),rgba(12,42,31,.30)),url('/assets/solar_landscape.gif'); background-size:cover; background-position:center 58%; box-shadow:0 10px 28px rgba(28,70,48,.13); }
    .hero-kicker { color:#d8f6e4; font-size:10px; font-weight:750; letter-spacing:2px; position:relative; z-index:1; }
    .hero-title { color:#fff; font-size:clamp(25px,3vw,38px); font-weight:750; margin:10px 0 7px; position:relative; z-index:1; }
    .hero-copy { color:#f0fff5; font-size:14px; margin:0; max-width:540px; position:relative; z-index:1; }
    .section-title { color:#1e382a; font-size:23px; font-weight:700; margin:0 0 5px; letter-spacing:-.5px; }
    .section-subtitle { color:var(--muted); font-size:12px; margin-bottom:22px; }
    .content-card,.kpi-card { background:var(--panel) !important; border:1px solid var(--border) !important; border-radius:13px !important; color:var(--text); box-shadow:0 3px 12px rgba(24,60,40,.035); }
    .card-heading { color:#24543b; font-size:14px; font-weight:700; margin-bottom:17px; }
    .kpi-title { color:#708176; font-size:11px; } .kpi-value { font-size:28px; font-weight:750; margin:7px 0 3px; } .kpi-subtitle { color:#829187; font-size:10px; }
    .form-label { color:#52665a; font-size:11px; margin-bottom:6px; }
    .form-control,.form-select { background:#fff !important; color:#26352e !important; border:1px solid #d2e0d7 !important; font-size:12px !important; }
    .form-control:focus,.form-select:focus { border-color:var(--green) !important; box-shadow:0 0 0 .15rem #16845b22 !important; }
    .btn-primary { background:var(--green) !important; border-color:var(--green) !important; color:white !important; } .btn-primary:hover { background:var(--green-dark) !important; }
    .btn-secondary { background:#e7f1eb !important; border-color:#cbded1 !important; color:#24543b !important; }
    .btn-outline-secondary { color:#397354 !important; border-color:#a9c9b5 !important; } .btn-outline-danger { color:#b54747 !important; border-color:#e0b8b8 !important; }
    .feedback { color:#28734e; font-size:12px; } .small-muted { color:#77877d; font-size:11px; } .empty-state { color:#829187; font-size:12px; padding:25px 8px; text-align:center; }
    .list-dark { background:#f7faf8 !important; color:#26352e !important; border-color:var(--border) !important; padding:12px 13px !important; } .list-dark strong { color:#24543b; font-size:12px; }
    .formula-text { color:#276447; font-weight:650; font-size:14px; margin-bottom:6px; } .divider { border-color:var(--border); }
    .priority-tag { display:inline-block; min-width:65px; text-align:center; padding:5px 8px; border-radius:6px; font-size:11px; margin-right:8px; }
    .priority-tag.high { background:#fde8ed; color:#a8324e; } .priority-tag.medium { background:#fff3d9; color:#91621a; } .priority-tag.low { background:#e2f4e9; color:#26734b; }
    .calendar-month-title { color:#254b35; font-size:18px; font-weight:700; min-width:190px; text-align:center; margin:0; } .month-nav { min-width:38px; }
    .calendar-weekday { color:#72877a; text-align:center; font-size:11px; font-weight:700; padding:7px; }
    .calendar-day { background:#fff; border:1px solid var(--border); border-radius:8px; min-height:112px; padding:7px; height:100%; } .calendar-day.today { border:1px solid var(--green); box-shadow:inset 0 0 0 1px #16845b22; }
    .calendar-day-number { color:#315a40; font-size:12px; font-weight:700; margin-bottom:6px; } .calendar-empty { min-height:112px; }
    .calendar-event { background:#e7f4eb; border-left:3px solid var(--green); border-radius:4px; padding:4px 5px; margin-bottom:4px; overflow:hidden; }
    .event-time { color:#28734e; font-size:9px; font-weight:700; } .event-name { color:#254b35; font-size:9px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; } .event-status { color:#72877a; font-size:8px; }
    .date-picker { width:100%; } .DateInput_input { background:#fff !important; color:#26352e !important; border-bottom:1px solid #d2e0d7 !important; font-size:12px !important; } .DateInput,.DateRangePickerInput { background:#fff !important; }
    .dark-dropdown .Select-control,.dark-dropdown .Select-menu-outer,.dark-dropdown .Select-option,.dark-dropdown .Select-value-label,.dark-dropdown .Select-placeholder { background:#fff !important; color:#26352e !important; border-color:#d2e0d7 !important; }
    .dark-dropdown .Select-menu-outer { z-index:1000; } .dark-dropdown .Select-input input { color:#26352e !important; }
    .dark-table { color:#26352e !important; font-size:12px; } .dark-table th { color:#276447 !important; border-bottom:1px solid #cbded1 !important; } .dark-table td { border-color:var(--border) !important; }
    .solar-table { color:var(--text) !important; font-size:12px; }
    .solar-table th { background:#eaf5ef !important; color:#176b49 !important; }
    .solar-table td { background:#fff !important; color:#334155 !important; }
    @media(max-width:991px) { .sidebar { min-height:auto; padding:15px; border-right:0; border-bottom:1px solid var(--border); } .brand-block { padding-bottom:12px; } .nav-list { display:grid; grid-template-columns:repeat(2,1fr); } .sidebar-footer { display:none; } .main-area { padding:0 15px 25px; } .topbar { min-height:75px; } .calendar-day { min-height:85px; padding:4px; } .calendar-empty { min-height:85px; } .solar-hero { min-height:190px; padding:25px; } }
    </style>
</head>
<body>
    {%app_entry%}
    <footer>
        {%config%}
        {%scripts%}
        {%renderer%}
    </footer>
</body>
</html>
"""


# ============================================================
# 10. EJECUTAR
# ============================================================

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=8050)
