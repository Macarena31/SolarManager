"""Configura Gmail una vez por usuario de Windows. No inicia Dash ni envía mensajes."""
from getpass import getpass, GetPassWarning
import argparse
import warnings
from services.plantillas_correo_solar import REMITENTE
from services import credenciales_windows as cred


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--eliminar', action='store_true', help='Quitar la credencial local guardada.')
    args = parser.parse_args()
    print(f'Solar Manager · {REMITENTE}')
    try:
        if args.eliminar:
            cred.eliminar(REMITENTE)
            print('Credencial local eliminada. Reinicia Solar Manager. Esto no la revoca en Google.')
            return 0
        # Comprobar que el almacén esté disponible antes de pedir un secreto.
        cred.leer(REMITENTE)
        with warnings.catch_warnings():
            warnings.simplefilter('error', GetPassWarning)
            password = getpass('Contraseña de aplicación de Google (entrada oculta): ')
        from services.gmail_operativo import autorizar_sesion
        autorizar_sesion(password)
        cred.guardar(REMITENTE, password)
        del password
        print('Envío y recepción verificados. Credencial guardada en Windows.')
        print('Ahora inicia la aplicación con: python solarmanager.py')
        return 0
    except (KeyboardInterrupt, EOFError, GetPassWarning):
        print('\nConfiguración cancelada. Utiliza una terminal con entrada oculta.')
        return 1
    except Exception as exc:
        print(f'No se completó la configuración ({type(exc).__name__}). Comprueba Windows, la cuenta y la contraseña de aplicación.')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
