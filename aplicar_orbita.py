from pathlib import Path
import ast
import re
import shutil

root = Path(__file__).resolve().parent
p = root / 'solarmanager.py'
h = root / 'components/inicio.py'

def replace(s, old, new):
    if s.count(old) != 1:
        raise ValueError('No se encontró exactamente una coincidencia: '+old[:100])
    return s.replace(old,new,1)

def main():
    s=p.read_text(encoding='utf-8-sig'); t=h.read_text(encoding='utf-8-sig')
    if 'orbita-menu-toggle' in s and 'orbita-eyebrow' in t:
        print('Órbita ya aplicado.'); return
    s=replace(s,'html.Span("☀", className="brand-sun"),','html.Span(className="brand-sun orbita-logo", **{"aria-hidden": "true"}),')
    s=replace(s,'html.Div("Gestión técnica", className="topbrand"),','''html.Div([
                                        html.Button(html.Span(className="orbita-toggle-icon", **{"aria-hidden": "true"}), id="orbita-menu-toggle", type="button", title="Plegar o desplegar menú", **{"aria-label": "Plegar o desplegar menú", "aria-expanded": "true", "aria-controls": "page"}),
                                        html.Div("Gestión técnica", className="topbrand"),
                                    ], className="orbita-top-left"),''')
    # Match both initial RadioItems labels and callback labels regardless of formatting.
    pattern = r"""(html\.Span\(\s*ICONS\s*\[\s*k\s*\]\s*,\s*className\s*=\s*['\"]nav-symbol['\"]\s*\)\s*,\s*)k\b"""
    s, count = re.subn(pattern, lambda m: m.group(1) + 'html.Span(k, className="orbita-nav-text")', s)
    if count != 2:
        raise ValueError(f'Se esperaban dos etiquetas de navegación; encontradas: {count}. No se guardaron cambios.')
    s=replace(s,'                    lg=2,\n','                    lg=2,\n                    className="orbita-sidebar-col",\n')
    s=replace(s,'                    lg=10,\n','                    lg=10,\n                    className="orbita-main-col",\n')
    t=replace(t,'html.H3("Resumen operativo", className="mb-0"),','''html.Div([
                            html.Div("SOLAR MANAGER / CENTRO OPERATIVO", className="orbita-eyebrow"),
                            html.H3("Resumen operativo", className="mb-0"),
                        ], className="orbita-home-title"),''')
    t=replace(t,'"home-kpi",','"home-kpi orbita-kpi-" + key,')
    ast.parse(s); ast.parse(t)
    for f in (p,h):
        backup=f.with_name(f.name+'.antes_orbita.bak')
        if backup.exists(): raise ValueError('Ya existe respaldo: '+str(backup))
    for f in (p,h): shutil.copy2(f,f.with_name(f.name+'.antes_orbita.bak'))
    try:
        p.write_text(s,encoding='utf-8'); h.write_text(t,encoding='utf-8')
    except Exception:
        for f in (p,h): shutil.copy2(f.with_name(f.name+'.antes_orbita.bak'),f)
        raise
    print('Órbita aplicado. Se conservaron los ajustes locales de ejecución y los respaldos.')

if __name__=='__main__':
    try: main()
    except Exception as e: raise SystemExit('No se pudo aplicar Órbita: '+str(e))
