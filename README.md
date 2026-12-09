# Solar Manager

**Gestión técnica de instalaciones fotovoltaicas residenciales**  
Ingeniería Civil Matemática · Universidad de Valparaíso  
IECD-421 – Visualización de Datos · Segundo semestre 2026  
Proyecto final · Modalidad A: visualización de datos y toma de decisiones  
Profesor: Nicolás Rivera · 9 de diciembre de 2026

### Integrantes

- Macarena Valdebenito
- Fabián Zanetta
- Ana Gundermann

## 1. Descripción y objetivo

Solar Manager es una aplicación interactiva orientada a técnicos fotovoltaicos. Integra el análisis de producción energética, la detección de anomalías, la priorización de mantenciones, la coordinación de visitas y el seguimiento de intervenciones. Su objetivo es transformar datos en decisiones técnicas justificadas, manteniendo el control de las acciones en manos del usuario.

**Flujo de trabajo:** monitoreo → análisis → recomendación → coordinación → intervención → seguimiento.

La interfaz incluye Inicio, Clientes, Análisis energético, Recomendaciones, Agenda, Mapa, Notificaciones, Mi trabajo y un centro de ayuda con tutoriales interactivos.

## 2. Datos y métodos

El escenario inicial contiene 50 clientes e instalaciones ficticias de nueve comunas de la Región de Valparaíso, con 18.250 registros diarios de monitoreo entre el 01/12/2025 y el 30/11/2026. La fecha de referencia es el 01/12/2026. Los CSV y el procedimiento de preparación y generación se incluyen en [`ingenieria_datos/`](ingenieria_datos/).

- **Modelo energético:** estima la producción esperada a partir de las características fotovoltaicas y la meteorología histórica. Un emulador genera las observaciones y los escenarios de falla, comunicación y recuperación.
- **Detector:** compara la energía esperada y observada. El criterio inicial de bajo rendimiento es una pérdida superior al 15 % durante tres días elegibles consecutivos. El usuario puede explorar otros criterios y distinguir generación nula de datos ausentes.
- **Priorización:** organiza casos según urgencia técnica, déficit energético o vencimiento preventivo, y presenta la evidencia que fundamenta la recomendación.
- **Optimización de agenda:** emplea distancia de Haversine y programación dinámica para estimar recorridos y seleccionar una jornada factible, minimizando el costo incremental de atención y la espera ponderada. Considera capacidad, preferencias, bloqueos y compromisos existentes. El técnico puede revisar o modificar la propuesta.

## 3. Instalación y ejecución

Entorno de desarrollo: Python 3.12, Dash, Plotly, pandas y SQLite. Quarto es necesario únicamente para renderizar la documentación metodológica.

Descargar la rama `main` del [repositorio](https://github.com/Macarena31/SolarManager) y abrir PowerShell en la carpeta raíz del proyecto:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe solarmanager.py
```

Abrir [http://127.0.0.1:8050/](http://127.0.0.1:8050/) en el navegador. Detener con `Ctrl+C`. El arranque crea `solarmanager_integrado.db` a partir de los CSV si no existe y activa el emulador. No iniciar otro emulador sobre la misma base.

**Gmail (opcional):** para habilitar comunicaciones reales en Windows, configurar una contraseña de aplicación de Google mediante:

```powershell
.\.venv\Scripts\python.exe configurar_gmail.py
```

Usar únicamente una cuenta y destinatarios autorizados. La credencial se almacena localmente y no se distribuye con el proyecto. También se pueden registrar gestiones manuales por teléfono o WhatsApp.

## 4. Escenarios reproducibles

Para repetir el escenario inicial, utilizar una copia independiente del proyecto sin SQLite previa. Desde esa copia, iniciar con fecha controlada:

```powershell
.\.venv\Scripts\python.exe reloj_operativo.py --fecha 2026-12-01
```

Este modo permite revisar el escenario histórico sin el arranque habitual de Gmail ni del emulador en vivo. No retroceder la fecha sobre una base ya utilizada.

| Escenario | Recorrido y resultado que se debe observar |
|---|---|
| Diagnóstico energético | Consultar `INST044` en Clientes o Análisis energético. Comparar producción esperada y observada y revisar la evidencia del bajo rendimiento. Contrastar con `INST011`, cuyo escenario presenta ausencia de comunicación. |
| Evaluación del detector | En Análisis energético → Evaluación del detector, comparar el criterio 15 % / 3 días con 10 % / 2 días y 20 % / 5 días. Interpretar cambios en episodios y coincidencias históricas. |
| Coordinación técnica | Seleccionar un caso pendiente en Recomendaciones, abrir la propuesta de visita y modificar la duración o jornada. Consultar Agenda y comprobar el efecto de la capacidad y las restricciones. Registrar una respuesta manual de prueba. |
| Intervención y seguimiento | Registrar un trabajo de prueba en una visita correspondiente, revisar su bitácora y estado de gestión. Para observar la recuperación energética simulada, utilizar el arranque habitual con el emulador activo durante la generación diurna. |

Las gestiones modifican la base local. Para repetir exactamente el escenario inicial, conservar una copia limpia de los datos y no sobrescribir una base de trabajo.

## 5. Comprobaciones y evaluación

La evaluación retrospectiva sobre los CSV iniciales compara los episodios detectados con incidentes sintéticos de referencia mediante coincidencia temporal y de tipo:

| Pérdida / días | Episodios detectados | Incidentes coincidentes (de 12) | Episodios sin coincidencia |
|---|---:|---:|---:|
| 10 % / 2 | 129 | 11 | 118 |
| 15 % / 3 | 89 | 10 | 79 |
| 20 % / 5 | 37 | 9 | 28 |

Un criterio más sensible identifica más incidentes de referencia, pero también aumenta los episodios que requieren revisión. Los episodios sin coincidencia no son necesariamente falsas alarmas; esta evaluación es descriptiva, no una validación independiente con instalaciones reales.

La [documentación de optimización de agenda](ingenieria_datos/optimizacion_agenda.html) incluye la comparación con la primera jornada factible, el modelo matemático y pruebas de restricciones, además de 30 instancias contrastadas con enumeración exhaustiva de recorridos.

Con la aplicación detenida y una base de prueba inicializada, se pueden repetir las comprobaciones mediante:

```powershell
.\.venv\Scripts\python.exe evaluar_detector.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

## 6. Supuestos y limitaciones

- La producción observada, los clientes, las fallas y los comportamientos operativos son sintéticos. No existe conexión con inversores físicos.
- La energía esperada es una estimación; los resultados no certifican instalaciones ni constituyen diagnósticos definitivos.
- La agenda utiliza tiempos de traslado estimados, no tráfico ni rutas viales reales. La optimización es incremental y para un técnico, no una planificación global de toda la cartera.
- El mapa base y Gmail requieren Internet. Las coordenadas y los cálculos geográficos locales no dependen de un servicio de rutas.
- Es un prototipo académico local, no un sistema certificado ni preparado para producción.

## 7. Documentación y fuentes

- [`ingenieria_datos/`](ingenieria_datos/): estudios Quarto sobre caracterización, generación de datos, mantenimiento, modelo energético y alertas; [descripción de CSV](ingenieria_datos/datos_sinteticos/README.md).
- [`presentacion/`](presentacion/): material académico de ingeniería de datos.
- [`tests/`](tests/): pruebas automatizadas; `components/` contiene la interfaz, `services/` las reglas y `assets/` los recursos visuales.
- Fuentes: registros de generación distribuida y normativa de la SEC; guías del Ministerio de Energía y MINVU; fichas y manuales de Canadian Solar, Trina Solar, Jinko Solar y Solis; [Urrejola et al. (2016)](https://doi.org/10.1016/j.enconman.2016.02.016); [Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api); modelos [Faiman](https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.temperature.faiman.html) y [PVWatts](https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.pvsystem.pvwatts_dc.html); OpenStreetMap, Overpass, MapLibre y OpenFreeMap. Las referencias detalladas y documentos técnicos se encuentran en `ingenieria_datos/`.

El repositorio distribuye el código, los datos iniciales y los recursos necesarios. La base operativa personal, las credenciales y el entorno virtual deben permanecer fuera de Git.
