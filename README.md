# Solar Manager

**Gestión técnica de instalaciones fotovoltaicas residenciales**  
Proyecto de Visualización de Datos · Ingeniería Civil Matemática · Universidad de Valparaíso

Solar Manager integra análisis energético, recomendaciones de atención, coordinación de visitas, registro de intervenciones y seguimiento de sus resultados. El escenario académico utiliza datos sintéticos y un emulador de telemetría; no está conectado a inversores físicos. La comunicación por Gmail sí puede ser real y debe limitarse a destinatarios autorizados para las pruebas.

## 1. Inicio rápido

Requisitos: Python 3.12 (entorno de desarrollo utilizado), Windows para el almacenamiento de credenciales de Gmail y las dependencias de `requirements.txt`. Quarto es necesario para renderizar los documentos metodológicos y la presentación, no para ejecutar Dash.

Desde PowerShell, en la raíz del proyecto:

```powershell
# Solo si todavía no existe el entorno virtual
python -m venv .venv

# Instalación inicial o actualización de dependencias
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Inicio habitual
.\.venv\Scripts\python.exe solarmanager.py
```

Abrir http://127.0.0.1:8050/ en el navegador. Detener el servidor con `Ctrl+C`. Después de editar archivos CSS o JavaScript, recargar con `Ctrl+F5`.

El arranque habitual utiliza la fecha y hora de `America/Santiago`, inicializa o migra la base local, inicia el emulador y trata de conectar Gmail si existe una credencial guardada. No ejecutar otra instancia del emulador en paralelo sobre la misma base durante el uso normal.

### Base de datos

- `solarmanager_integrado.db`: estado operativo local. Incluye datos, historial, solicitudes, agenda, intervenciones, telemetría y notificaciones.
- `ingenieria_datos/datos_sinteticos/`: CSV de inicialización. Si no existe SQLite, `database.init_db()` crea una base a partir de esos CSV. No reconstruye las gestiones efectuadas después de la inicialización.
- Antes de una migración, una prueba de recuperación o un cambio de fecha, detener los procesos y respaldar SQLite fuera del proyecto. No borrar la base para resolver errores de interfaz.
- Las conexiones y transacciones se gestionan en `database.py`; las tablas adicionales se crean mediante las funciones de esquema de sus servicios.

## 2. Arquitectura

```mermaid
flowchart TD
    U[Técnico / navegador] --> C[Components: interfaz y callbacks]
    A[solarmanager.py: arranque y navegación] --> C
    C --> S[Services: reglas de negocio]
    S --> D[database.py]
    D --> B[(SQLite local)]
    CSV[CSV sintéticos] --> D
    S --> G[Gmail SMTP / IMAP]
    S --> E[Emulador energético]
    E --> D
    CSS[Assets CSS / JS] -.-> C
```

```text
SolarManager/
├── solarmanager.py             # Arranque, layout global, navegación y registro de callbacks
├── config.py                   # Rutas y configuración compartida
├── database.py                 # SQLite, inicialización, transacciones y consultas comunes
├── components/                 # Vistas, modales y callbacks por funcionalidad
├── services/                   # Reglas de negocio, cálculos e integraciones
├── assets/                     # CSS y JavaScript cargados por Dash
├── tests/                      # Pruebas automatizadas
├── ingenieria_datos/            # Metodología Quarto, fuentes y datos
├── presentacion/                # Material académico de exposición
├── datos_procesados/            # Datos procesados existentes en la raíz
├── recursos_web/                # Recursos estáticos locales de mapas (opcional)
├── configurar_gmail.py
├── emulador_monitoreo.py
├── evaluar_detector.py
├── geocodificar.py
├── recursos_locales.py
├── reloj_operativo.py
├── requirements.txt
├── README.md
└── .gitignore
```

La interfaz llama a los servicios, que aplican las reglas y persisten los resultados. El archivo principal no debe volver a concentrar el contenido de todas las páginas. Los servicios deben poder probarse sin iniciar Dash ni conectarse a Gmail. Mantener los identificadores de los componentes y sus callbacks coordinados.

## 3. Mapa de mantenimiento: ¿dónde se modifica cada cosa?

### Interfaz (`components/`)

| Archivo | Responsabilidad |
|---|---|
| `inicio.py` | Indicadores y accesos de Inicio. |
| `cartera_clientes.py` | Tabla, filtros, paginación y navegación de clientes. |
| `analisis_energetico.py` | Página de análisis, criterios de detección y callbacks específicos. |
| `vista_monitoreo_vivo.py` | Presentación de telemetría simulada en vivo. |
| `graficos.py` | Gráficos reutilizables. |
| `recomendaciones.py` | Casos, revisión y acciones propuestas. |
| `agenda_jornadas.py` | Página de Agenda, solicitudes, coordinación y disponibilidad del técnico. |
| `preferencias_propuesta.py` | Preferencias del cliente, compatibilidad y aplicación de sugerencias. |
| `calendario.py` | Calendario, detalle de jornadas y visitas. |
| `formulario_intervencion.py` | Registro de trabajos, resultados y opciones técnicas. |
| `vista_pauta_tecnica.py` | Vista y rutas de descarga de pauta técnica. |
| `mapas.py` | Visor vectorial MapLibre GL JS + OpenFreeMap, agrupación de instalaciones, filtros y navegación geográfica. |
| `bandeja_flotante.py` | Bandeja de notificaciones y callbacks correspondientes. |
| `modales.py` | Fichas, diálogos y acciones compartidas. |
| `comunes.py` | Componentes y enlaces reutilizables. |

### Lógica (`services/`)

| Archivo | Responsabilidad |
|---|---|
| `clientes.py` | Alta básica, consultas y filtros de cartera; incluye la antigua `consulta_cartera.py`. |
| `perfiles.py` | Perfil de propiedad, características, disponibilidad y duración estimada. |
| `agenda.py` | Operaciones de visitas y utilidades horarias. |
| `capacidad_jornadas.py` | Capacidad, compatibilidad, solicitudes y ranking óptimo de jornadas. |
| `optimizacion_geografica.py` | Haversine, matriz de tiempos estimados y recorrido óptimo por programación dinámica; sin Internet. |
| `tiempo_agenda.py` | Estado temporal de jornadas y visitas. |
| `feriados_chile.py` | Calendario nacional 2026–2027 y excepciones de atención. |
| `gestion_comunicaciones.py` | Contacto, solicitudes y respuestas multicanal; incluye el antiguo `contactos.py`. |
| `gmail_operativo.py` | Autenticación, envío, recepción, interpretación de respuestas y reconexión. |
| `credenciales_windows.py` | Acceso al Administrador de credenciales de Windows. |
| `plantillas_correo_solar.py` | Remitente y plantillas de propuestas según problema. |
| `confirmacion_visitas.py` | Plantilla, cola y envío de confirmaciones definitivas. |
| `centro_notificaciones.py` | Generación, lectura, archivo y persistencia de avisos. |
| `alertas.py` | Consultas y vista de alertas. |
| `gestion_recomendaciones.py` | Detector diario, parámetros, decisiones y casos. |
| `prioridad_operativa.py` | Agrupación, ordenamiento y estado operativo de los casos. |
| `generacion_energetica.py` | Reloj, perfil energético sintético y paso de simulación. |
| `monitoreo_vivo.py` | Planes diarios, emisión, consolidación y sincronización de alertas. |
| `recuperacion_simulada.py` | Efecto temporal de reparaciones y evidencia posterior. |
| `mantenimientos.py` | Historial y vencimientos de mantención. |
| `registro_intervenciones.py` | Registro de actividades, resultados y detalle de intervención. |
| `conocimiento_tecnico.py` | Referencias técnicas, equipos y criterios para pautas. |
| `generacion_pautas.py` | Construcción del contenido de pautas técnicas. |
| `exportacion_pauta_pdf.py` | Generación de PDF. |
| `fechas.py` | Fecha operativa y conversión de fechas. |
| `formatos.py` | Formateadores de datos y valores. |

Conservar `components/__init__.py` y `services/__init__.py`. No volver a crear copias de módulos de `services` en `components` ni en `recursos_web`.

### Diseño e interacción (`assets/`)

| Archivo | Responsabilidad |
|---|---|
| `style.css` | Estilos base y estructura general. |
| `interfaz.css` | Inicio, navegación y estado de Gmail. |
| `agenda-operativa.css` | Calendario, capacidad, bloqueos e intervenciones. |
| `cartera.css` | Tablas y presentación de clientes. |
| `notificaciones-flotantes.css` | Apariencia de campana, bandeja y avisos. |
| `navegacion.js` | Interacciones de navegación y mapas. |
| `notificaciones-arrastre.js` | Arrastre de campana, animación, cola y duración de avisos. |

Dash carga los assets automáticamente. Al reorganizar estilos, comprobar la cascada y el orden de carga; al cambiar JavaScript, comprobar los IDs, eventos y callbacks asociados.

## 4. Flujos operativos y parámetros

**Flujo principal:** datos energéticos → detección → revisión por el técnico → propuesta de atención → respuesta del cliente → validación de capacidad → visita confirmada → intervención → evaluación posterior.

| Regla o parámetro | Ubicación y valor de referencia |
|---|---|
| Detección diaria de bajo rendimiento | `gestion_recomendaciones.py`: pérdida 15 %, 3 días elegibles consecutivos por defecto; se puede configurar desde la interfaz. |
| Emisión de telemetría | `generacion_energetica.py`: `PASO = 15` segundos. |
| Señales recientes | `centro_notificaciones.py`: ventana de 300 segundos; distinguirlas de episodios diarios. |
| Jornada habitual | `capacidad_jornadas.py`: lunes a viernes, 08:30–13:00 y 14:00–18:30, hasta 3 visitas por jornada, con configuración y bloqueos. |
| Presupuesto de traslado | `optimizacion_geografica.py`: Haversine entre coordenadas, base ficticia en Quilpué, factor 1,35, velocidad estimada 35 km/h, 5 min por tramo y 30 min de margen por jornada ocupada. |
| Sugerencias | `preferencias_propuesta.py` y `capacidad_jornadas.py`: minimización de costo incremental y espera ponderada en todas las jornadas factibles del horizonte de 14 días (fecha inicial incluida). |
| Feriados | `feriados_chile.py`: 2026 y 2027; actualizar años siguientes y cambios legales. |
| Recepción Gmail | `gmail_operativo.py`: consulta cada 15 s; reintento tras error cada 60 s. |
| Avisos emergentes | `notificaciones-arrastre.js`: 60 s, pausa y cierre manual. |
| Archivo de avisos leídos | `centro_notificaciones.py`: 24 h; archivo manual y de gestiones superadas. |

La estimación de traslados es un modelo geográfico determinista, no un cálculo de rutas viales ni una promesa de hora exacta de llegada. Las visitas con hora exacta se respetan y las ventanas confirmadas no se modifican. Consulta el [modelo matemático de optimización de agenda](documentacion/optimizacion_agenda.html) para conocer la función objetivo, restricciones, supuestos, programación dinámica, pruebas y limitaciones. La ventana óptima se precarga en propuestas ordinarias; si el técnico cambia la duración o el motivo, se recalcula la sugerencia y el botón **Usar** permite aplicarla sin sustituir la selección manual. Los accesos desde una jornada explícita y las reprogramaciones conservan la selección inicial. El formulario mantiene **Consultar agenda** y las comprobaciones de disponibilidad, sin mostrar la función objetivo. Una solicitud pendiente no reserva capacidad; esta se verifica nuevamente al aceptar. Los avisos de notificación son independientes del estado de las anomalías. Las intervenciones no implican recuperación automática: el efecto en el emulador se registra explícitamente y debe observarse con mediciones posteriores.

## 5. Gmail: configuración y diagnóstico

El remitente se define en `services/plantillas_correo_solar.py` (`REMITENTE`). La cuenta actual del proyecto es `solar.manager.contacto@gmail.com`.

En Windows, con verificación en dos pasos habilitada en la cuenta de Google, generar una **contraseña de aplicación** (no la contraseña habitual de Gmail) y ejecutar una vez:

```powershell
.\.venv\Scripts\python.exe configurar_gmail.py
```

La entrada está oculta y la credencial queda guardada por cuenta y usuario de Windows. Cada computador que vaya a realizar envíos reales requiere su configuración autorizada. El arranque normal sigue siendo `solarmanager.py`; `iniciar_gmail.py` fue retirado.

| Estado en cabecera | Acción |
|---|---|
| Gmail conectado | Recepción automática habilitada; no requiere acción. |
| Gmail conectando / comprobando | Revisar si concluye la verificación; si persiste, consultar terminal. |
| Gmail sin conexión | Reintento automático; usar el icono de reconexión junto al indicador si se necesita adelantarlo. |
| Gmail sin configurar | Ejecutar `configurar_gmail.py` y reiniciar la aplicación. |

Si una respuesta no se procesa, comprobar que esté en Recibidos de la cuenta de Solar Manager (no en spam), revisar el estado de conexión y el resultado de la solicitud. No repetir la aceptación ni crear otra visita para recuperar un correo de confirmación. Una confirmación pendiente o incierta debe diagnosticarse antes de reenviarla.

Para eliminar la credencial local: `python configurar_gmail.py --eliminar`. Esto no revoca la contraseña de aplicación en Google; la revocación se realiza desde la cuenta de Google. No compartir claves ni guardarlas en código, archivos de configuración, capturas, chats o Git.

## 6. Herramientas auxiliares

| Archivo | Uso |
|---|---|
| `recursos_locales.py` | Descarga local opcional de Bootstrap, Leaflet y jQuery. La cartografía vectorial de OpenFreeMap y la descarga inicial de MapLibre requieren Internet; la vista alternativa de coordenadas y la optimización geográfica no. |
| `geocodificar.py` | Geocodificación de ubicaciones y preparación de direcciones; revisar antes de ejecutar, pues puede modificar datos. |
| `evaluar_detector.py` | Comparación retrospectiva de criterios de detección contra incidentes sintéticos; no es una validación independiente de desempeño real. |
| `reloj_operativo.py` | Arranque de demostración con fecha controlada. No retrocede una base ya avanzada; usar una copia para repetir escenarios. |
| `emulador_monitoreo.py` | Proceso opcional de telemetría sin Dash; `--una-vez` ejecuta una actualización y termina. |

Para consultar los datos básicos sin iniciar Dash ni Gmail:

```powershell
.\.venv\Scripts\python.exe solarmanager.py --check-data
```

Para comparar criterios en los datos disponibles:

```powershell
.\.venv\Scripts\python.exe evaluar_detector.py
```

Para una demostración con fecha específica, **desde una copia del proyecto con su propia SQLite**:

```powershell
.\.venv\Scripts\python.exe reloj_operativo.py --fecha 2026-12-07
```

El modo de demostración no utiliza el arranque normal de Gmail. No confundir fecha de evaluación con datos físicos en tiempo real.

## 7. Pruebas y mantenimiento seguro

Detener Dash y cualquier emulador separado antes de ejecutar pruebas, para que las copias de SQLite sean consistentes. Conservar una base de prueba representativa; los tests actuales usan datos del escenario local y algunos dependen de casos existentes.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

La suite incluye pruebas de cartera, comunicaciones, criterios, jornadas, perfiles, recomendaciones, regresión, reloj y rendimiento. No sustituye las pruebas de navegador ni las pruebas reales de Gmail.

Antes de dar por terminado un cambio, comprobar: Inicio y conexión, filtros y fichas de Clientes, Análisis energético, revisión de Recomendaciones, Agenda y capacidad, Mapas, y campana de notificaciones. Si se modifica una integración, probarla aparte con destinatarios autorizados o un servidor simulado.

Convenciones de mantenimiento:

- Mantener una responsabilidad clara por módulo; agrupar funciones relacionadas sin crear archivos monolíticos.
- Centralizar las reglas de negocio en servicios; no replicarlas en callbacks ni en JavaScript.
- Nombres Python e IDs sin tildes, nombres Python con guion bajo y clases CSS con guion medio. Textos visibles en español.
- Usar Ruff para formatear Python. No cambiar IDs ni firmas públicas sin revisar todos sus usos.
- Usar consultas parametrizadas y transacciones; conservar historial y evitar duplicar efectos por reintentos.
- Respaldar SQLite antes de migrar y no sobrescribir datos operativos al distribuir parches de código.
- Revisar `git status` y `git diff` antes de agregar archivos. Mantener fuera de Git la base local, entornos virtuales, credenciales, respaldos y resultados generados innecesarios. Verificar también archivos ya rastreados, pues `.gitignore` no los retira automáticamente.

## 8. Ingeniería de datos y documentación académica

Los QMD de `ingenieria_datos/` documentan el análisis exploratorio, la caracterización técnica, la generación de instalaciones, el historial de mantenimiento, el modelo energético y los criterios de alertas y gestión. El perfil operativo se documenta en `ingenieria_datos/datos_sinteticos/07_perfil_operativo.qmd`.

Conservar los CSV de inicialización, los insumos meteorológicos y los manuales consultados por las pautas técnicas. Los HTML y recursos generados por Quarto no deben confundirse con el código fuente de la aplicación. Para la exposición, consultar `presentacion/README.md` y `presentacion/validacion_datos.qmd`.

## 9. Estado y pendientes

Referencia de mantenimiento: reorganización de cuatro etapas, diciembre de 2026. Se retiraron duplicados y páginas obsoletas; se consolidaron servicios, se distribuyeron callbacks y se reorganizaron los estilos. La suite de 18 pruebas pasó en el entorno de desarrollo y la interfaz se verificó manualmente por secciones. Esto no equivale a una certificación de producción ni de todos los casos posibles.

Pendientes acordados:

- Completar y validar el flujo de alta, edición y desactivación de clientes e instalaciones, incluida su incorporación dinámica al emulador.
- Probar la recuperación energética durante la generación diurna sobre una copia de SQLite.
- Evaluar matemáticamente los criterios, la capacidad y la estimación de duración; documentar limitaciones del escenario sintético.
- Mostrar día de la semana en español junto a todas las fechas visibles (incluidos selectores de calendario), preservando fechas internas ISO.
- En Solicitudes registradas, ofrecer un enlace discreto «Ver gestión» para solicitudes resueltas y evitar instrucciones de recoordinación en rechazos históricos superados.
- Sustituir advertencias de formularios por avisos emergentes reutilizables (JavaScript, SVG y CSS), diferenciados de la campana operativa; mantener bloqueantes los errores de validación.
- Simplificar el identificador visible en el asunto del correo sin perder trazabilidad; completar el pulido visual y la presentación.

Actualizar este README cuando cambien rutas, reglas o responsabilidades. El código es la fuente de verdad para los parámetros y el comportamiento efectivo.

### Visualización cartográfica

El visor general e individual utiliza MapLibre GL JS (5.24.0) y los estilos Liberty y Dark de OpenFreeMap, sin token ni cuenta. Conserva la búsqueda de direcciones Photon/OpenStreetMap y la comprobación externa de la ubicación antes del alta. Las instalaciones y sus datos se dibujan localmente en el navegador; la cartografía se solicita al proveedor público. El marcador de la base operativa corresponde al punto ficticio configurado en `services/optimizacion_geografica.py`; no es GPS. Si falla Internet o WebGL, se conserva la vista de coordenadas del mapa general. No hay servicios de rutas ni cambios al modelo matemático.
