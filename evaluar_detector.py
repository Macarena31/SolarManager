"""Comparación retrospectiva descriptiva; no estima exactitud en instalaciones reales."""

from database import read
from services.gestion_recomendaciones import detectar
from config import INICIO, FIN
import pandas as pd


def evaluar(m, incidentes, perdida, dias):
    ep = detectar(m, perdida, dias)
    refs = incidentes.copy()
    refs["inicio"] = pd.to_datetime(refs.fecha_inicio)
    refs["fin"] = pd.to_datetime(refs.fecha_resolucion).fillna(pd.Timestamp(FIN))
    refs = refs[(refs.inicio <= pd.Timestamp(FIN)) & (refs.fin >= pd.Timestamp(INICIO))]
    tipos = {
        "Generación intermitente": "Bajo rendimiento",
        "Sobretemperatura del inversor": "Bajo rendimiento",
        "Bajo rendimiento energético": "Bajo rendimiento",
        "Pérdida de comunicación WiFi": "Sin comunicación",
        "Interrupción total de generación": "Interrupción de generación",
    }
    encontrados = 0
    delays = []
    coincidentes = set()
    for r in refs.itertuples():
        hit = ep[
            (ep.id_instalacion == r.id_instalacion)
            & (ep.tipo_alerta == tipos.get(r.tipo_incidente))
            & (ep.inicio <= r.fin)
            & (ep.fin >= r.inicio)
            & (ep.deteccion <= r.fin)
        ]
        if len(hit):
            encontrados += 1
            coincidentes.update(hit.index)
            delays.append(
                max(0, (hit.deteccion.min() - max(r.inicio, pd.Timestamp(INICIO))).days)
            )
    return {
        "perdida_pct": perdida,
        "dias": dias,
        "episodios": len(ep),
        "incidentes_referencia": len(refs),
        "incidentes_con_coincidencia": encontrados,
        "episodios_sin_incidente_coincidente": len(ep) - len(coincidentes),
        "mediana_retraso_dias": pd.Series(delays, dtype=float).median(),
    }


if __name__ == "__main__":
    m = read("monitoreo")
    i = read("incidentes")
    print(
        pd.DataFrame(
            [evaluar(m, i, p, d) for p, d in [(10, 2), (15, 3), (20, 5)]]
        ).to_string(index=False)
    )
    print(
        "\nCoincidencia temporal y de tipo, no confirmación causal. Se considera fecha de resolución inclusiva. Episodios sin incidente coincidente no son necesariamente falsas alarmas (p. ej., suciedad). Comparación descriptiva en el mismo escenario, sin validación independiente."
    )
