# Solar Manager · Presentación de ingeniería de datos

Coloca esta carpeta `presentacion` en la raíz de SolarManager (al lado de `ingenieria_datos` y `solarmanager.py`).

Desde Git Bash, en la raíz, con Quarto y el entorno del proyecto disponibles:

```bash
export QUARTO_PYTHON="$(pwd -W)/.venv/Scripts/python.exe"
quarto render presentacion/validacion_datos.qmd
```

Abre `presentacion/validacion_datos.html`. Usa las flechas del teclado para avanzar; S abre las notas del presentador (si el navegador lo permite).

No hace consultas externas a API: los gráficos y los controles de la última diapositiva leen los CSV locales. Los conteos de depuración SEC y el catálogo preliminar corresponden a la versión documentada del avance. Si se regeneran los datos, actualiza también los textos fijos de las diapositivas. Mantén el QMD y el SCSS juntos.
