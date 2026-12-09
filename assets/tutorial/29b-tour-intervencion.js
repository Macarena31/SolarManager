/* Recorrido de consulta. No selecciona campos ni pulsa Guardar intervención. */
window.PrismaIntervencionTour = [
  {
    "view": "home",
    "nav": "Inicio",
    "section": "Inicio · Resultados por registrar",
    "title": "Encuentra los resultados por registrar",
    "text": "El indicador de visitas de Inicio muestra los resultados pendientes. También puedes acceder a una visita desde Agenda. El registro se habilita desde el inicio de su ventana mientras esté pendiente.",
    "targets": [
      {
        "selector": ".home-result-link",
        "whole": true
      }
    ],
    "scroll": ".home-result-link"
  },
  {
    "view": "list",
    "section": "Inicio · Resultados por registrar",
    "title": "Consulta el detalle de una visita",
    "text": "Desde los resultados pendientes puedes abrir el detalle o acceder a Registrar intervención. Si no hay resultados, el calendario permite consultar otras visitas disponibles.",
    "targets": [
      {
        "selector": "#modal-body .home-results-scroll thead",
        "whole": true
      },
      {
        "intervencionVisit": true
      },
      {
        "selector": "#calendar-content .agenda-event-button",
        "whole": true
      }
    ],
    "scroll": "#modal-body .home-results-scroll"
  },
  {
    "view": "visit",
    "section": "Agenda · Detalle de visita",
    "title": "Conoce el alcance del trabajo",
    "text": "Revisa el cliente, fecha, jornada, motivo y evidencia. Los antecedentes de preparación te ayudan a organizar los recursos de la intervención.",
    "targets": [
      {
        "selector": "#modal-body .visit-heading",
        "whole": true
      },
      {
        "selector": "#modal-body .visit-summary",
        "whole": true
      },
      {
        "selector": "#modal-body .visit-section",
        "all": true,
        "limit": 3,
        "whole": true
      }
    ],
    "scroll": "#modal-body .visit-heading"
  },
  {
    "view": "pauta",
    "section": "Detalle de visita · Pauta técnica",
    "title": "Prepara tu intervención con la pauta",
    "text": "Consulta las comprobaciones y referencias técnicas. Descarga el PDF para llevarlo a terreno y compleméntalo con los manuales del fabricante y los procedimientos de seguridad.",
    "targets": [
      {
        "selector": "#modal-body .pauta-download",
        "whole": true
      },
      {
        "selector": "#modal-body .pauta-safety",
        "whole": true
      },
      {
        "selector": "#modal-body .pauta-group",
        "whole": true
      },
      {
        "selector": "#modal-body .pauta-item",
        "all": true,
        "limit": 2,
        "whole": true
      }
    ],
    "scroll": "#modal-body .pauta-download"
  },
  {
    "view": "visit",
    "section": "Agenda · Detalle de visita",
    "title": "Abre el registro de la intervención",
    "text": "Registrar intervención aparece cuando la visita ha comenzado y sigue pendiente. Las visitas futuras, realizadas o canceladas conservan sus detalles para consulta.",
    "targets": [
      {
        "intervencionOpener": "maintenance"
      },
      {
        "selector": "#modal-body .visit-heading",
        "whole": true
      },
      {
        "selector": "#modal-body .visit-actions",
        "whole": true
      }
    ]
  },
  {
    "view": "form",
    "section": "Registrar intervención · Resultado",
    "title": "Documenta el trabajo realizado",
    "text": "Selecciona las actividades realizadas, su resultado y las observaciones; estas son obligatorias cuando queda trabajo pendiente. Una preventiva completada renueva el vencimiento correspondiente.",
    "targets": [
      {
        "selector": "#modal-body .solar-activities",
        "whole": true
      },
      {
        "intervencionField": "maint-result"
      },
      {
        "intervencionField": "maint-observation"
      }
    ],
    "scroll": ".solar-activities"
  },
  {
    "view": "form",
    "extras": true,
    "section": "Registrar intervención · Detalle opcional",
    "title": "Prepara el seguimiento energético",
    "text": "Registra hallazgos y consulta las muestras antes y después de la intervención. La emulación de recuperación es académica. El registro documenta el trabajo; el seguimiento energético permite comprobar su resultado.",
    "targets": [
      {
        "selector": "#modal-body details.interv-extra > summary",
        "all": true,
        "limit": 3,
        "whole": true
      },
      {
        "intervencionSave": true
      }
    ],
    "scroll": "#modal-body details.interv-extra"
  }
];
