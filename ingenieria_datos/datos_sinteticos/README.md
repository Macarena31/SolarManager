
# Bases de datos - Solar Manager

## Información general

- 50 clientes ficticios.
- 50 instalaciones fotovoltaicas residenciales.
- 9 comunas de la Región de Valparaíso.
- Fecha de referencia: 01/12/2026.
- Monitoreo: 01/12/2025 al 30/11/2026.
- Codificación: UTF-8 con BOM.
- Separador: coma.

## Archivos disponibles

| Archivo | Registros | Contenido |
|---|---:|---|
| clientes.csv | 50 | Identificación y contacto |
| instalaciones.csv | 50 | Ficha técnica y coordenadas |
| ubicaciones_referencia.csv | 50 | Respaldo geográfico |
| mantenimientos.csv | 35 | Historial y notas técnicas |
| estado_mantenimiento.csv | 50 | Vencimientos y estado preventivo |
| meteorologia.csv | 18250 | Meteorología diaria histórica |
| monitoreo.csv | 18250 | Producción esperada y observada |
| incidentes.csv | 14 | Fallas abiertas y resueltas |
| control_simulacion.csv | 18250 | Parámetros internos de simulación |
| alertas.csv | 117 | Alertas activas e históricas |
| contactos.csv | 58 | Comunicaciones con clientes |
| agenda.csv | 48 | Visitas técnicas |
| bitacora.csv | 282 | Historial individual consolidado |
| disponibilidad.csv | 88 | Bloques horarios del técnico |

## Relaciones entre archivos

Las principales claves de vinculación son:

- id_cliente
- id_instalacion
- id_mantenimiento
- id_incidente
- id_alerta
- id_contacto
- id_visita

## Consideraciones para la aplicación

- Los clientes y sus historiales son ficticios.
- Las coordenadas son referencias geográficas reales.
- La meteorología procede de Open-Meteo.
- La producción observada es simulada.
- Un registro energético vacío indica ausencia de datos.
- Una producción de cero indica generación nula.
- Las visitas canceladas no ocupan disponibilidad.
- Las alertas activas deben distinguirse de las históricas.
- Los parámetros de control_simulacion.csv no deben
  utilizarse para detectar automáticamente anomalías.
- Los estados actuales corresponden a la fecha
  de referencia del proyecto.

## Limitaciones

Las frecuencias de mantenimiento, probabilidades de
incidentes y comportamientos de clientes corresponden
a supuestos de simulación.

La agenda incorpora feriados, restricciones de disponibilidad
y tiempos de traslado estimados. Estos últimos son aproximaciones
y no consideran las condiciones reales del tránsito.

Los datos no representan instalaciones reales
en funcionamiento.
