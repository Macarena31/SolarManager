"""Recursos estáticos opcionales; no descarga teselas cartográficas."""
from pathlib import Path
from config import ROOT

VENDOR = ROOT / 'recursos_web'
URL_PREFIX = '/solar-static/'
DATE_FNS_ES_URL = 'https://cdn.jsdelivr.net/npm/date-fns@4.1.0/locale/es/cdn.min.js'


def local_or_remote(filename, remote):
    return URL_PREFIX + filename if (VENDOR / filename).is_file() else remote


def configurar_mapa(m):
    # Los mapas usan CircleMarker, Popup y Tooltip: solo Leaflet y jQuery.
    m.default_js = [(name, local_or_remote('leaflet.js' if name == 'leaflet' else 'jquery.js', url))
                    for name, url in m.default_js if name in ('leaflet', 'jquery')]
    m.default_css = [(name, local_or_remote('leaflet.css', url))
                     for name, url in m.default_css if name == 'leaflet_css']
    return m


def descargar():
    import requests
    import dash_bootstrap_components as dbc
    files = {
        'leaflet.js': 'https://cdn.jsdelivr.net/npm/leaflet@1.9.3/dist/leaflet.js',
        'leaflet.css': 'https://cdn.jsdelivr.net/npm/leaflet@1.9.3/dist/leaflet.css',
        'jquery.js': 'https://code.jquery.com/jquery-3.7.1.min.js',
        'bootstrap.min.css': dbc.themes.BOOTSTRAP,
        'date-fns-es.min.js': DATE_FNS_ES_URL,
    }
    for name in ('layers.png', 'layers-2x.png', 'marker-icon.png', 'marker-icon-2x.png', 'marker-shadow.png'):
        files['images/'+name] = 'https://cdn.jsdelivr.net/npm/leaflet@1.9.3/dist/images/'+name
    failures = []
    for name, url in files.items():
        path = VENDOR / name
        if path.is_file():
            print(f'Ya disponible: {name}')
            continue
        try:
            response = requests.get(url, timeout=25)
            response.raise_for_status()
            if not response.content or 'text/html' in response.headers.get('Content-Type', ''):
                raise ValueError('Respuesta inesperada')
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(path.suffix + '.tmp')
            temp.write_bytes(response.content)
            temp.replace(path)
            print(f'Descargado: {name}')
        except (requests.RequestException, OSError, ValueError) as exc:
            failures.append(name)
            print(f'No disponible: {name} ({exc})')
    if failures:
        print('Se conserva el recurso remoto para los archivos principales que falten. Reintenta cuando tengas conexión.')
        return 1
    print('Recursos listos. La cartografía de OpenStreetMap todavía requiere Internet.')
    return 0


if __name__ == '__main__':
    raise SystemExit(descargar())
