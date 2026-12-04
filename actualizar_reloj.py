"""Aplica dos cambios puntuales al archivo principal, conservando tus ediciones."""
from pathlib import Path
import re
import ast

p = Path(__file__).resolve().parent / 'solarmanager.py'
s = p.read_text(encoding='utf-8')
old = '"Demostración · 01/12/2026"'
new = 'f"{modo_reloj().capitalize()} · {hoy():%d/%m/%Y}"'
if old in s:
    s = s.replace(old, new, 1)
elif new not in s:
    raise SystemExit('No encontré la etiqueta de fecha esperada. No se modificó el archivo.')
if 'from services.fechas import modo_reloj' not in s:
    s = re.sub(r'(?m)^from services\.fechas import hoy, to_date\s*$', 'from services.fechas import hoy, to_date\nfrom services.fechas import modo_reloj', s, count=1)
    if 'from services.fechas import modo_reloj' not in s:
        raise SystemExit('No encontré la importación de fechas. No se modificó el archivo.')
# Normal startup must prepare before constructing app.layout, not only in __main__ at bottom.
marker = '# ---------- Interfaz Dash ----------'
addition = 'if __name__ == "__main__" and "--check-data" not in sys.argv:\n    from reloj_operativo import preparar_reloj\n    preparar_reloj()\n\n'
if addition not in s:
    if marker not in s:
        raise SystemExit('No encontré el inicio de la interfaz. No se modificó el archivo.')
    s = s.replace(marker, addition + marker, 1)
ast.parse(s)
backup = p.with_name('solarmanager.py.antes_reloj.bak')
if not backup.exists():
    backup.write_bytes(p.read_bytes())
p.write_text(s, encoding='utf-8')
print('Reloj integrado. Respaldo: ' + backup.name)
