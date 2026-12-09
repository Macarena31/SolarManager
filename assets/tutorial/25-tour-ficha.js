/* Recorrido de consulta de la ficha. Los pasos declaran únicamente acciones permitidas. */
window.PrismaFichaTour = [
  {
    "action": "list",
    "nav": "Clientes",
    "section": "Menú Clientes",
    "title": "Encuentra rápidamente a tus clientes",
    "text": "Busca por nombre y utiliza los filtros para encontrar una instalación. Los estados energéticos y de mantención orientan tu atención. Selecciona el nombre para abrir su ficha.",
    "targets": [
      {
        "selector": "#client-search",
        "tourId": "clientes-busqueda"
      },
      {
        "selector": "#client-town",
        "tourId": "clientes-comuna"
      },
      {
        "selector": "#client-state",
        "tourId": "clientes-estado"
      },
      {
        "selector": "#client-list tbody tr:first-child button.context-link:not(.address-link)"
      },
      {
        "selector": "#client-list tbody tr:first-child .address-link"
      }
    ]
  },
  {
    "action": "tab",
    "tab": "propiedad",
    "label": "Cliente y propiedad",
    "marker": "Identificación y contacto",
    "section": "Ficha · Cliente y propiedad",
    "title": "Prepara la atención del cliente",
    "text": "Consulta sus datos de contacto, canal preferido y disponibilidad. Con Propiedad y montaje y Preparación técnica puedes organizar los recursos necesarios para una visita.",
    "targets": [
      {
        "heading": "Identificación y contacto",
        "whole": true,
        "tourId": "ficha-identificacion-y-contacto"
      },
      {
        "heading": "Propiedad y montaje",
        "whole": true,
        "tourId": "ficha-propiedad-y-montaje"
      },
      {
        "heading": "Preparación técnica",
        "whole": true,
        "tourId": "ficha-preparacion-tecnica"
      }
    ]
  },
  {
    "action": "tab",
    "tab": "propiedad",
    "label": "Cliente y propiedad",
    "marker": "Identificación y contacto",
    "section": "Ficha · Dirección",
    "title": "Localiza la instalación desde su dirección",
    "text": "Selecciona la dirección para consultar la ubicación referencial en el mapa. En el siguiente paso veremos esa consulta.",
    "targets": [
      {
        "selector": "#modal-body .client-table-address .address-link",
        "tourId": "ficha-direccion"
      }
    ]
  },
  {
    "action": "map",
    "section": "Ficha · Ubicación",
    "title": "Explora la ubicación",
    "text": "El mapa te ayuda a reconocer el entorno de la instalación y preparar el desplazamiento. Las direcciones son sintéticas. Al continuar volveremos a la misma ficha.",
    "targets": [
      {
        "selector": "#modal-body h5"
      },
      {
        "selector": "#modal-body .solar-map-frame iframe"
      }
    ]
  },
  {
    "action": "tab",
    "tab": "tecnica",
    "label": "Ficha técnica",
    "marker": "Especificaciones fotovoltaicas",
    "section": "Ficha · Ficha técnica",
    "title": "Conoce el equipamiento",
    "text": "Consulta los modelos de panel e inversor, potencia, orientación e inclinación. Situación de mantenimiento muestra la última intervención y la última preventiva completa, que determina el ciclo preventivo.",
    "targets": [
      {
        "heading": "Situación de mantenimiento",
        "whole": true,
        "tourId": "ficha-situacion-de-mantenimiento"
      },
      {
        "heading": "Especificaciones fotovoltaicas",
        "whole": true,
        "tourId": "ficha-especificaciones-fotovoltaicas"
      }
    ]
  },
  {
    "action": "tab",
    "tab": "monitoreo",
    "label": "Monitoreo",
    "marker": "Comunicación|Rendimiento energético|Sin historial energético|jornadas completas",
    "section": "Ficha · Monitoreo",
    "title": "Conoce el rendimiento de la instalación",
    "text": "Compara la producción observada con la esperada. Los espacios sin registros indican períodos sin mediciones; el valor cero corresponde a una medición registrada. En Monitoreo en vivo puedes explorar el comportamiento reciente.",
    "targets": [
      {
        "selector": "#modal-body .solar-op-panel"
      },
      {
        "selector": "#modal-body .client-monitor-title"
      }
    ]
  },
  {
    "action": "tab",
    "tab": "mantenciones",
    "label": "Mantenciones",
    "marker": "Historial de mantenciones",
    "section": "Ficha · Mantenciones",
    "title": "Explora el historial de mantenciones",
    "text": "Consulta las mantenciones e intervenciones anteriores: fecha, tipo y trabajos realizados. Selecciona Ver registro cuando esté disponible para explorar sus detalles y resultados.",
    "targets": [
      {
        "heading": "Historial de mantenciones",
        "whole": true,
        "tourId": "ficha-historial-de-mantenciones"
      }
    ]
  },
  {
    "action": "tab",
    "tab": "contactos",
    "label": "Contactos",
    "marker": "Historial de comunicaciones",
    "section": "Ficha · Contactos",
    "title": "Consulta las comunicaciones",
    "text": "Encuentra los canales, motivos, respuestas y observaciones de los contactos anteriores. Así puedes retomar una conversación o preparar una nueva visita con sus antecedentes.",
    "targets": [
      {
        "heading": "Historial de comunicaciones",
        "whole": true,
        "tourId": "ficha-historial-de-comunicaciones"
      }
    ]
  },
  {
    "action": "tab",
    "tab": "bitacora",
    "label": "Bitácora",
    "marker": "Historial de actividad",
    "section": "Ficha · Bitácora",
    "title": "Conoce la historia de la instalación",
    "text": "La bitácora reúne las actuaciones y observaciones registradas. Consulta sus fechas y categorías para recuperar el contexto de una gestión.",
    "targets": [
      {
        "heading": "Historial de actividad",
        "whole": true,
        "tourId": "ficha-historial-de-actividad"
      }
    ]
  },
  {
    "action": "tab",
    "tab": "alertas",
    "label": "Alertas",
    "marker": "Alertas de la instalación|Historial de alertas",
    "section": "Ficha · Alertas",
    "title": "Identifica las alertas de la instalación",
    "text": "Consulta el tipo de alerta, prioridad y estado de gestión. Cuando existan casos activos, puedes revisar sus antecedentes y seguir su evolución hasta comprobar la recuperación.",
    "targets": [
      {
        "heading": "Alertas de la instalación",
        "whole": true,
        "tourId": "ficha-alertas-de-la-instalacion"
      }
    ]
  },
  {
    "action": "tab",
    "tab": "visitas",
    "label": "Visitas",
    "marker": "Historial de visitas",
    "section": "Ficha · Visitas",
    "title": "Organiza las visitas de este cliente",
    "text": "Consulta las fechas, jornadas, motivos y estados de sus visitas. Desde Agenda puedes continuar con la coordinación o registrar el resultado de una intervención.",
    "targets": [
      {
        "heading": "Historial de visitas",
        "whole": true,
        "tourId": "ficha-historial-de-visitas"
      }
    ]
  },
  {
    "action": "explain",
    "section": "Ficha · Acciones disponibles",
    "title": "Continúa trabajando desde la ficha",
    "text": "Actualiza datos con Editar ficha, registra notas o mantenciones y agenda visitas. WhatsApp y Correo facilitan el contacto. Registrar nueva configuración conserva el historial anterior; Archivar ficha la retira de la cartera activa.",
    "targets": [
      {
        "selector": "#modal-body .client-executive-actions .client-action-group",
        "all": true,
        "limit": 4,
        "whole": true
      },
      {
        "selector": "#modal-body .client-executive-actions button",
        "all": true,
        "limit": 8
      }
    ]
  }
];
