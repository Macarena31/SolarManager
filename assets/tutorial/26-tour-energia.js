/* Prisma Solar · Diagnóstico energético. Consultas de solo lectura. */
window.PrismaEnergiaTour = [
  {
    "tab": "Monitoreo en vivo",
    "view": "vivo",
    "section": "Análisis energético · Monitoreo en vivo",
    "title": "Elige la instalación que quieres conocer",
    "text": "Selecciona una instalación para consultar sus últimos 60 minutos de telemetría simulada. Las pestañas permiten explorar el monitoreo reciente, el historial diario y los criterios de detección.",
    "targets": [
      {
        "selector": "#monitor-selector-comun",
        "whole": true,
        "role": "primary"
      },
      {
        "selector": "#monitor-tabs .nav-link",
        "whole": true,
        "role": "secondary",
        "all": true,
        "limit": 3
      }
    ],
    "scrollTop": true,
    "nav": "Análisis energético"
  },
  {
    "tab": "Monitoreo en vivo",
    "view": "vivo",
    "section": "Análisis energético · Monitoreo en vivo",
    "title": "Conoce el estado de la instalación",
    "text": "Estado de generación resume el comportamiento observado. Estado de comunicación indica si se reciben mediciones y cuándo llegó la última transmisión. Si falta comunicación, la producción queda sin confirmar.",
    "targets": [
      {
        "cardHeading": "Estado de generación",
        "role": "primary"
      },
      {
        "cardHeading": "Estado de comunicación",
        "role": "secondary"
      }
    ],
    "scrollHeading": "Estado de generación",
    "requires": "vivo"
  },
  {
    "tab": "Monitoreo en vivo",
    "view": "vivo",
    "section": "Análisis energético · Monitoreo en vivo",
    "title": "Compara potencia e irradiancia",
    "text": "La potencia observada es la medición en kW; la esperada es su referencia. El rendimiento instantáneo compara ambas cuando hay datos suficientes. La irradiancia indica la radiación solar disponible.",
    "targets": [
      {
        "selector": "#vivo-contenido .prisma-vivo-kpis",
        "whole": true,
        "role": "primary"
      }
    ],
    "scroll": "#vivo-contenido .prisma-vivo-kpis",
    "requires": "vivo"
  },
  {
    "tab": "Monitoreo en vivo",
    "view": "vivo",
    "section": "Análisis energético · Monitoreo en vivo",
    "title": "Explora los gráficos en vivo",
    "text": "Compara las curvas de potencia y rendimiento. Los espacios sin registros permiten identificar pausas en la recepción. Una pausa del emulador puede afectar ambas series; una pérdida de comunicación puede dejar disponible la referencia esperada.",
    "targets": [
      {
        "cardHeading": "Potencia observada y esperada",
        "role": "primary"
      },
      {
        "cardHeading": "Rendimiento relativo instantáneo",
        "role": "secondary"
      }
    ],
    "scrollHeading": "Potencia observada y esperada",
    "requires": "vivo"
  },
  {
    "tab": "Análisis de instalación",
    "view": "individual",
    "section": "Análisis energético · Análisis de instalación",
    "title": "Consulta el historial de la instalación",
    "text": "Elige el período de análisis. La identificación y el estado resumen la información disponible para esa instalación; el historial diario complementa el monitoreo reciente.",
    "targets": [
      {
        "selector": "#monitor-tabs .nav-link.active, #monitor-tabs [role=\"tab\"][aria-selected=\"true\"]",
        "whole": true,
        "role": "secondary"
      },
      {
        "selector": "#monitor-selector-comun",
        "whole": true,
        "role": "secondary"
      },
      {
        "selector": ".prisma-individual-periodo",
        "whole": true,
        "role": "primary"
      },
      {
        "selector": "#monitor-content .prisma-individual-estado",
        "whole": true,
        "role": "secondary"
      }
    ],
    "scrollTop": true
  },
  {
    "tab": "Análisis de instalación",
    "view": "individual",
    "section": "Análisis energético · Análisis de instalación",
    "title": "Interpreta los indicadores del período",
    "text": "Los indicadores reúnen la energía observada, el déficit comparable, el rendimiento y los días sin datos. Utilízalos para reconocer cambios y decidir qué parte del historial explorar.",
    "targets": [
      {
        "selector": "#monitor-content .prisma-individual-kpis",
        "whole": true,
        "role": "primary"
      }
    ],
    "scroll": "#monitor-content .prisma-individual-kpis",
    "requires": "individual"
  },
  {
    "tab": "Análisis de instalación",
    "view": "individual",
    "section": "Análisis energético · Análisis de instalación",
    "title": "Conoce el rendimiento relativo",
    "text": "El 100 % indica que la energía observada coincide con la esperada. Las franjas distinguen episodios y falta de comunicación; las marcas de mantención permiten relacionar el rendimiento con intervenciones anteriores.",
    "targets": [
      {
        "cardHeading": "Rendimiento relativo diario",
        "role": "primary"
      }
    ],
    "scrollHeading": "Rendimiento relativo diario",
    "requires": "individual"
  },
  {
    "tab": "Análisis de instalación",
    "view": "individual",
    "section": "Análisis energético · Análisis de instalación",
    "title": "Compara la producción energética diaria",
    "text": "Explora la energía observada y esperada en kWh. Los días sin mediciones se distinguen de los valores cero. Si necesitas revisar un problema detectado, continúa en Recomendaciones.",
    "targets": [
      {
        "cardHeading": "Producción energética diaria",
        "role": "primary"
      }
    ],
    "scrollHeading": "Producción energética diaria",
    "requires": "individual"
  }
];
