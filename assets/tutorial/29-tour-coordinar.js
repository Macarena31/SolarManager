/* Coordinar una visita. Solo apertura de consultas; no se guardan ni editan campos. */
window.PrismaCoordinarTour = [
  {
    "view": "list",
    "nav": "Recomendaciones",
    "section": "Menú Recomendaciones",
    "title": "Selecciona el caso que requiere atención",
    "text": "Consulta los problemas, prioridad y situación operativa. Revisar caso amplía sus antecedentes. En problemas de conectividad puedes comenzar con una verificación remota.",
    "targets": [
      {
        "selector": "#rec-status",
        "whole": true,
        "tourId": "recomendaciones-estado"
      },
      {
        "decisionOpener": "caso-integrado",
        "scope": "#rec-content"
      }
    ],
    "scroll": "#rec-status"
  },
  {
    "view": "case",
    "section": "Recomendaciones · Revisar instalación",
    "title": "Conoce el alcance de la visita",
    "text": "Revisa la evidencia y la atención recomendada. Coordinar atención abre una nueva propuesta cuando corresponde; si ya hay una gestión vigente, puedes continuarla desde su acceso.",
    "targets": [
      {
        "selector": "#modal-body .solar-op-advice",
        "whole": true
      },
      {
        "selector": "#modal-body .solar-op-status",
        "whole": true
      },
      {
        "coordinarOpener": true
      }
    ],
    "scroll": "#modal-body .solar-op-status"
  },
  {
    "view": "proposal",
    "section": "Agenda · Proponer ventana de atención",
    "title": "Consulta la ventana recomendada",
    "text": "Solar Manager recomienda fecha y jornada considerando disponibilidad, ubicación, duración, preferencias y prioridad. Los desplazamientos se estiman mediante distancias geográficas, sin calcular rutas viales.",
    "targets": [
      {
        "selector": "#modal-body .solar-propuesta-panel",
        "whole": true
      },
      {
        "selector": "#modal-body .solar-propuesta-recom",
        "whole": true
      },
      {
        "selector": "#propuesta-sugerencia-fila",
        "whole": true
      }
    ],
    "scroll": ".solar-propuesta-panel"
  },
  {
    "view": "proposal",
    "section": "Agenda · Duración y disponibilidad",
    "title": "Ajusta la duración estimada",
    "text": "Estima el tiempo necesario para la intervención. Al modificar la duración, Solar Manager recalcula la compatibilidad de la jornada y su recomendación.",
    "targets": [
      {
        "selector": "#modal-body .solar-op-fields",
        "whole": true
      },
      {
        "selector": "#propuesta-preferencias-vista",
        "whole": true
      }
    ],
    "scroll": "#modal-body .solar-op-fields"
  },
  {
    "view": "floating",
    "section": "Agenda · Consulta flotante",
    "title": "Consulta la agenda del día",
    "text": "Consultar agenda abre una ventana flotante desplazable junto al formulario. Revisa las jornadas AM y PM, las visitas y la capacidad libre estimada.",
    "targets": [
      {
        "selector": "#propuesta-agenda-titulo",
        "whole": true
      },
      {
        "selector": "#propuesta-agenda-contenido .prisma-shift-header",
        "all": true,
        "limit": 2,
        "whole": true
      },
      {
        "selector": "#propuesta-agenda-contenido .prisma-shift-summary",
        "all": true,
        "limit": 2,
        "whole": true
      }
    ],
    "scroll": "#propuesta-agenda-titulo"
  },
  {
    "view": "proposal",
    "section": "Agenda · Fecha y jornada",
    "title": "Elige la jornada adecuada",
    "text": "Selecciona Usar para aplicar la recomendación o elige otra fecha y jornada compatible con el cliente. Los avisos de capacidad te ayudan a encontrar una alternativa factible.",
    "targets": [
      {
        "selector": "#modal-body .solar-op-fields",
        "whole": true
      },
      {
        "selector": "#propuesta-aplicar-sugerencia",
        "whole": true
      },
      {
        "selector": "#propuesta-consultar-agenda",
        "whole": true
      }
    ],
    "scroll": "#modal-body .solar-op-fields"
  },
  {
    "view": "proposal",
    "section": "Agenda · Coordinación con el cliente",
    "title": "Prepara el contacto con el cliente",
    "text": "Elige Gmail, Teléfono o WhatsApp. Guardar y continuar contacto crea una propuesta pendiente; la comunicación se gestiona después. La capacidad se reserva al confirmar la visita, tras comprobar su disponibilidad.",
    "targets": [
      {
        "selector": "#modal-body .solar-propuesta-cliente-canal",
        "whole": true
      },
      {
        "coordinarSave": true
      }
    ],
    "scroll": "#modal-body .solar-propuesta-cliente-canal"
  }
];
