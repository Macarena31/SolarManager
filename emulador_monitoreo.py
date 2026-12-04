"""Proceso opcional: emite telemetría aunque Dash no esté en ejecución."""
import argparse
import time
from database import init_db
from services.monitoreo_vivo import actualizar
from services.generacion_energetica import PASO


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--una-vez', action='store_true', help='Actualizar con la fecha y hora reales y salir.')
    args=parser.parse_args()
    init_db()
    try:
        while True:
            dias, registros, activas=actualizar()
            print(f'Consolidación: {dias} días / {registros} registros nuevos. Emulación: {activas} instalaciones.', flush=True)
            if args.una_vez: break
            time.sleep(PASO - time.time() % PASO + .05)
    except KeyboardInterrupt:
        pass


if __name__=='__main__':
    main()
