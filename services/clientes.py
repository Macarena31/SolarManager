"""Solar Manager: services/clientes.py (refactorizacion sin cambios de reglas)."""

from datetime import timedelta
import numpy as np
from config import FIN

from database import read, read_filtered, event, insert, new_id
from services.alertas import active_alerts
from services.fechas import hoy, to_date
from services.formatos import as_num
from services.mantenimientos import sync_maintenance
from services.perfiles import actualizar, guardar
import math
import json
import unicodedata
import pandas as pd
from database import connection, get_client


def cartera(cid=None, *, include_loss=True):
    c = read_filtered("clientes", client=cid)
    iid = c.iloc[0].id_instalacion if cid is not None and not c.empty else None
    i = read_filtered("instalaciones", installation=iid).drop(
        columns=["comuna"], errors="ignore"
    )
    e = read_filtered("estado_mantenimiento", client=cid).drop(
        columns=["id_instalacion", "fecha_instalacion"], errors="ignore"
    )
    df = c.merge(i, on="id_instalacion", how="left").merge(
        e, on="id_cliente", how="left"
    )
    a = active_alerts(cid=cid)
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
    if include_loss:
        from services.monitoreo_vivo import ultimo_dia_monitoreo
        cierre = ultimo_dia_monitoreo()
        m = read_filtered(
            "monitoreo",
            installation=iid,
            start=cierre - timedelta(days=6),
            end=str(cierre) + "T23:59:59",
        )
        # Últimos siete días comunes: solo datos observados, no la verdad interna.
        recent = m[
            m["fecha"]
            .astype(str)
            .str[:10]
            .between(str(cierre - timedelta(days=6)), str(cierre))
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
    else:
        df["perdida_7d"] = np.nan
    df["orden"] = df["nivel"].map({"Alta": 0, "Media": 1, "Baja": 2, "Sin alertas": 3})
    return df.sort_values(
        ["orden", "perdida_7d", "nombre_completo"],
        ascending=[True, False, True],
        na_position="last",
    )


# Catálogo del escenario existente, no una certificación de equipos comerciales.
CAMPOS_PANEL = ("id_modelo_panel", "marca_panel", "modelo_panel", "tecnologia",
                "potencia_wp", "eficiencia_pct", "vmp_v", "imp_a", "voc_v", "isc_a",
                "coef_temp_potencia", "coef_temp_voc", "coef_temp_isc", "voc_frio_v", "isc_calor_a")
CAMPOS_INVERSOR = ("id_modelo_inversor", "marca_inversor", "modelo_inversor",
                   "familia_inversor", "potencia_ac_kw", "eficiencia_eu_pct")
ORIENTACIONES = {"Norte": 0, "Noreste": 45, "Este": 90, "Sureste": 135,
                 "Sur": 180, "Suroeste": 225, "Oeste": 270, "Noroeste": 315}


def catalogo_equipos(con=None):
    if con is None:
        with connection() as c:
            return catalogo_equipos(c)
    def modelos(campos, condicion):
        filas = con.execute("SELECT DISTINCT " + ",".join(campos) +
                            " FROM instalaciones WHERE " + condicion +
                            " ORDER BY " + campos[0]).fetchall()
        result = {}
        for fila in filas:
            dato = dict(fila)
            clave = dato[campos[0]]
            if clave in result and result[clave] != dato:
                raise ValueError("Catálogo inconsistente: " + str(clave))
            result[clave] = dato
        return result
    return (modelos(CAMPOS_PANEL, "id_modelo_panel IS NOT NULL AND potencia_wp>0 AND coef_temp_potencia IS NOT NULL"),
            modelos(CAMPOS_INVERSOR, "id_modelo_inversor IS NOT NULL AND potencia_ac_kw>0 AND eficiencia_eu_pct>0"))


def datos_equipamiento(con, f):
    paneles, inversores = catalogo_equipos(con)
    panel = paneles.get(f.get("alta-panel"))
    inversor = inversores.get(f.get("alta-inversor"))
    n = as_num(f.get("panels"))
    if panel is None or inversor is None:
        raise ValueError("Equipamiento: selecciona un modelo de panel y de inversor del catálogo.")
    if n is None or n < 1 or n != int(n):
        raise ValueError("Equipamiento: indica una cantidad entera positiva de paneles.")
    inclinacion = as_num(f.get("alta-inclinacion"))
    orientacion = f.get("alta-orientacion")
    if inclinacion is None or not 0 <= inclinacion <= 90 or orientacion not in ORIENTACIONES:
        raise ValueError("Equipamiento: completa orientación e inclinación entre 0 y 90 grados.")
    montaje = f.get("perfil-ubicacion_paneles")
    if montaje not in ("Sobre techumbre", "Sobre suelo"):
        raise ValueError("Propiedad: selecciona un montaje fijo sobre techumbre o suelo.")
    potencia = int(n) * panel["potencia_wp"] / 1000
    return dict(**panel, **inversor, cantidad_paneles=int(n), potencia_dc_kwp=potencia,
                potencia_instalacion_kw=potencia, ratio_dc_ac=potencia/inversor["potencia_ac_kw"],
                orientacion=orientacion, azimut_grados=ORIENTACIONES[orientacion],
                inclinacion_grados=inclinacion, tipo_montaje="Fijo sobre " + montaje.split(" ", 1)[1],
                id_configuracion=None, n_strings=None, paneles_por_string=None)


def add_client(con, f):
    name = str(f.get("name") or "").strip()
    comuna = str(f.get("comuna") or "").strip()
    if not name or not comuna:
        raise ValueError("Cliente y propiedad: completa nombre y comuna.")
    if not con.execute("SELECT 1 FROM instalaciones WHERE comuna=?", (comuna,)).fetchone():
        raise ValueError("Propiedad: selecciona una comuna de la cobertura actual.")
    lat, lon = as_num(f.get("lat")), as_num(f.get("lon"))
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Propiedad: completa ambas coordenadas válidas para el mapa y el emulador.")
    # Evitar guardar coordenadas de una selección anterior si el formulario
    # todavía está procesando una edición de la dirección.
    if f.get("alta-fuente-ubicacion") and not seleccion_corresponde_direccion(f):
        raise ValueError("Propiedad: verifica y conserva las coordenadas para la dirección actual, o selecciona una nueva coincidencia.")
    if not str(f.get("perfil-calle") or "").strip():
        raise ValueError("Propiedad: indica la calle de referencia.")
    d = to_date(f.get("install-date"))
    if not d or d > hoy():
        raise ValueError("Activación: fecha de instalación inválida.")
    tecnico = datos_equipamiento(con, f)
    cid = new_id(con, "clientes", "id_cliente", "CLI", 3)
    iid = new_id(con, "instalaciones", "id_instalacion", "INST", 3)
    # El alta es una sola transacción gestionada por el llamador.
    insert(con, "clientes", dict(id_cliente=cid, id_instalacion=iid, nombre=name,
        apellido_paterno=None, apellido_materno=None, nombre_completo=name, comuna=comuna,
        correo=str(f.get("email") or "").strip(), telefono=str(f.get("phone") or "").strip()))
    insert(con, "instalaciones", dict(id_instalacion=iid, comuna=comuna,
        fecha_instalacion=str(d), lat=lat, lon=lon, fuente_ubicacion=fuente_direccion(f),
        antiguedad_dias=(hoy()-d).days, antiguedad_meses=round((hoy()-d).days/30.4375, 1),
        **tecnico))
    guardar(con, cid, {"perfil_origen": "Manual", "estado_cliente": "Activo"})
    actualizar(con, cid, {k: v for k, v in f.items() if k != "perfil-estado_cliente"})
    if fuente_direccion(f) != "Registro manual":
        guardar(con, cid, {"fuente_calle": fuente_direccion(f)})
    event(con, cid, iid, hoy(), "Instalación", "Alta en Solar Manager",
          "Registro manual. Monitoreo sintético desde la incorporación; sin historial retrospectivo. Configuración de strings no verificada.", iid, manuales=[("Observaciones de acceso",f.get("perfil-observaciones_acceso")),("Equipamiento previsto",f.get("perfil-equipamiento"))])
    sync_maintenance(con, cid)
    return cid


MOTIVOS_REEMPLAZO = ("Ampliación de instalación", "Reemplazo de equipamiento", "Cambio de domicilio")


CAMPOS_PERSONALES = {
    "name": ("nombre_completo", "Nombre completo"),
    "email": ("correo", "Correo"),
    "phone": ("telefono", "Teléfono"),
    "perfil-canal_preferido": ("canal_preferido", "Canal preferido"),
    "perfil-disponibilidad_cliente": ("disponibilidad_cliente", "Disponibilidad habitual"),
}
TITULO_CAMBIOS_PERSONALES = "Datos personales actualizados"


def valores_personales(c):
    return {k: str(c.get(col) or "").strip() for k, (col, _) in CAMPOS_PERSONALES.items()}


def cambios_personales(base, f, *, validar=True):
    from services.perfiles import OPCIONES
    nuevos = {k: str(f.get(k, base[k]) or "").strip() for k in CAMPOS_PERSONALES}
    if validar:
        if not nuevos["name"]:
            raise ValueError("Indica un nombre.")
        for k in ("perfil-canal_preferido", "perfil-disponibilidad_cliente"):
            if nuevos[k] and nuevos[k] not in OPCIONES[k[7:]]:
                raise ValueError("Opción inválida: " + CAMPOS_PERSONALES[k][1])
    return {k: {"antes": base[k], "despues": v} for k, v in nuevos.items() if v != base[k]}


def leer_cambios_personales(detalle):
    try:
        d = json.loads(detalle)
        if d.get("version") != 1 or not isinstance(d.get("cambios"), dict):
            return {}
        cambios = d["cambios"]
        if not cambios or not set(cambios) <= CAMPOS_PERSONALES.keys():
            return {}
        if not all(isinstance(v, dict) and set(v) == {"antes", "despues"} and
                   all(isinstance(x, str) for x in v.values()) for v in cambios.values()):
            return {}
        return cambios
    except (ValueError, TypeError, AttributeError):
        return {}


def recuperar_personal(con, cid, eid):
    c = get_client(cid, con)
    if c.get("estado_cliente") == "Inactivo":
        raise ValueError("La ficha está archivada y es de consulta.")
    r = con.execute("SELECT detalle FROM bitacora WHERE id_evento=? AND id_cliente=? AND categoria='Cliente' AND titulo=?",
                    (eid, cid, TITULO_CAMBIOS_PERSONALES)).fetchone()
    cambios = leer_cambios_personales(r[0]) if r else {}
    if not cambios:
        raise ValueError("Este evento no conserva valores anteriores recuperables.")
    base = valores_personales(c)
    return base, {**base, **{k: v["antes"] for k, v in cambios.items()}}


def editar_personal(con, cid, f, *, base_esperada=None):
    c = get_client(cid, con)
    if c.get("estado_cliente") == "Inactivo":
        raise ValueError("La ficha está archivada y es de consulta.")
    base = valores_personales(c)
    if base_esperada is not None and base != base_esperada:
        raise ValueError("La ficha cambió desde que la abriste. Cierra la edición y vuelve a abrirla para revisar los datos actuales.")
    cambios = cambios_personales(base, f)
    if not cambios:
        raise ValueError("No hay cambios para guardar.")
    # Solo se escriben campos personales modificados, sin recalcular el perfil técnico.
    con.execute("UPDATE clientes SET " + ",".join(CAMPOS_PERSONALES[k][0] + "=?" for k in cambios) + " WHERE id_cliente=?",
                (*[v["despues"] or (None if k.startswith("perfil-") else "") for k, v in cambios.items()], cid))
    event(con, cid, c["id_instalacion"], hoy(), "Cliente", TITULO_CAMBIOS_PERSONALES,
          json.dumps({"version": 1, "cambios": cambios}, ensure_ascii=False))
    return cambios


def ficha_para_alta(cid):
    with connection() as con:
        c = get_client(cid, con)
        if c.get("estado_cliente") == "Inactivo":
            raise ValueError("Selecciona una ficha activa.")
        i = dict(con.execute("SELECT * FROM instalaciones WHERE id_instalacion=?", (c["id_instalacion"],)).fetchone())
    return {**i, **c}


def impedimentos_archivo(con, cid):
    avisos = []
    visitas = con.execute("SELECT id_visita FROM agenda WHERE id_cliente=? AND estado IN ('Confirmada','Agendada')", (cid,)).fetchall()
    if visitas:
        avisos.append("Visitas por resolver: " + ", ".join(r[0] for r in visitas))
    if con.execute("SELECT 1 FROM sqlite_master WHERE name='jornada_solicitudes'").fetchone():
        solicitudes = con.execute("SELECT id FROM jornada_solicitudes WHERE cid=? AND estado='Pendiente'", (cid,)).fetchall()
        if solicitudes:
            avisos.append("Solicitudes pendientes: " + ", ".join(str(r[0]) for r in solicitudes))
    return avisos


def archivar_ficha(con, cid, motivo, *, manual=True):
    c = get_client(cid, con)
    if c.get("estado_cliente") == "Inactivo":
        raise ValueError("La ficha ya está archivada.")
    motivo_original = motivo
    motivo = str(motivo or "").strip()
    if not motivo:
        raise ValueError("Indica el motivo de archivo.")
    avisos = impedimentos_archivo(con, cid)
    if avisos:
        raise ValueError("Antes de archivar, resuelve las gestiones en Agenda. " + "; ".join(avisos))
    guardar(con, cid, {"estado_cliente": "Inactivo", "fecha_archivo": str(hoy()), "motivo_archivo": motivo})
    # No confundir el fin del servicio con una reparación técnica.
    a = con.execute("SELECT id_alerta FROM alertas WHERE id_cliente=? AND estado='Activa'", (cid,)).fetchall()
    for r in a:
        con.execute("UPDATE alertas SET estado='No vigente',fecha_cierre=? WHERE id_alerta=?", (str(hoy()), r[0]))
        event(con, cid, c["id_instalacion"], hoy(), "Archivo", "Alerta retirada por archivo", "Fin de seguimiento de esta ficha; no implica reparación.", r[0])
    if con.execute("SELECT 1 FROM sqlite_master WHERE name='centro_notificaciones'").fetchone():
        from services.tiempo_agenda import ahora
        from services.centro_notificaciones import esquema_notificaciones
        esquema_notificaciones(con)
        con.execute("UPDATE centro_notificaciones SET archivada_utc=?,motivo_archivo='Ficha archivada' WHERE cid=? AND archivada_utc IS NULL", (int(ahora().timestamp()), cid))
    event(con, cid, c["id_instalacion"], hoy(), "Archivo", "Ficha archivada", "Archivo registrado." if manual else motivo, manuales=[("Motivo de archivo",motivo_original)] if manual else ())


def reemplazar_ficha(con, cid, f):
    motivo = f.get("alta-motivo")
    if motivo not in MOTIVOS_REEMPLAZO or f.get("alta-confirmar") != "Sí":
        raise ValueError("Selecciona el motivo y confirma el archivo de la ficha anterior.")
    c = get_client(cid, con)
    if c.get("estado_cliente") == "Inactivo":
        raise ValueError("La ficha anterior ya está archivada.")
    avisos = impedimentos_archivo(con, cid)
    if avisos:
        raise ValueError("Resuelve las gestiones en Agenda antes de continuar. " + "; ".join(avisos))
    anterior = con.execute("SELECT * FROM instalaciones WHERE id_instalacion=?", (c["id_instalacion"],)).fetchone()
    misma_direccion = clave_direccion(c.get("comuna"), c.get("calle"), c.get("numero_sintetico")) == clave_direccion(f.get("comuna"), f.get("perfil-calle"), f.get("perfil-numero_sintetico"))
    mismas_coords = all(as_num(f.get(k)) is not None and as_num(anterior[k]) is not None and abs(as_num(f[k])-as_num(anterior[k])) < 1e-8 for k in ("lat", "lon"))
    if motivo != "Cambio de domicilio" and not (misma_direccion and mismas_coords):
        raise ValueError("Si cambia la propiedad o su ubicación, selecciona Cambio de domicilio.")
    if motivo == "Cambio de domicilio" and misma_direccion and mismas_coords:
        raise ValueError("Indica la nueva propiedad para el cambio de domicilio.")
    tecnico = datos_equipamiento(con, f)
    if motivo == "Ampliación de instalación" and tecnico["cantidad_paneles"] <= anterior["cantidad_paneles"]:
        raise ValueError("Una ampliación debe aumentar la cantidad de paneles.")
    if motivo == "Reemplazo de equipamiento" and all(tecnico[k] == anterior[k] for k in ("id_modelo_panel","id_modelo_inversor","cantidad_paneles","orientacion","inclinacion_grados","tipo_montaje")):
        raise ValueError("No se detectaron cambios de equipamiento.")
    # Fecha de incorporación de la nueva configuración, no la antigüedad física original.
    f = {**f, "install-date": str(hoy())}
    con.execute("SAVEPOINT reemplazo_ficha")
    try:
        nuevo = add_client(con, f)
        guardar(con, nuevo, {"ficha_anterior": cid})
        if misma_direccion and mismas_coords:
            guardar(con, nuevo, {"fuente_calle": c.get("fuente_calle")})
            con.execute("UPDATE instalaciones SET fuente_ubicacion=? WHERE id_instalacion=(SELECT id_instalacion FROM clientes WHERE id_cliente=?)", (anterior["fuente_ubicacion"], nuevo))
        if motivo != "Cambio de domicilio":
            estado = con.execute("SELECT ultima_preventiva FROM estado_mantenimiento WHERE id_cliente=?", (cid,)).fetchone()
            base = (estado[0] if estado else None) or c.get("base_preventiva_heredada") or anterior["fecha_instalacion"]
            guardar(con, nuevo, {"base_preventiva_heredada": str(base)[:10]})
            sync_maintenance(con, nuevo)
        nuevo_iid = get_client(nuevo, con)["id_instalacion"]
        archivar_ficha(con, cid, motivo + " · Nueva ficha " + nuevo, manual=False)
        event(con, nuevo, nuevo_iid, hoy(), "Instalación", "Ficha vinculada a " + cid,
              motivo + ". Historial anterior disponible en " + c["id_instalacion"] + ". No se trasladan mediciones ni se presume reparación.", cid)
        con.execute("RELEASE reemplazo_ficha")
    except Exception:
        con.execute("ROLLBACK TO reemplazo_ficha")
        con.execute("RELEASE reemplazo_ficha")
        raise
    return nuevo

# ---------- Consultas y filtros de cartera ----------

TIPOS = ("Interrupción de generación", "Sin comunicación", "Bajo rendimiento")


def normalizar(texto):
    return "".join(
        c
        for c in unicodedata.normalize("NFD", str(texto).casefold())
        if not unicodedata.combining(c)
    )


def datos_cartera():
    c = cartera(include_loss=False).copy()
    a = active_alerts()
    tipos = (
        a[a.tipo_alerta.isin(TIPOS)]
        .groupby("id_instalacion")
        .tipo_alerta.agg(set)
        .to_dict()
    )
    with connection() as con:
        observadas = {
            r[0]
            for r in con.execute(
                "SELECT DISTINCT id_instalacion FROM monitoreo WHERE energia_observada_kwh IS NOT NULL"
            )
        }

    def estados(iid):
        t = tipos.get(iid, set())
        return tuple(x for x in TIPOS if x in t) or (
            ("Sin alertas energéticas",)
            if iid in observadas
            else ("Sin datos observados",)
        )

    c["estado_tecnico"] = c.id_instalacion.map(estados)
    c["potencia_mostrada"] = pd.to_numeric(
        c["potencia_dc_kwp"], errors="coerce"
    ).fillna(pd.to_numeric(c["potencia_instalacion_kw"], errors="coerce"))
    return c


def filtrar_cartera(c, search=None, town=None, estado="todos", orden="nombre"):
    c = c.copy()
    if search:
        q = normalizar(search).strip()
        mask = c.id_cliente.astype(str).map(normalizar).str.contains(
            q, regex=False
        ) | c.nombre_completo.astype(str).map(normalizar).str.contains(q, regex=False)
        c = c[mask].copy()
    if town:
        c = c[c.comuna.eq(town)].copy()
    if estado in ("Activo", "Inactivo"):
        c = c[c.estado_cliente.eq(estado)].copy()
    c["_nombre"] = c.nombre_completo.map(normalizar)
    column, asc = {
        "nombre": ("_nombre", True),
        "nombre_desc": ("_nombre", False),
        "potencia": ("potencia_mostrada", True),
        "potencia_desc": ("potencia_mostrada", False),
        "paneles": ("cantidad_paneles", True),
        "paneles_desc": ("cantidad_paneles", False),
    }.get(orden, ("_nombre", True))
    cols = [column] + ([] if column == "_nombre" else ["_nombre"]) + ["id_cliente"]
    return c.sort_values(
        cols, ascending=[asc] + [True] * (len(cols) - 1), na_position="last"
    ).drop(columns="_nombre")


def paginar(c, page=1, size=10):
    size = int(size) if str(size) in ("5", "10", "20", "50") else 10
    pages = max(1, math.ceil(len(c) / size))
    page = max(1, min(int(page or 1), pages))
    start = (page - 1) * size
    return c.iloc[start : start + size], page, pages, start


# ---------- Geocodificación de altas (Photon / OpenStreetMap) ----------

def buscar_direcciones(comuna, calle, numero):
    """Consulta explícita, acotada a Chile; no transmite datos del cliente."""
    import requests
    comuna, calle, numero = (str(v or '').strip() for v in (comuna, calle, numero))
    if not comuna or len(calle) < 3 or not numero:
        raise ValueError('Selecciona comuna e indica calle y número antes de buscar.')
    if any(len(v) > 150 for v in (comuna, calle, numero)):
        raise ValueError('La dirección es demasiado larga.')
    # Consulta mínima comprobada en el entorno de Solar Manager.
    # El país y la comuna se validan también al interpretar los resultados.
    params = {'q': f'{calle} {numero}, {comuna}, Chile', 'limit': 5}
    def consultar(parametros):
        r = requests.get('https://photon.komoot.io/api/', params=parametros,
                         headers={'User-Agent': 'SolarManager-UV/1.0 (solar.manager.contacto@gmail.com)'}, timeout=15)
        r.raise_for_status()
        return interpretar_direcciones(r.json(), comuna, numero)
    try:
        resultados = consultar(params)
        if not resultados:
            # Una búsqueda adicional por calle, nunca sustituye el número por otro.
            resultados = consultar({**params, 'q': f'{calle}, {comuna}, Chile'})
        return resultados
    except (requests.RequestException, ValueError) as exc:
        raise ValueError('No se pudo consultar el buscador de direcciones. Intenta nuevamente o ingresa las coordenadas manualmente.') from exc


def interpretar_direcciones(datos, comuna, numero):
    """No trata un centro de calle ni otro número como domicilio exacto."""
    if not isinstance(datos, dict) or not isinstance(datos.get('features'), list):
        raise ValueError('El buscador devolvió una respuesta inesperada.')
    resultados, vistos = [], set()
    features = sorted(datos['features'], key=lambda x: not bool((x.get('properties') or {}).get('housenumber')) if isinstance(x, dict) and isinstance(x.get('properties'), dict) else True)
    for feature in features:
        if not isinstance(feature, dict):
            continue
        p, g = feature.get('properties'), feature.get('geometry')
        if not isinstance(p, dict) or not isinstance(g, dict) or g.get('type') != 'Point':
            continue
        if str(p.get('countrycode', '')).upper() != 'CL':
            continue
        localidades = [p.get(k) for k in ('city', 'district', 'locality', 'municipality') if p.get(k)]
        if not localidades and p.get('county'):
            localidades = [p['county']]
        if normalizar(comuna) not in [normalizar(x) for x in localidades]:
            continue
        tipo = p.get('type')
        calle = str(p.get('street') or (p.get('name') if tipo == 'street' else '') or '').strip()
        if not calle:
            continue
        coords = g.get('coordinates')
        if not isinstance(coords, (tuple, list)) or len(coords) < 2:
            continue
        lon, lat = as_num(coords[0]), as_num(coords[1])
        if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        num_osm = str(p.get('housenumber') or '').strip()
        # Otro número no es una alternativa válida para el domicilio solicitado.
        if num_osm and normalizar(num_osm) != normalizar(numero):
            continue
        if not num_osm and tipo != 'street':
            continue
        coincide = bool(num_osm)
        num = num_osm if coincide else numero
        key = (normalizar(calle), num, round(lat, 6), round(lon, 6))
        if key in vistos:
            continue
        vistos.add(key)
        resultados.append(dict(calle=calle, numero=num, comuna=comuna, lat=lat, lon=lon,
                               exacta=coincide, localidad=', '.join(dict.fromkeys(str(x) for x in localidades))))
    return sorted(resultados, key=lambda r: not r['exacta'])[:8]


def clave_direccion(comuna, calle, numero):
    """Identidad de los campos visibles; conserva el número como texto."""
    return [str(v if v is not None else "").strip() for v in (comuna, calle, numero)]


def transicion_direccion(estado, actual, evento, valor=None):
    """Decide una transición del formulario sin Dash ni consultas externas.

    La dirección vigente se actualiza también al elegir una coincidencia.
    Así, los cambios producidos por la propia selección no se confunden
    con una edición manual posterior.
    """
    estado = estado or {"direccion": ["", "", ""], "resultados": []}
    nuevo = {"direccion": list(actual), "resultados": []}
    if evento == "buscar":
        return "buscar", nuevo, None
    if actual != estado.get("direccion"):
        return "limpiar", nuevo, None
    if evento == "seleccionar" and valor is not None:
        try:
            i = int(valor)
            resultados = estado["resultados"]
            if not 0 <= i < len(resultados):
                return "ignorar", estado, None
            r = resultados[i]
            direccion = clave_direccion(r["comuna"], r["calle"], r["numero"])
            if direccion[0] != actual[0]:
                return "limpiar", nuevo, None
            return "seleccionar", {**estado, "direccion": direccion}, r
        except (KeyError, IndexError, TypeError, ValueError):
            pass
    return "ignorar", estado, None


def referencia_coordenadas_manual(actual, lat, lon):
    """Confirma explícitamente un punto manual para la dirección vigente."""
    import json
    a, b = as_num(lat), as_num(lon)
    if not actual[0] or not actual[1] or a is None or b is None or not (-90 <= a <= 90 and -180 <= b <= 180):
        raise ValueError("Completa la dirección y ambas coordenadas válidas.")
    return json.dumps(dict(comuna=actual[0], calle=actual[1], numero=actual[2],
                           lat=a, lon=b, manual=True), ensure_ascii=False)


def referencia_anterior(meta, estado, actual, lat, lon):
    """Retiene procedencia; marca un punto manual previo si cambia su dirección."""
    if meta:
        return meta
    anterior = (estado or {}).get("direccion")
    if anterior and anterior != actual:
        try:
            return referencia_coordenadas_manual(anterior, lat, lon)
        except ValueError:
            pass
    return ""


def seleccion_corresponde_direccion(f):
    import json
    try:
        dato = json.loads(f.get("alta-fuente-ubicacion") or "{}")
        if not isinstance(dato, dict) or not dato:
            return False
        return clave_direccion(dato.get("comuna"), dato.get("calle"), dato.get("numero")) == clave_direccion(
            f.get("comuna"), f.get("perfil-calle"), f.get("perfil-numero_sintetico")
        )
    except (ValueError, TypeError):
        return False


def fuente_direccion(f):
    """La procedencia solo se conserva mientras coincidan los campos elegidos."""
    import json
    if not seleccion_corresponde_direccion(f):
        return "Registro manual"
    dato = json.loads(f["alta-fuente-ubicacion"])
    if dato.get("manual") is True:
        return "Registro manual"
    for clave in ("lat", "lon"):
        a, b = as_num(dato.get(clave)), as_num(f.get(clave))
        if a is None or b is None or abs(a - b) > 1e-8:
            return "Registro manual"
    if dato.get("fuente_heredada"):
        return str(dato["fuente_heredada"])
    return "Photon / OpenStreetMap (número coincidente)" if dato.get("exacta") is True else "Photon / OpenStreetMap (aproximación de calle)"


def referencia_coordenadas_existente(actual, lat, lon, fuente):
    """Precarga la procedencia registrada sin inventar coincidencias nuevas."""
    meta = json.loads(referencia_coordenadas_manual(actual, lat, lon))
    if fuente and str(fuente).strip() and fuente != 'Registro manual':
        meta.pop('manual', None)
        meta['fuente_heredada'] = str(fuente)
    return json.dumps(meta, ensure_ascii=False)
