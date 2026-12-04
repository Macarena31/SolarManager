"""Arranque seguro con fecha configurable, sin cambiar el historial energético."""
import argparse
from datetime import date
from config import CORTE
from database import connection, init_db
from services.fechas import configurar_fecha, hoy, to_date
from services.generacion_energetica import reloj
from services.mantenimientos import sincronizar_cartera


def ultima_fecha(con):
    fechas = [CORTE]
    for tabla, columna in [('estado_mantenimiento','fecha_referencia'), ('mantenimientos','fecha'), ('bitacora','fecha'), ('contactos','fecha'), ('gestion_alertas','fecha')]:
        valor = con.execute(f'SELECT MAX(substr({columna},1,10)) FROM {tabla}').fetchone()[0]
        if valor:
            fechas.append(to_date(valor))
    return max(fechas)


def preparar_reloj(fecha=None, real=False):
    init_db()
    with connection() as con:
        ultima = ultima_fecha(con)
        elegida = reloj().date() if real else to_date(fecha) if fecha else ultima
        if elegida < ultima:
            raise ValueError(f'No se puede retroceder de {ultima} a {elegida} en esta base. Usa una copia anterior para repetir un escenario.')
        configurar_fecha(elegida, real=real)
        sincronizar_cartera(con)
    return hoy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--fecha', type=date.fromisoformat, help='Fecha de demostración AAAA-MM-DD')
    group.add_argument('--real', action='store_true', help='Usar la fecha local al iniciar')
    args = parser.parse_args()
    try:
        preparar_reloj(args.fecha, args.real)
    except ValueError as exc:
        parser.error(str(exc))
    from solarmanager import app
    if args.real:
        from services.monitoreo_vivo import iniciar_emulador
        iniciar_emulador()
    print(f'Solar Manager · fecha operativa: {hoy():%d/%m/%Y}')
    app.run(host='127.0.0.1', port=8050, debug=False)


if __name__ == '__main__':
    main()
