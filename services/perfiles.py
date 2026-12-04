"""Perfil operativo sintético, independiente del modelo energético."""

import hashlib
import random
import math

CAMPOS = {
    "calle": "TEXT",
    "numero_sintetico": "TEXT",
    "fuente_calle": "TEXT",
    "tipo_propiedad": "TEXT",
    "pisos": "INTEGER",
    "cubierta": "TEXT",
    "ubicacion_paneles": "TEXT",
    "dificultad_acceso": "TEXT",
    "equipamiento": "TEXT",
    "observaciones_acceso": "TEXT",
    "canal_preferido": "TEXT",
    "disponibilidad_cliente": "TEXT",
    "estado_cliente": "TEXT",
    "duracion_estimada_min": "INTEGER",
    "perfil_origen": "TEXT",
    "ficha_anterior": "TEXT",
    "fecha_archivo": "TEXT",
    "motivo_archivo": "TEXT",
    "base_preventiva_heredada": "TEXT",
}
OPCIONES = {
    "tipo_propiedad": ["Casa", "Parcela", "Casa en condominio"],
    "cubierta": ["Teja", "Zinc", "Hormigón"],
    "ubicacion_paneles": ["Sobre techumbre", "Sobre suelo", "Otro"],
    "dificultad_acceso": ["Baja", "Media", "Alta"],
    "canal_preferido": ["WhatsApp", "Correo"],
    "estado_cliente": ["Activo", "Inactivo"],
    "disponibilidad_cliente": [
        "Lunes a viernes · mañana",
        "Lunes a viernes · tarde",
        "Lunes a viernes · flexible",
        "A coordinar",
    ],
}
ETIQUETAS = {
    "calle": "Calle",
    "numero_sintetico": "Número de domicilio",
    "tipo_propiedad": "Tipo de propiedad",
    "pisos": "Número de pisos",
    "cubierta": "Material de cubierta",
    "ubicacion_paneles": "Ubicación de paneles",
    "dificultad_acceso": "Dificultad de acceso",
    "equipamiento": "Equipamiento previsto",
    "observaciones_acceso": "Observaciones de acceso",
    "canal_preferido": "Canal preferido",
    "disponibilidad_cliente": "Disponibilidad habitual",
    "estado_cliente": "Estado del cliente",
    "duracion_estimada_min": "Duración preventiva estimada (min)",
}
EDITABLES = [k for k in ETIQUETAS if k != "duracion_estimada_min"]


def duracion(n, dificultad):
    if not n or dificultad not in OPCIONES["dificultad_acceso"]:
        return None
    return 15 * math.ceil(
        (30 + 5 * int(n) + {"Baja": 0, "Media": 15, "Alta": 30}[dificultad]) / 15
    )


def sintetico(cid, n, montaje):
    rng = random.Random(
        int(
            hashlib.sha256(("SolarManager-perfil-2026:" + cid).encode()).hexdigest(), 16
        )
    )
    tipo = rng.choices(OPCIONES["tipo_propiedad"], [70, 15, 15])[0]
    pisos = (
        rng.choices([1, 2, 3], [55, 40, 5])[0]
        if tipo != "Parcela"
        else rng.choice([1, 2])
    )
    dificultad = rng.choice(
        {1: ["Baja", "Baja", "Media"], 2: ["Media", "Media", "Alta"], 3: ["Alta"]}[
            pisos
        ]
    )
    return dict(
        numero_sintetico=str(rng.randint(100, 2499)),
        tipo_propiedad=tipo,
        pisos=pisos,
        cubierta=rng.choice(OPCIONES["cubierta"]),
        ubicacion_paneles="Sobre techumbre"
        if "techumbre" in str(montaje).lower()
        else None,
        dificultad_acceso=dificultad,
        equipamiento={
            "Baja": "Escalera adecuada y EPP",
            "Media": "Escalera extensible y EPP",
            "Alta": "Evaluar acceso seguro y protección anticaídas",
        }[dificultad],
        observaciones_acceso="Coordinar ingreso por portería"
        if tipo == "Casa en condominio"
        else "Coordinar acceso antes de la visita",
        canal_preferido=rng.choice(OPCIONES["canal_preferido"]),
        disponibilidad_cliente=rng.choice(OPCIONES["disponibilidad_cliente"]),
        estado_cliente="Activo",
        duracion_estimada_min=duracion(n, dificultad),
        perfil_origen="Sintético",
    )


def migrar(con):
    existentes = {r[1] for r in con.execute("PRAGMA table_info(clientes)")}
    for k, t in CAMPOS.items():
        if k not in existentes:
            con.execute(f"ALTER TABLE clientes ADD COLUMN {k} {t}")
    filas = con.execute(
        "SELECT c.id_cliente,i.cantidad_paneles,i.tipo_montaje FROM clientes c LEFT JOIN instalaciones i USING(id_instalacion) WHERE c.perfil_origen IS NULL"
    ).fetchall()
    for cid, n, montaje in filas:
        # Solo IDs del escenario inicial; altas manuales no reciben datos inventados.
        p = (
            sintetico(cid, n, montaje)
            if cid in {f"CLI{i:03}" for i in range(1, 51)}
            else {"perfil_origen": "Manual", "estado_cliente": "Activo"}
        )
        guardar(con, cid, p)


def guardar(con, cid, p):
    if not p:
        return
    if not set(p) <= CAMPOS.keys():
        raise ValueError("Campo de perfil desconocido")
    con.execute(
        "UPDATE clientes SET " + ",".join(k + "=?" for k in p) + " WHERE id_cliente=?",
        (*p.values(), cid),
    )


def actualizar(con, cid, f):
    p = {}
    for k in EDITABLES:
        if "perfil-" + k not in f:
            continue
        v = f["perfil-" + k]
        v = str(v).strip() if v is not None else None
        if not v:
            v = None
        if k in OPCIONES and v is not None and v not in OPCIONES[k]:
            raise ValueError("Opción inválida: " + ETIQUETAS[k])
        if k == "pisos" and v is not None:
            if not v.isdigit() or not 1 <= int(v) <= 20:
                raise ValueError("Número de pisos inválido")
            v = int(v)
        if k == "estado_cliente" and v is None:
            v = "Activo"
        p[k] = v
    row = con.execute(
        "SELECT c.calle,c.dificultad_acceso,i.cantidad_paneles,i.tipo_montaje FROM clientes c JOIN instalaciones i USING(id_instalacion) WHERE c.id_cliente=?",
        (cid,),
    ).fetchone()
    if "calle" in p and p["calle"] != row[0]:
        p["fuente_calle"] = "Manual" if p["calle"] else None
    if "techumbre" in str(row[3]).lower() and p.get("ubicacion_paneles") not in (
        None,
        "Sobre techumbre",
    ):
        raise ValueError("La ubicación contradice el montaje técnico registrado.")
    p["duracion_estimada_min"] = duracion(row[2], p.get("dificultad_acceso", row[1]))
    guardar(con, cid, p)


def direccion(calle, numero, comuna):
    import pandas as pd

    if pd.isna(calle) or not str(calle).strip():
        return "Calle pendiente · " + str(comuna)
    return (
        str(calle)
        + (f" {numero}" if pd.notna(numero) and str(numero).strip() else "")
        + ", "
        + str(comuna)
    )
