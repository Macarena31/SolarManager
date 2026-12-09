/* Prisma Solar · Diagnóstico energético. Consultas de solo lectura. */
window.PrismaDetectorTour = [
  {
    "tab": "Evaluación del detector",
    "view": "criterios",
    "section": "Análisis energético · Evaluación del detector",
    "title": "Explora los criterios de detección",
    "text": "Compara retrospectivamente dos criterios de bajo rendimiento sobre el mismo historial. Esta evaluación permite explorar alternativas sin modificar el detector operativo.",
    "targets": [
      {
        "selector": ".prisma-det-titulo",
        "whole": true,
        "role": "primary"
      },
      {
        "selector": ".prisma-det-intro",
        "whole": true,
        "role": "secondary"
      },
      {
        "selector": ".prisma-det-titulo ~ .solar-nota-auxiliar",
        "whole": true,
        "role": "secondary"
      }
    ],
    "scroll": ".prisma-det-titulo",
    "nav": "Análisis energético"
  },
  {
    "tab": "Evaluación del detector",
    "view": "criterios",
    "section": "Análisis energético · Evaluación del detector",
    "title": "Define una comparación alternativa",
    "text": "La pérdida tolerada, los días consecutivos y el período determinan la comparación. Puedes experimentar con ellos desde esta vista; durante el recorrido se mantienen los valores actuales.",
    "targets": [
      {
        "selector": ".prisma-det-control",
        "whole": true,
        "role": "primary",
        "all": true,
        "limit": 3
      }
    ],
    "scroll": ".prisma-det-control"
  },
  {
    "tab": "Evaluación del detector",
    "view": "criterios",
    "section": "Análisis energético · Evaluación del detector",
    "title": "Conoce ambos criterios",
    "text": "Las tarjetas muestran los valores operativos y alternativos. Si coinciden, los resultados serán equivalentes. El criterio operativo se conserva sin cambios.",
    "targets": [
      {
        "selector": "#expl-content > .prisma-det-grid",
        "whole": true,
        "role": "primary"
      }
    ],
    "scroll": "#expl-content > .prisma-det-grid"
  },
  {
    "tab": "Evaluación del detector",
    "view": "criterios",
    "section": "Análisis energético · Evaluación del detector",
    "title": "Explora la sensibilidad histórica",
    "text": "El gráfico muestra los días acumulados y los casos al cierre para distintos niveles de pérdida tolerada. Los marcadores identifican ambos criterios; el operativo puede usar un número distinto de días.",
    "targets": [
      {
        "detectorHeading": "Sensibilidad histórica",
        "role": "primary",
        "next": true
      }
    ],
    "scrollDetectorHeading": "Sensibilidad histórica",
    "requires": "detector"
  },
  {
    "tab": "Evaluación del detector",
    "view": "criterios",
    "section": "Análisis energético · Evaluación del detector",
    "title": "Consulta el historial del período",
    "text": "Compara episodios, instalaciones afectadas, días acumulados y déficit. Los días se suman por instalación y el déficit corresponde a los episodios clasificados bajo cada criterio.",
    "targets": [
      {
        "detectorHeading": "Perspectiva 1 · Historial del período",
        "role": "primary",
        "next": true
      }
    ],
    "scrollDetectorHeading": "Perspectiva 1 · Historial del período",
    "requires": "detector"
  },
  {
    "tab": "Evaluación del detector",
    "view": "criterios",
    "section": "Análisis energético · Evaluación del detector",
    "title": "Explora los cambios del historial",
    "text": "Las tarjetas resumen instalaciones adicionales, eliminadas, modificadas y sin cambios. El detalle permite consultar los episodios y fechas de cada instalación que cambia de clasificación.",
    "targets": [
      {
        "detectorHeading": "Perspectiva 1 · Historial del período",
        "impact": true,
        "role": "secondary"
      },
      {
        "detectorHeading": "Detalle de cambios en el historial",
        "role": "primary",
        "next": true
      }
    ],
    "scrollDetectorHeading": "Detalle de cambios en el historial",
    "requires": "detector"
  },
  {
    "tab": "Evaluación del detector",
    "view": "criterios",
    "section": "Análisis energético · Evaluación del detector",
    "title": "Consulta la situación al cierre",
    "text": "Esta perspectiva incluye los episodios que alcanzan el último día del período analizado. Permite comparar los casos al cierre y su déficit, independientemente de la gestión de visitas.",
    "targets": [
      {
        "detectorHeading": "Perspectiva 2 · Situación al cierre",
        "role": "primary",
        "next": true
      }
    ],
    "scrollDetectorHeading": "Perspectiva 2 · Situación al cierre",
    "requires": "detector"
  },
  {
    "tab": "Evaluación del detector",
    "view": "criterios",
    "section": "Análisis energético · Evaluación del detector",
    "title": "Explora los cambios al cierre",
    "text": "Consulta cuáles casos aparecerían, cuáles dejarían de detectarse y cuáles cambian sus fechas. Una comparación sin diferencias también es un resultado válido.",
    "targets": [
      {
        "detectorHeading": "Perspectiva 2 · Situación al cierre",
        "impact": true,
        "role": "secondary"
      },
      {
        "detectorHeading": "Detalle de cambios al cierre",
        "role": "primary",
        "next": true
      }
    ],
    "scrollDetectorHeading": "Detalle de cambios al cierre",
    "requires": "detector"
  },
  {
    "tab": "Evaluación del detector",
    "view": "criterios",
    "section": "Análisis energético · Evaluación del detector",
    "title": "Interpreta y restablece la evaluación",
    "text": "Método y limitaciones explica el alcance de la comparación. Detectar más casos no demuestra por sí solo mayor precisión; la recuperación se verifica con evidencia. Restablecer recupera los valores iniciales de esta evaluación.",
    "targets": [
      {
        "selector": "#expl-reset",
        "whole": true,
        "role": "primary"
      },
      {
        "selector": ".prisma-det-metodo > summary",
        "whole": true,
        "role": "secondary"
      }
    ],
    "scroll": "#expl-reset"
  }
];
