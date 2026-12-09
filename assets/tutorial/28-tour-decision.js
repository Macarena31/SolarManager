/* Prisma Solar · Diagnóstico energético. Consultas de solo lectura. */
window.PrismaDecisionTour = [
  {
    "view": "list",
    "section": "Recomendaciones · Listado",
    "title": "Conoce el avance de tus casos",
    "text": "Todos activos reúne los casos vigentes; Pendientes, los que necesitan gestión; Agendados, la atención coordinada; En seguimiento, la verificación de la evolución; Historial conserva los antecedentes cerrados.",
    "targets": [
      {
        "selector": "#rec-status",
        "whole": true,
        "role": "primary"
      },
      {
        "selector": "#rec-status-help",
        "whole": true,
        "role": "secondary"
      }
    ],
    "scroll": "#rec-status",
    "nav": "Recomendaciones"
  },
  {
    "view": "list",
    "section": "Recomendaciones · Listado",
    "title": "Organiza la atención técnica",
    "text": "Filtra por tipo de atención y elige el orden de prioridad. Los criterios ayudan a decidir si corresponde revisar una interrupción, una pérdida de rendimiento, una comunicación o una mantención.",
    "targets": [
      {
        "selector": ".prisma-rec-filtros",
        "whole": true,
        "role": "primary"
      },
      {
        "selector": "#rec-content .prisma-rec-criterios > summary",
        "whole": true,
        "role": "secondary"
      }
    ],
    "scroll": ".prisma-rec-filtros"
  },
  {
    "view": "list",
    "section": "Recomendaciones · Listado",
    "title": "Explora los antecedentes de un caso",
    "text": "Cada fila reúne el cliente, los problemas, el déficit de siete días, la situación operativa y el acceso Revisar caso. El recorrido utiliza un caso disponible del listado.",
    "targets": [
      {
        "decisionRow": true,
        "role": "primary"
      },
      {
        "decisionOpener": "caso-integrado",
        "scope": "#rec-content",
        "role": "secondary"
      }
    ],
    "requires": "case-row"
  },
  {
    "view": "case",
    "section": "Recomendaciones · Revisar instalación",
    "title": "Conoce el diagnóstico operativo",
    "text": "El diagnóstico resume el tipo de atención, el déficit registrado y la disponibilidad de datos. Utiliza estos antecedentes para orientar la revisión de la instalación.",
    "targets": [
      {
        "selector": "#modal-body .solar-op-panel",
        "whole": true,
        "role": "primary"
      }
    ],
    "scroll": "#modal-body .solar-op-panel"
  },
  {
    "view": "case",
    "section": "Recomendaciones · Revisar instalación",
    "title": "Consulta los problemas detectados",
    "text": "La tabla de evidencia reúne los problemas, la fecha de detección y su estado técnico y de gestión. Ver evidencia abre los antecedentes del problema seleccionado.",
    "targets": [
      {
        "diagnosticCaseTable": true,
        "role": "primary"
      },
      {
        "decisionOpener": "evidencia-alerta",
        "scope": "#modal-body",
        "role": "secondary"
      }
    ],
    "scroll": "#modal-body .solar-op-section"
  },
  {
    "view": "evidence",
    "section": "Recomendaciones · Evidencia técnica",
    "title": "Examina la evidencia técnica",
    "text": "Consulta la descripción, las mediciones o los antecedentes disponibles y la acción recomendada. Los gráficos y los detalles dependen del tipo de problema y de los datos recibidos.",
    "targets": [
      {
        "selector": "#modal-body .solar-evidence-head",
        "whole": true,
        "role": "secondary"
      },
      {
        "selector": "#modal-body .solar-evidence-fact",
        "whole": true,
        "role": "secondary"
      },
      {
        "selector": "#modal-body .solar-evidence-graph",
        "whole": true,
        "role": "primary"
      },
      {
        "selector": "#modal-body .solar-evidence-warning",
        "whole": true,
        "role": "primary"
      },
      {
        "selector": "#modal-body .solar-evidence-advice",
        "whole": true,
        "role": "secondary"
      }
    ],
    "scroll": "#modal-body .solar-evidence-head"
  },
  {
    "view": "case",
    "section": "Recomendaciones · Revisar instalación",
    "title": "Elige cómo continuar",
    "text": "La acción recomendada y la situación operativa orientan el contacto, la visita o el seguimiento. Algunos casos de conectividad admiten atención remota; el restablecimiento disponible es una simulación académica.",
    "targets": [
      {
        "selector": "#modal-body .solar-op-advice",
        "whole": true,
        "role": "primary"
      },
      {
        "selector": "#modal-body .solar-op-status",
        "whole": true,
        "role": "secondary"
      }
    ],
    "scroll": "#modal-body .solar-op-advice"
  },
  {
    "view": "pauta",
    "section": "Recomendaciones · Pauta técnica",
    "title": "Prepara la intervención con una pauta",
    "text": "Consulta los antecedentes técnicos, la preparación y las comprobaciones de la pauta. Puedes descargar el PDF y complementarlo con los manuales y procedimientos de seguridad.",
    "targets": [
      {
        "selector": "#modal-body .pauta-download",
        "whole": true,
        "role": "secondary"
      },
      {
        "selector": "#modal-body .visit-summary",
        "whole": true,
        "role": "primary"
      },
      {
        "selector": "#modal-body .visit-section",
        "whole": true,
        "role": "secondary"
      }
    ],
    "scroll": "#modal-body .pauta-download"
  },
  {
    "view": "case",
    "section": "Recomendaciones · Revisar instalación",
    "title": "Comprueba la evolución del caso",
    "text": "La situación operativa muestra en qué etapa se encuentra el caso. Cuando existe seguimiento, revisa su avance energético y las visitas relacionadas; el cierre conserva los antecedentes en el historial.",
    "targets": [
      {
        "selector": "#modal-body .solar-op-status",
        "whole": true,
        "role": "primary"
      },
      {
        "selector": "#modal-body .solar-op-followup",
        "whole": true,
        "role": "secondary",
        "all": true,
        "limit": 3
      },
      {
        "selector": "#modal-body .solar-op-visit",
        "whole": true,
        "role": "secondary",
        "all": true,
        "limit": 2
      }
    ],
    "scroll": "#modal-body .solar-op-status",
    "requires": "followup"
  }
];
