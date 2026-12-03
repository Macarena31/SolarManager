"""Configuración compartida del proyecto."""
from datetime import date
from pathlib import Path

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
