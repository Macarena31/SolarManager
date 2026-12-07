"""Referencias revisadas y alcance de los manuales locales. No diagnostica causas."""
from pathlib import Path

FUENTES = {
    'sec': ('SEC · Instrucción técnica RGR N.º 02/2024', 'SEC RGR_N_02-2024 Ejecucion de las instalaciones fotovoltaicas.pdf'),
    'canadian': ('Canadian Solar · Installation Manual EN rev. 3.1', 'CanadianSolar_Installation-Manual_PV-Modules_EN-v3.1-EN.pdf'),
    'jinko': ('JinkoSolar · Global Installation Manual 20240814 A1', 'JinkoSolar Global Installation Manual_20240814_A1.pdf'),
    'trina': ('Trina Solar · Vertex Series 210 User Manual UM-M-0002', 'Trina Vertex Series 210 Solar Modules User Manual (UM-M-0002).pdf'),
    'solis_mini': ('Solis · S6 Mini Single Phase Inverter Manual v1.52', 'Solis_Manual_S6-GR1P_M_V1.52.pdf'),
    'solis': ('Solis · S6 Single Phase Inverter User Manual', 'Solis_Manual_S6-GR1P25-6K-S_FN_EUR_V1120240429.pdf'),
}
PANELES = {
    'CS6W-550MS': ('canadian', [
        ('Inspeccionar visualmente los módulos: fisuras, daños y conexiones deterioradas.', '§8, p. 44'),
        ('Evaluar acumulación de suciedad, hojas y otros residuos sobre los módulos.', '§7–8, pp. 43–44'),
    ]),
    'JKM585N-72HL4-BDV': ('jinko', [
        ('Inspeccionar daños visibles, corrosión y estado de los soportes.', '§6.1, p. 20'),
        ('Comprobar si existen obstáculos o materiales que producen sombra.', '§6.1, p. 20'),
        ('Evaluar suciedad superficial y necesidad de limpieza según el manual.', '§6.2, pp. 20–21'),
        ('Revisar deterioro visible de cables, conectores y cajas de conexión.', '§6.3, p. 21'),
    ]),
    'TSM-500DE18M(II)': ('trina', [
        ('Inspeccionar daños visibles en módulos, cajas de conexión y soportes.', '§7.1, p. 35'),
        ('Comprobar sombreado por vegetación u obstáculos.', '§7.1, p. 35'),
        ('Evaluar necesidad de limpieza de los módulos.', '§7.3, p. 36'),
        ('Revisar estado de conectores, corrosión y deterioro de cables.', '§7.2, p. 36'),
    ]),
}
SOLIS = {f'S6-GR1P{x}K-S' for x in ('2.5','3','3.6','4','4.6','5','6')}

SOLIS_MINI = {f'S6-GR1P{x}K-M' for x in ('0.7','1','1.5','2','2.5','3','3.6')}


def comprobaciones(modelo_panel, modelo_inversor, tipos):
    """Orden operativo propuesto por Solar Manager, no por fabricantes."""
    items = []
    faltantes = []
    def add(grupo, texto, fuente=None, seccion=None):
        items.append(dict(grupo=grupo, texto=texto, fuente=fuente, seccion=seccion))
    remota = bool(tipos) and set(tipos) == {'Sin comunicación'}
    if remota:
        add('1 · Verificación remota', 'Comprobar la última transmisión y consultar al cliente por conectividad; no solicitar manipulación eléctrica.')
        add('1 · Verificación remota', 'Si persiste la falta de datos, evaluar necesidad de visita. No inferir producción cero por falta de comunicación.')
    else:
        add('1 · Seguridad', 'Revisar procedimientos de operación, emergencia y análisis de riesgos; confirmar personal cualificado y protección apropiada.', 'sec', '§25, pp. 55–56')
        add('1 · Seguridad', 'Considerar energizados los módulos expuestos a la luz. No intervenir sin aplicar el procedimiento de seguridad correspondiente.', 'sec', '§25, p. 56')
        add('2 · Evidencia', 'Revisar historial energético, comunicaciones y mantenimiento; registrar la situación inicial antes de intervenir.')
    if modelo_inversor in SOLIS:
        add('1 · Verificación remota' if remota else '2 · Evidencia', 'Consultar mensajes de alarma registrados en la aplicación del inversor y contrastarlos con el manual del modelo.', 'solis', '§6.3, p. 32; §8, pp. 41–45')
        if not remota:
            add('3 · Inspección del equipo', 'Evaluar suciedad del disipador y estado de indicadores; consultar precauciones del manual antes de cualquier limpieza.', 'solis', '§7, p. 40')
    elif modelo_inversor in SOLIS_MINI:
        manual = Path(__file__).resolve().parents[1] / 'ingenieria_datos' / 'documentacion' / FUENTES['solis_mini'][1]
        if manual.is_file():
            add('1 · Verificación remota' if remota else '2 · Evidencia', 'Registrar los mensajes de alarma disponibles y contrastarlos con la tabla de fallas del fabricante. En caso de visita, observar el estado de los indicadores LED.', 'solis_mini', '§3.2, p. 8; §8, pp. 46–49')
            if not remota:
                add('3 · Inspección del equipo', 'Evaluar si el disipador requiere limpieza y consultar las precauciones del fabricante. El inversor no requiere mantenimiento periódico propio.', 'solis_mini', '§7, p. 46')
        else:
            faltantes.append(f'Inversor {modelo_inversor}: falta incorporar el archivo local del manual verificado ({FUENTES["solis_mini"][1]}). Consultar el manual antes de intervenir.')
    else:
        faltantes.append(f'Inversor {modelo_inversor or "sin modelo"}: no hay manual específico verificado. Obtenerlo antes de aplicar procedimientos de diagnóstico o mantenimiento del equipo.')
    if not remota:
        if modelo_panel in PANELES:
            fuente, reglas = PANELES[modelo_panel]
            for texto, seccion in reglas:
                add('3 · Inspección del equipo', texto, fuente, seccion)
        else:
            faltantes.append(f'Panel {modelo_panel or "sin modelo"}: falta manual compatible verificado.')
        add('4 · Seguimiento', 'Registrar hallazgos, trabajo efectuado y mediciones posteriores. Una intervención registrada no demuestra recuperación sostenida.')
    return items, faltantes
