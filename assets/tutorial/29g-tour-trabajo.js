/* Mi trabajo: consulta del panel y recuperación opcional de una ficha reciente. */
window.PrismaTrabajoTour = [
  {
    "view": "access",
    "section": "Mi trabajo · Acceso",
    "title": "Retoma tu trabajo desde cualquier página",
    "text": "El maletín abre Mi trabajo sin cambiar de página. Recupera tus consultas recientes y encuentra gestiones que necesitan atención.",
    "targets": [
      {
        "selector": "#mi-trabajo-toggle",
        "whole": true,
        "tourId": "mi-trabajo-acceso"
      }
    ]
  },
  {
    "view": "continue",
    "section": "Mi trabajo · Continuar trabajando",
    "title": "Continúa una gestión pendiente",
    "text": "Continuar trabajando aparece cuando una gestión reciente requiere una acción. Selecciona Continuar para volver a su visita o solicitud.",
    "targets": [
      {
        "trabajoSection": "Continuar trabajando"
      }
    ]
  },
  {
    "view": "recent",
    "section": "Mi trabajo · Vistos recientemente",
    "title": "Recupera tus consultas recientes",
    "text": "Vistos recientemente reúne fichas, visitas y contactos de la sesión. Las fichas conservan su última pestaña; las visitas y contactos recuperan sus detalles.",
    "targets": [
      {
        "trabajoSection": "Vistos recientemente"
      },
      {
        "selector": "#mi-trabajo-panel .mi-trabajo-reciente",
        "whole": true,
        "all": true,
        "limit": 3
      }
    ]
  },
  {
    "view": "restore",
    "section": "Mi trabajo · Recuperar una ficha",
    "title": "Vuelve a la última pestaña de una ficha",
    "text": "Selecciona una ficha reciente para abrirla directamente en la pestaña consultada. Así puedes retomar el contexto sin buscar nuevamente al cliente.",
    "targets": [
      {
        "selector": "#modal-body .client-executive-tabs .nav-link.active",
        "whole": true
      },
      {
        "selector": "#modal-title",
        "whole": true
      }
    ]
  },
  {
    "view": "pending",
    "section": "Mi trabajo · Gestiones pendientes",
    "title": "Encuentra tus gestiones pendientes",
    "text": "Consulta las solicitudes abiertas y los resultados de visitas por registrar. Cada acceso te lleva a la gestión correspondiente para continuar cuando lo necesites.",
    "targets": [
      {
        "trabajoSection": "Gestiones pendientes"
      }
    ]
  },
  {
    "view": "clear",
    "section": "Mi trabajo · Historial personal",
    "title": "Organiza tu historial personal",
    "text": "Limpiar historial elimina las referencias de navegación de la sesión. Los clientes, visitas, solicitudes e intervenciones se conservan, así como las gestiones pendientes.",
    "targets": [
      {
        "selector": "#mi-trabajo-panel .mi-trabajo-limpiar",
        "whole": true
      },
      {
        "trabajoSection": "Vistos recientemente"
      }
    ]
  }
];
