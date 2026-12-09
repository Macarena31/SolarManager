# Prisma Solar — Tutoriales y Centro de ayuda · Arena suave

Módulo independiente. Dash carga sus CSS y JavaScript en orden alfabético. Mantener los archivos dentro de `assets/tutorial/` y los SVG originales en `assets/`. Esta actualización no reemplaza Python, callbacks, datos ni assets operativos.

## Archivos
- `10-tour-colors.css`: paleta A4, modo claro #F4ECDC y modo oscuro #FFF8EB; dimensiones, velo y efectos editables.
- `20-tour-layout.css`: tarjetas, progreso continuo, máscara y transiciones.
- `10-tour-config.js`: recorrido general y documentación.
- `20-tour-courses.js`: catálogo y guías.
- `24-tour-jornada.js` a `29g-tour-trabajo.js`: 13 recorridos específicos.
- `29z-tour-geometry.js`: registro semántico, geometría visible, zonas protegidas, evaluación de posiciones.
- `21-tour-editor.css`: estilos del editor de posición y tamaño.
- `29zz-tour-editor.js`: editor por recorrido, paso y resolución, almacenamiento local y exportación CSS.
- `30-tour-engine.js`: navegación segura, sincronización, render y depuración. Debe cargarse después de geometría y del editor.

## Cómo identificar objetivos
Los `data-tour-id` del registro se añaden a nodos existentes en el DOM, en tiempo de ejecución. Así no hay que editar callbacks ni plantillas Python. Se vuelven a aplicar cuando Dash recrea componentes. La definición de un objetivo puede incluir `tourId`, `selector` de respaldo y `role` (`primary`, `secondary` o `protected`). El primer objetivo es principal por defecto. Una etapa también puede declarar `protected` como una lista de selectores CSS. No usar identificadores de clientes concretos. Ejemplo:

```js
{ selector: '#client-search', tourId: 'clientes-busqueda', role: 'primary' }
```

Se conservan las resoluciones especializadas existentes. Los objetivos se recortan a la región realmente visible del viewport/contenedor de scroll, no a la tarjeta. El posicionamiento evalúa candidatos en bordes, esquinas y espacios entre zonas; prioriza cero intersección, después proximidad y estabilidad. Los candidatos de un paso sin espacio libre usan la opción **Ver zona destacada** para alternar lectura y observación sin cambiar la aplicación. El control pequeño de regreso ocupa un hueco libre cuando existe. Si un objetivo no aparece, se conserva la explicación alternativa. Las verificaciones de vista de cada recorrido siguen funcionando; el motor espera dos medidas consecutivas y vuelve a calcular con ResizeObserver, MutationObserver, scroll y un pulso de revisión durante el tour.

## Ajustes visuales
En `10-tour-colors.css`: `--pt-surface`, `--pt-ink`, `--pt-muted`, `--pt-action`, `--pt-gold`, `--pt-shade-opacity`, `--pt-blur`, `--pt-saturation`, `--pt-glow`, `--pt-pulsing`, `--pt-arrow`, `--pt-card-duration`, `--pt-focus-duration`, `--pt-card-width`, `--pt-card-min-height`, `--pt-card-max-height`. Resplandor y pulso están apagados por defecto; el filtro es opcional. El foco usa máscara SVG real con múltiples huecos. Las tarjetas y los rectángulos persisten, el texto y controles del paso se actualizan. Se respeta `prefers-reduced-motion`.

## Editor de posición y tamaño (opcional)
Abrir la dirección con `?tourdebug=1` (o `&tourdebug=1` si ya existen parámetros). También se activa con `PrismaTourDev.debug(true)` desde F12 > Consola. Iniciar cualquier recorrido y desplegar **Editar posición y tamaño**. Arrastrar la cabecera o utilizar los deslizadores de posición, ancho y altura máxima. La altura real se adapta al texto; el límite máximo permite scroll si hace falta. El editor trabaja por paso: `step` identifica el recorrido general (su primer paso operativo es el 2) y los recorridos específicos comienzan en 1. La bienvenida y el Centro de ayuda conservan su diseño independiente.

**Flecha contextual**: Automática conserva el criterio del motor; Mostrar solicita el señalador incluso cuando el paso lo desactiva por defecto (si hay objetivo visible y dirección válida); Ocultar lo elimina. Se guarda por paso y rango de resolución junto a la geometría. Cambiar solo la flecha no fija la posición automática; Posición automática no borra la preferencia de flecha.

Los ajustes se guardan en `localStorage` por navegador, perfil y origen de la aplicación (incluye puerto). Se distinguen tres rangos de ancho: compacta hasta 1199 px, media 1200–1599 px, amplia desde 1600 px. El ancho se guarda en porcentaje de la ventana con límites; las coordenadas son porcentajes del espacio disponible tras descontar el tamaño de la tarjeta. Si no existe ajuste, se usa el algoritmo automático. **Posición automática** restablece solo el paso y rango actuales. Una colocación manual puede cubrir un foco o zona protegida: se conserva la indicación y la opción Ver zona destacada.

**Descargar CSS acumulado** exporta `22-tour-positions.css`, que contiene todos los ajustes locales y las reglas compatibles del CSS previamente instalado. Enviar ese único archivo para revisión. Para publicar los ajustes, colocarlo en `assets/tutorial/22-tour-positions.css`, sin modificar los archivos de colores. Los ajustes locales tienen prioridad sobre el CSS instalado. Para comprobar únicamente la versión publicada, abrir otro perfil o una ventana privada. No se escribe el código desde el navegador. Si se borra el almacenamiento del navegador, los ajustes locales desaparecen; conservar el CSS descargado. No guardar clientes, contactos ni otros datos operativos en este archivo.

El diagnóstico de focos se puede activar con una casilla. Verde: principal; amarillo: secundarios; celeste: protegidos; violeta: candidatas; rosado: ubicación seleccionada. `PrismaTourDev.report()` devuelve el informe; `PrismaTourDev.set('--pt-card-width','360px')` y `PrismaTourDev.reset()` continúan disponibles para ajustes visuales globales temporales, no borran posiciones guardadas. `PrismaTourDev.debug(false)` cierra el editor. Los cambios guardados se mantienen al cerrar el editor.

## Teclado y seguridad
Flechas izquierda/derecha después de comenzar; Enter comienza o acciona el botón principal cuando el foco no está en otro control; Escape cierra. Los campos y controles de desarrollo conservan sus teclas. El último paso se finaliza por botón o Enter. Los recorridos conservan las consultas permitidas y no deben añadir clics de escritura, guardado, correo o cambios de datos. Las consultas normales pueden aparecer en Mi trabajo.

## Validación y límites
Pruebas de sintaxis JS/CSS; interfaz de ensayo Chromium para Inicio/Clientes y las doce etapas de ficha a 1024×768, 1366×768 y 1920×768, ambos fondos, navegación, depuración y alternativa de falta de espacio. No equivalen a probar todos los callbacks de Dash, los iframes reales ni todos los recorridos. Revisar focos y zonas protegidas sobre la aplicación real. Si se desinstala el módulo, eliminar la carpeta y reiniciar; el botón desaparece si se conserva la comprobación de existencia en `solarmanager.py`.

### Editor visual de focos y textos (módulo `29zy-tour-author.js`)
- Abre un recorrido, activa `PrismaTourDev.debug(true)` desde la consola y abre Editor Prisma Solar. Tarjeta conserva los controles y los perfiles existentes.
- Focos: **Seleccionar elemento** permite mover el cursor para previsualizar y pulsar para añadir. Shift + clic selecciona el contenedor superior. **Dibujar zona** permite arrastrar un rectángulo. El editor y la tarjeta se ocultan temporalmente durante la selección; Esc cancela. No se despachan clics a la interfaz operativa. Las zonas dibujadas se guardan relativas a un contenedor identificable o, en su defecto, a la pantalla. Redibujar permite cambiar sus límites.
- Cada foco puede ser Principal, Secundario o Zona protegida (evita superposición; no se ilumina). Se pueden eliminar focos, incluso todos, y recuperar los originales. Si un objetivo no se encuentra o no está visible, no se crea una iluminación ficticia. Un iframe se trata como un elemento exterior, no como un conjunto de controles editables.
- Textos: edita título y explicación, y pulsa Aplicar textos. Afecta a la tarjeta del recorrido, no a la guía estática del Centro de ayuda. Los cambios de focos y textos son comunes a las resoluciones; las posiciones, dimensiones y flechas siguen siendo independientes por perfil. Deshacer/Rehacer se aplican a las ediciones de focos y textos de este paso durante la sesión.
- Vista previa limpia desactiva el editor. Se vuelve a activar mediante `PrismaTourDev.debug(true)`.
- El guardado es local al navegador. Descargar CSS acumulado conserva `22-tour-positions.css` con geometría y flechas. Descargar respaldo JSON incluye los ajustes de tarjeta (también los instalados desde CSS), focos y textos acumulados. Importar respaldo JSON incorpora los ajustes por paso/perfil al navegador actual; una entrada importada sustituye los campos de personalización de ese paso. No hay escritura en archivos fuente. Para distribuir las personalizaciones a otros usuarios se importa el respaldo o se integra después en la configuración del módulo.
- No se incluyen datos de SQLite ni acciones nuevas de navegación. Los selectores semánticos son preferentes; si no existen, se usa una ruta estructural al elemento. Las zonas relativas a pantalla o selectores estructurales requieren revisar la composición si cambia la interfaz o la resolución. Los ajustes manuales de posición siguen pudiendo producir superposición.

### Editar directamente un foco existente
- En **Focos**, pulsa el nombre del foco o **Editar focos existentes**. La tarjeta y el editor se ocultan temporalmente. Los focos se numeran para distinguir incluso nombres repetidos; el seleccionado tiene borde rosado y ocho tiradores.
- Arrastra desde el interior para moverlo, desde una esquina para ajustar dos dimensiones o desde un tirador lateral para ajustar un borde. El foco se sustituye en la misma entrada, conserva su nombre y categoría y no se añade una zona duplicada. Cada gesto completado se guarda una vez y se puede deshacer/rehacer.
- Un foco HTML redimensionado pasa a ser una región relativa a un contenedor identificable (o, si no existe, a la pantalla); revisar su adaptación si cambia mucho el contenido o la resolución. La geometría de focos se comparte entre perfiles, como en las zonas dibujadas anteriormente.
- Terminar edición o Esc vuelve al editor; Esc durante un gesto cancela ese gesto. Las transiciones normales del recorrido no cambian: el foco responde sin transición durante el arrastre. Los clics y arrastres de edición quedan interceptados por la capa del tutorial. Los cambios se incluyen en el respaldo JSON existente.

## Edición directa de la tarjeta (sin deslizadores)

En Tarjeta, arrastra la cabecera para moverla, el tirador derecho para cambiar el ancho, el inferior para la altura o la esquina para ambas dimensiones. Los cambios siguen siendo responsivos por perfil. Una altura editada manualmente se guarda como porcentaje de la pantalla y permite scroll interno. Posición automática restaura tamaño y posición, manteniendo la elección de flecha.

En Focos, Principal y Secundario tienen la misma iluminación. Principal utiliza borde ámbar y mayor prioridad geométrica; se pueden elegir varios. La flecha utiliza el primer principal visible. Añadir elemento (clic) selecciona un elemento real; Dibujar zona permite una región libre.

El motor conserva las duraciones de 400 ms y 450 ms; cada paso revela sus focos de nuevo en ambos sentidos. Se respeta prefers-reduced-motion.

### Scroll por paso y resolución
En el editor selecciona la zona (página, modal, agenda flotante, notificaciones o Mi trabajo). Pulsa **Ajustar scroll**, desplaza con la rueda sobre el fondo de la aplicación y pulsa **Fijar scroll**. No se habilitan clics operativos. Se guarda el porcentaje del recorrido vertical de la zona, por paso y perfil de pantalla. **Scroll automático** restablece solo el scroll de ese paso/perfil; la siguiente entrada vuelve a usar el desplazamiento automático. El respaldo JSON y el CSS acumulado incluyen las posiciones. Los contenedores que no estén presentes no se desplazan.
