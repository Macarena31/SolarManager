/* Notificaciones: solo apertura y cierre visual. No cambia filtros ni ejecuta acciones de aviso. */
window.PrismaAvisosTour = [
  {
    "view": "bell",
    "section": "Notificaciones · Campana",
    "title": "Consulta tus novedades",
    "text": "La campana está disponible desde cualquier página. Su contador muestra los avisos activos sin leer. Selecciónala para abrir la bandeja.",
    "targets": [
      {
        "selector": "#notif-burbuja",
        "whole": true,
        "tourId": "notificaciones-acceso"
      },
      {
        "selector": "#notif-contador",
        "whole": true
      }
    ]
  },
  {
    "view": "filters",
    "section": "Notificaciones · Bandeja",
    "title": "Organiza tus avisos",
    "text": "No leídas reúne avisos por revisar; Leídas, los que ya consultaste; e Historial, los archivados o cerrados. Selecciona la vista que necesites.",
    "targets": [
      {
        "selector": "#notif-panel .notif-cabecera",
        "whole": true
      },
      {
        "selector": "#notif-filtro",
        "whole": true
      }
    ]
  },
  {
    "view": "origin",
    "section": "Notificaciones · Origen del aviso",
    "title": "Conoce el origen de los avisos",
    "text": "Señal en vivo informa del comportamiento reciente; Detector diario evalúa jornadas consolidadas. Respuesta de cliente informa sobre coordinación y Recuperación verificada sobre una recuperación comprobada.",
    "targets": [
      {
        "selector": "#notif-lista .notif-fila",
        "whole": true
      },
      {
        "selector": "#notif-lista .notif-meta",
        "whole": true
      }
    ]
  },
  {
    "view": "access",
    "section": "Notificaciones · Acceso a la gestión",
    "title": "Accede a la información relacionada",
    "text": "Revisar caso, Ver monitoreo, Ver respuesta y Ver gestión te llevan a los antecedentes correspondientes según el origen del aviso.",
    "targets": [
      {
        "selector": "#notif-lista .notif-ir",
        "whole": true,
        "all": true,
        "limit": 3
      }
    ]
  },
  {
    "view": "organize",
    "section": "Notificaciones · Lectura y archivo",
    "title": "Mantén organizada tu bandeja",
    "text": "Marca avisos como leídos o archívalos para organizar su consulta. Los avisos leídos que siguen activos pasan al historial tras 24 horas. La gestión técnica y el estado de la visita se mantienen independientes.",
    "targets": [
      {
        "selector": "#notif-leer-todas",
        "whole": true
      },
      {
        "selector": "#notif-lista .notif-fila .notif-link",
        "whole": true,
        "all": true,
        "limit": 4
      }
    ]
  },
  {
    "view": "position",
    "section": "Notificaciones · Continuidad del trabajo",
    "title": "Personaliza el acceso a tus avisos",
    "text": "Arrastra la campana para ubicarla donde te resulte cómoda. Restablecer posición recupera su lugar original. Cierra la bandeja para continuar en la misma página.",
    "targets": [
      {
        "selector": "#notif-restablecer",
        "whole": true
      },
      {
        "selector": "#notif-cerrar",
        "whole": true
      }
    ]
  }
];
