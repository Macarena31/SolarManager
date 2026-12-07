"""Solar Manager: components/comunes.py (refactorizacion sin cambios de reglas)."""

from dash import dcc, html
import dash_bootstrap_components as dbc
from config import COLORS
from database import read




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


def selector_fecha(**kwargs):
    """Selector único de fecha: formato visible español, valor ISO en date."""
    return dcc.DatePickerSingle(**{
        "display_format": "DD/MM/YYYY",
        "first_day_of_week": 1,
        "placeholder": "Seleccionar fecha",
        **kwargs,
    })


def selector_rango_fechas(**kwargs):
    """Variante de intervalo para análisis energético."""
    return dcc.DatePickerRange(**{
        "display_format": "DD/MM/YYYY",
        "first_day_of_week": 1,
        "start_date_placeholder_text": "Fecha inicial",
        "end_date_placeholder_text": "Fecha final",
        **kwargs,
    })


def field(name, label, value=None, typ="text", options=None, **kwargs):
    ident = {"type": "field", "name": name}
    if options is not None:
        if any("search" in o for o in options if isinstance(o, dict)) and kwargs.get("searchable", True):
            kwargs["className"] = (kwargs.get("className", "") + " solar-busqueda-cliente").strip()
        control = dcc.Dropdown(
            id=ident, options=options, value=value, clearable=False, **kwargs
        )
    elif typ == "date":
        # DatePickerSingle expone date, no value. Su familia de IDs es propia
        # para no mezclar propiedades incompatibles en los callbacks ALL.
        ident = {"type": "date-field", "name": name}
        for anterior, nuevo in (("min", "min_date_allowed"), ("max", "max_date_allowed")):
            if anterior in kwargs:
                kwargs[nuevo] = kwargs.pop(anterior)
        control = selector_fecha(id=ident, date=value, **kwargs)
    elif typ == "textarea":
        control = dbc.Textarea(id=ident, value=value, **kwargs)
    else:
        control = dbc.Input(id=ident, value=value, type=typ, **kwargs)
    return html.Div(
        [dbc.Label(label, className="small fw-semibold"), control],
        className="mb-2 solar-campo-fecha" if typ == "date" and options is None else "mb-2"
    )


def aviso_operativo(mensaje, nivel="warning"):
    """Aviso compacto persistente y fuente del aviso emergente del navegador.

    No cambia las validaciones ni deshabilita acciones por sí mismo.
    Los errores de guardado siguen visibles hasta corregirlos.
    """
    return html.Div(
        [html.Span("Error: " if nivel == "error" else "Aviso: ", className="fw-semibold"),
         html.Span(str(mensaje), className="solar-aviso-texto")],
        className=f"solar-aviso solar-aviso-{nivel}",
        **{"data-solar-aviso": nivel},
    )


def options(values):
    return [{"label": str(x), "value": str(x)} for x in values]


def opcion_cliente(etiqueta, cid):
    from services.clientes import normalizar
    return {"label": etiqueta, "value": cid, "search": normalizar(etiqueta)}


def client_options():
    return [
        opcion_cliente(f"{r.nombre_completo} · {r.comuna}", r.id_cliente)
        for r in read("clientes").sort_values("nombre_completo").itertuples()
        if r.estado_cliente != "Inactivo"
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


def commit_manual(nota):
    from datetime import datetime
    fecha = datetime.fromisoformat(nota['registrada']).strftime('%d/%m/%y %H:%M:%S')
    return html.Div([html.Code(fecha+':', className='solar-commit-time'), ' ', nota['texto']], className='solar-commit', title=nota['campo'])


def commits_manuales(notas):
    return html.Div([commit_manual(n) for n in notas], className='solar-commits') if notas else None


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


def link_cliente(cid, nombre, contexto):
    return html.Button(
        str(nombre),
        id={"type": "open-modal", "kind": "client", "key": f"{cid}|{contexto}"},
        n_clicks=0,
        type="button",
        className="context-link",
        title="Abrir ficha del cliente",
    )


def link_direccion(iid, texto, contexto):
    return html.Button(
        [html.Span("⌖ ", **{"aria-hidden": "true"}), str(texto)],
        id={"type": "open-modal", "kind": "map-location", "key": f"{iid}|{contexto}"},
        n_clicks=0,
        type="button",
        className="context-link address-link",
        title="Ver ubicación en el mapa",
    )


# ---------- Vista y callbacks de página ----------

def home_link(key, label):
    return html.Button(
        label,
        id={"type": "home-nav", "key": key},
        n_clicks=0,
        className="context-link home-link",
        type="button",
    )
