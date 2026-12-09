/* Prisma Solar — recorrido general y guías de consulta. Edita los textos aquí.
   page: null conserva la página actual para herramientas transversales. */
window.PrismaTourConfig = {
  "defaultMode": "session",
  "welcomeText": "Descubre cómo supervisar instalaciones fotovoltaicas, organizar tus próximas visitas y consultar los resultados de tus intervenciones. Explora el recorrido general y encuentra ayuda por tarea cuando la necesites.",
  "steps": [
    {
      "page": "Inicio",
      "section": "Menú Inicio",
      "ready": ".home-page",
      "targets": [
        {
          "selector": ".home-kpi",
          "role": "primary",
          "all": true,
          "limit": 3,
          "whole": true,
          "tourId": "inicio-kpis"
        },
        {
          "selector": ".home-cases-panel thead",
          "tourId": "inicio-estados"
        },
        {
          "selector": ".home-visits-panel .home-section-title",
          "tourId": "inicio-visitas"
        }
      ],
      "title": "Comienza tu jornada",
      "text": "Consulta los problemas técnicos activos, las mantenciones pendientes y las visitas confirmadas. Selecciona las cifras subrayadas para abrir los casos y revisa los resultados de visitas por registrar.",
      "stage": "Organizar",
      "nav": "Inicio"
    },
    {
      "page": "Clientes",
      "section": "Menú Clientes",
      "ready": "#client-search",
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
          "selector": "#client-order",
          "tourId": "clientes-orden"
        },
        {
          "selector": "#client-list tbody tr:first-child button.context-link:not(.address-link)"
        },
        {
          "selector": "#client-list tbody tr:first-child .client-address .address-link"
        },
        {
          "selector": "#client-list tbody tr:first-child td:nth-child(4) .client-state",
          "all": true,
          "limit": 3
        },
        {
          "selector": "#client-list tbody tr:first-child td:nth-child(5) .client-state"
        }
      ],
      "title": "Encuentra rápidamente a tus clientes",
      "text": "Busca por nombre o filtra tu cartera. Abre la ficha desde el nombre y consulta la ubicación desde la dirección. Los estados energéticos y de mantención orientan tus próximas acciones.",
      "stage": "Contextualizar",
      "nav": "Clientes"
    },
    {
      "page": "Análisis energético",
      "section": "Menú Análisis energético",
      "ready": "#monitor-tabs",
      "targets": [
        {
          "selector": "#monitor-tabs .nav-link",
          "all": true,
          "limit": 3,
          "tourId": "energia-pestanas"
        },
        {
          "selector": "#monitor-client",
          "tourId": "energia-instalacion"
        }
      ],
      "title": "Conoce el rendimiento de tus instalaciones",
      "text": "Monitoreo en vivo muestra el comportamiento reciente; Análisis de instalación, la producción diaria; y Evaluación del detector permite comparar criterios sobre el historial, manteniendo el detector operativo intacto.",
      "stage": "Analizar",
      "nav": "Análisis energético"
    },
    {
      "page": "Recomendaciones",
      "section": "Menú Recomendaciones",
      "ready": "#rec-status",
      "targets": [
        {
          "selector": "#rec-status",
          "tourId": "recomendaciones-estado"
        },
        {
          "selector": "#rec-type",
          "tourId": "recomendaciones-tipo"
        },
        {
          "selector": "#rec-order",
          "tourId": "recomendaciones-orden"
        }
      ],
      "title": "Elige la atención adecuada",
      "text": "Consulta los problemas, su prioridad y la evidencia. Decide si corresponde verificar la conectividad, realizar una mantención o coordinar una visita. El seguimiento permite comprobar la recuperación.",
      "stage": "Decidir",
      "nav": "Recomendaciones"
    },
    {
      "page": "Agenda",
      "section": "Menú Agenda",
      "arrow": false,
      "ready": "#agenda-tabs",
      "targets": [
        {
          "selector": "#agenda-tabs .tab, #agenda-tabs [role=tab]",
          "fallbackSelector": "#agenda-tabs",
          "all": true,
          "limit": 3,
          "whole": true
        },
        {
          "selector": "#calendar-mode",
          "whole": true,
          "tourId": "agenda-vista"
        }
      ],
      "title": "Organiza tus próximas visitas",
      "text": "Consulta Calendario, Solicitudes y Disponibilidad. Solar Manager recomienda una fecha y jornada según capacidad, ubicación, duración y prioridad. Coordina el contacto y confirma la visita para reservar capacidad.",
      "stage": "Coordinar",
      "nav": "Agenda"
    },
    {
      "page": "Mapa",
      "section": "Menú Mapa",
      "ready": "#map-town",
      "targets": [
        {
          "selector": "#map-town",
          "tourId": "mapa-comuna"
        },
        {
          "selector": "#map-level",
          "tourId": "mapa-prioridad"
        },
        {
          "selector": "#map-coordinate-toggle",
          "tourId": "mapa-coordenadas"
        }
      ],
      "title": "Localiza tus instalaciones",
      "text": "Filtra por comuna y prioridad, explora los marcadores y encuentra la base operativa. Accede a las fichas o utiliza la vista de coordenadas cuando la cartografía no esté disponible.",
      "stage": "Localizar",
      "nav": "Mapa"
    },
    {
      "page": null,
      "section": "Notificaciones",
      "ready": "#notif-burbuja",
      "targets": [
        {
          "selector": "#notif-burbuja",
          "tourId": "notificaciones-acceso"
        }
      ],
      "title": "Consulta las novedades",
      "text": "La campana reúne señales en vivo, avisos diarios, respuestas de clientes y recuperaciones verificadas. Desde cada aviso puedes acceder a la gestión relacionada y organizar tu bandeja.",
      "stage": "Informarse"
    },
    {
      "page": null,
      "section": "Mi trabajo",
      "ready": "#mi-trabajo-toggle",
      "targets": [
        {
          "selector": "#mi-trabajo-toggle",
          "tourId": "mi-trabajo-acceso"
        }
      ],
      "title": "Retoma tu trabajo donde lo dejaste",
      "text": "El maletín recupera fichas con su última pestaña, visitas y contactos recientes. Consulta las gestiones pendientes sin buscar nuevamente la información.",
      "stage": "Continuar"
    }
  ],
  "help": [
    {
      "title": "Guía de funcionamiento",
      "icon": "book",
      "sections": [
        [
          "Menú Inicio",
          "Consulta los problemas técnicos activos, las mantenciones pendientes y las visitas confirmadas. Distingue qué casos requieren atención, cuáles están agendados y cuáles permanecen en seguimiento. Selecciona las cifras subrayadas para abrir los casos y revisa los resultados de visitas que aún debes registrar."
        ],
        [
          "Menú Clientes",
          "Busca y filtra tu cartera. Selecciona el nombre del cliente para abrir su ficha o la dirección para consultar su ubicación. Interpreta los estados energéticos y de mantención; la ficha reúne los antecedentes técnicos y el historial de gestiones de cada instalación."
        ],
        [
          "Menú Análisis energético",
          "Usa Monitoreo en vivo para observar el comportamiento reciente, Análisis de instalación para estudiar la producción diaria y Evaluación del detector para comparar criterios alternativos sin modificar el detector operativo. Una medición ausente no equivale a generación cero."
        ],
        [
          "Menú Recomendaciones",
          "Revisa los problemas, su prioridad y la evidencia técnica. Decide si corresponde verificar la conectividad, realizar una mantención o coordinar una visita. Una visita agendada no significa que el problema esté resuelto: verifica su evolución en seguimiento."
        ],
        [
          "Menú Agenda",
          "Consulta Calendario, Solicitudes y Disponibilidad. Al proponer una visita, Solar Manager recomienda una fecha y jornada según capacidad, ubicación, duración y prioridad. Una propuesta pendiente no reserva capacidad. Coordina con el cliente por Gmail o mediante contacto manual y confirma cuando corresponda."
        ],
        [
          "Menú Mapa",
          "Localiza las instalaciones y la base operativa del técnico. Filtra por comuna y prioridad, consulta los marcadores y accede a las fichas. Si la cartografía no está disponible, utiliza la vista de coordenadas. Los desplazamientos de la agenda son estimaciones geográficas, no rutas viales."
        ],
        [
          "Notificaciones",
          "La campana reúne señales en vivo, avisos del detector diario, respuestas de clientes y recuperaciones verificadas. Abre el caso o la gestión asociada cuando lo necesites. Marcar un aviso como leído o archivarlo no resuelve el problema que lo originó."
        ],
        [
          "Mi trabajo",
          "El maletín permite recuperar fichas con su última pestaña, visitas y gestiones de contacto recientes. Consulta las actividades pendientes y continúa trabajando sin buscar nuevamente la información. Limpiar el historial personal no elimina registros operativos."
        ]
      ]
    },
    {
      "title": "Flujo de atención técnica",
      "icon": "route",
      "sections": [
        [
          "01 · Detectar",
          "Comienza en Inicio: identifica problemas activos, mantenciones pendientes y resultados por registrar."
        ],
        [
          "02 · Analizar",
          "Contrasta las mediciones con la referencia y los antecedentes de la instalación. Ausencia de datos no equivale a generación cero."
        ],
        [
          "03 · Decidir",
          "Consulta Recomendaciones y la pauta técnica. Evalúa si corresponde verificar conectividad, realizar una mantención o coordinar una visita."
        ],
        [
          "04 · Coordinar",
          "Propón una fecha y jornada considerando disponibilidad, duración, prioridad y ubicación. La propuesta pendiente no reserva capacidad. Gmail es el canal automatizado; teléfono y WhatsApp se gestionan manualmente."
        ],
        [
          "05 · Intervenir",
          "Consulta la pauta técnica y registra el resultado de la visita."
        ],
        [
          "06 · Verificar",
          "Comprueba la recuperación en seguimiento. Una visita confirmada o realizada no implica necesariamente que el problema esté resuelto."
        ]
      ]
    },
    {
      "title": "Estados e indicadores",
      "icon": "chart",
      "sections": [
        [
          "Interrupción de generación",
          "Potencia nula bajo las condiciones y criterios de detección aplicables; interpreta su persistencia y contexto."
        ],
        [
          "Sin comunicación",
          "Ausencia de mediciones de la instalación; no equivale necesariamente a generación cero. Distingue esta situación de los huecos del emulador."
        ],
        [
          "Bajo rendimiento",
          "Producción inferior a la referencia según el criterio vigente."
        ],
        [
          "Mantención pendiente",
          "Mantención próxima o vencida que requiere planificación."
        ],
        [
          "Pendientes",
          "Casos activos que requieren atención o gestión."
        ],
        [
          "Agendados",
          "Casos asociados a una visita; aún pueden requerir el registro de su resultado."
        ],
        [
          "En seguimiento",
          "Casos cuya evolución energética se está verificando."
        ],
        [
          "Historial",
          "Casos anteriores; consulta su resultado y estado."
        ],
        [
          "Capacidad de jornada",
          "Estimación de minutos disponibles considerando intervención, desplazamiento geográfico y margen operativo. Una propuesta pendiente no reserva capacidad."
        ],
        [
          "Notificaciones",
          "La lectura o el archivo de un aviso no resuelve el problema asociado."
        ],
        [
          "Mi trabajo",
          "Historial personal de consultas y gestiones pendientes. Limpiarlo no elimina registros de trabajo."
        ]
      ]
    },
    {
      "title": "Sobre Solar Manager",
      "icon": "info",
      "sections": [
        [
          "Propósito",
          "Entorno de apoyo a la gestión técnica de instalaciones fotovoltaicas."
        ],
        [
          "Proyecto universitario",
          "Ingeniería Civil Matemática · Universidad de Valparaíso · 2026."
        ],
        [
          "Alcance",
          "Escenario académico con telemetría sintética e integración de Gmail. El restablecimiento de conectividad es una simulación, no control remoto de un inversor real. Las ubicaciones y desplazamientos son referenciales; no sustituye el juicio profesional."
        ],
        [
          "Evaluación del detector",
          "Evaluación retrospectiva de criterios alternativos; no modifica el detector operativo."
        ],
        [
          "Mapa",
          "MapLibre y OpenFreeMap, sin suscripciones ni tokens. La cartografía requiere conexión a Internet."
        ]
      ]
    }
  ]
};
