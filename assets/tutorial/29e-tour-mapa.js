/* Mapa: consulta guiada; no altera filtros, marcadores ni registros. */
window.PrismaMapaTour = [
  {
    "view": "filters",
    "nav": "Mapa",
    "section": "Menú Mapa",
    "title": "Encuentra las instalaciones que necesitas",
    "text": "Filtra por Comuna y Prioridad. El mapa, el listado y las coordenadas muestran el conjunto seleccionado.",
    "targets": [
      {
        "selector": "#map-town",
        "whole": true,
        "tourId": "mapa-comuna"
      },
      {
        "selector": "#map-level",
        "whole": true,
        "tourId": "mapa-prioridad"
      },
      {
        "selector": "#map-coordinate-toggle",
        "whole": true,
        "tourId": "mapa-coordenadas"
      }
    ],
    "scroll": ".prisma-map-toolbar"
  },
  {
    "view": "markers",
    "section": "Mapa · Instalaciones",
    "title": "Explora el mapa y sus marcadores",
    "text": "Selecciona una agrupación numerada para ampliar el mapa o un marcador para consultar sus datos y abrir la ficha. Los colores muestran la prioridad de atención.",
    "targets": [
      {
        "selector": "#map-content .solar-map-frame iframe",
        "whole": true
      },
      {
        "mapFrame": "#legend",
        "whole": true
      }
    ],
    "scroll": "#map-content"
  },
  {
    "view": "controls",
    "section": "Mapa · Controles de navegación",
    "title": "Recupera el encuadre y localiza la base",
    "text": "Utiliza el zoom o Restablecer encuadre para volver a la distribución filtrada. El símbolo de la base operativa señala un punto ficticio en Quilpué, utilizado para estimar desplazamientos geográficos.",
    "targets": [
      {
        "mapFrame": ".solar-map-reset",
        "whole": true
      },
      {
        "mapFrame": ".maplibregl-ctrl-zoom-in",
        "whole": true
      },
      {
        "mapFrame": ".maplibregl-ctrl-zoom-out",
        "whole": true
      },
      {
        "mapFrame": "#legend",
        "whole": true
      }
    ],
    "scroll": "#map-content"
  },
  {
    "view": "list",
    "section": "Mapa · Instalaciones en el mapa",
    "title": "Consulta el listado de instalaciones",
    "text": "Selecciona el nombre para abrir la ficha o la dirección para consultar su ubicación. Puedes elegir cuántos registros ver por página y localizar una instalación desde el listado.",
    "targets": [
      {
        "selector": "#map-results .prisma-map-list-head",
        "whole": true
      },
      {
        "selector": "#map-table-list tbody tr",
        "whole": true,
        "limit": 1
      },
      {
        "selector": "#map-table-page",
        "whole": true
      }
    ],
    "scroll": "#map-results"
  },
  {
    "view": "toggle",
    "section": "Mapa · Coordenadas",
    "title": "Explora la vista de coordenadas",
    "text": "Si la cartografía no está disponible, Coordenadas muestra las posiciones sin el mapa base. MapLibre y OpenFreeMap ofrecen cartografía sin suscripciones ni tokens en Solar Manager.",
    "targets": [
      {
        "selector": "#map-coordinate-toggle",
        "whole": true,
        "tourId": "mapa-coordenadas"
      }
    ],
    "scroll": ".prisma-map-toolbar"
  },
  {
    "view": "coordinates",
    "section": "Mapa · Vista alternativa",
    "title": "Consulta la ubicación por coordenadas",
    "text": "El gráfico representa longitud y latitud, con colores según prioridad. Selecciona un punto para consultar su ficha. Es una vista referencial de posiciones, independiente de las calles y rutas viales.",
    "targets": [
      {
        "selector": "#map-coordinate-panel .prisma-map-coord-title",
        "whole": true
      },
      {
        "selector": "#map-coordinate-graph",
        "whole": true
      }
    ],
    "scroll": "#map-coordinate-panel"
  }
];
