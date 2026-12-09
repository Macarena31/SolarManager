/* Comenzar mi jornada. Recorrido contextual de consulta, sin escrituras. */
window.PrismaJornadaTour = [
  {
    "action": "home",
    "nav": "Inicio",
    "section": "Menú Inicio · Resumen operativo",
    "title": "Organiza tus prioridades",
    "text": "Revisa los problemas técnicos activos, las mantenciones pendientes y las visitas confirmadas. Los indicadores te ayudan a elegir por dónde comenzar tu jornada.",
    "targets": [
      {
        "selector": ".home-kpi",
        "all": true,
        "limit": 3,
        "whole": true,
        "tourId": "inicio-kpis"
      }
    ],
    "scroll": ".home-kpi"
  },
  {
    "action": "home",
    "nav": "Inicio",
    "section": "Menú Inicio · Situaciones detectadas",
    "title": "Conoce el avance de tus casos",
    "text": "Pendientes reúne casos por gestionar; Agendados, intervenciones coordinadas; En seguimiento, casos cuya evolución se está verificando. Selecciona una cifra subrayada para consultar esa categoría.",
    "targets": [
      {
        "selector": ".home-cases-panel",
        "whole": true,
        "fallback": null
      },
      {
        "selector": ".home-cases-panel thead",
        "tourId": "inicio-estados"
      },
      {
        "selector": ".home-cases-panel .home-case-warning"
      }
    ],
    "scroll": ".home-cases-panel .home-section-title"
  },
  {
    "action": "cases",
    "nav": "Recomendaciones",
    "section": "Menú Recomendaciones · Acceso desde Inicio",
    "title": "Consulta los casos desde Inicio",
    "text": "Al seleccionar una cifra, Recomendaciones abre el listado con los filtros correspondientes. Revisa la evidencia y el tipo de atención para decidir cómo continuar.",
    "targets": [
      {
        "selector": "#rec-status",
        "whole": true,
        "tourId": "recomendaciones-estado"
      },
      {
        "selector": "#rec-type",
        "tourId": "recomendaciones-tipo"
      },
      {
        "selector": "#rec-content",
        "whole": true
      }
    ],
    "scroll": "#rec-status"
  },
  {
    "action": "home",
    "nav": "Inicio",
    "section": "Menú Inicio · Próximas visitas",
    "title": "Prepara tus próximas visitas",
    "text": "Consulta la fecha, jornada, cliente y dirección. El nombre abre la ficha, la dirección muestra su ubicación y la fecha permite consultar la Agenda del día.",
    "targets": [
      {
        "selector": ".home-visits-panel .home-section-title",
        "tourId": "inicio-visitas"
      },
      {
        "selector": ".home-visits-list .home-visit-row:first-child",
        "whole": true
      },
      {
        "selector": ".home-visits-list .home-visit-date"
      }
    ],
    "scroll": ".home-visits-panel .home-section-title"
  },
  {
    "action": "visit",
    "nav": "Agenda",
    "section": "Menú Agenda · Calendario",
    "title": "Consulta las jornadas disponibles",
    "text": "Revisa las jornadas AM y PM y la capacidad estimada. Los desplazamientos se calculan con distancias geográficas de referencia, lo que ayuda a organizar las visitas.",
    "targets": [
      {
        "selector": "#calendar-mode",
        "whole": true,
        "tourId": "agenda-vista"
      },
      {
        "selector": "#calendar-anchor"
      },
      {
        "selector": ".prisma-day-shift",
        "all": true,
        "limit": 2,
        "whole": true
      }
    ],
    "scroll": "#calendar-mode"
  },
  {
    "action": "home",
    "nav": "Inicio",
    "result": true,
    "section": "Menú Inicio · Visitas confirmadas",
    "title": "Completa los resultados pendientes",
    "text": "El indicador de visitas te muestra qué resultados faltan por registrar. Abre la gestión correspondiente, documenta el trabajo y consulta después su evolución energética.",
    "targets": [
      {
        "selector": ".orbita-kpi-visitas",
        "whole": true
      },
      {
        "selector": ".home-result-link"
      }
    ],
    "scroll": ".orbita-kpi-visitas"
  }
];
