/* Respuestas del cliente. Solo consulta; nunca se ejecutan botones type=action. */
window.PrismaRespuestaTour = [
  {
    "view": "list",
    "nav": "Agenda",
    "section": "Agenda · Solicitudes",
    "title": "Consulta tus solicitudes",
    "text": "Solicitudes reúne las propuestas de atención y sus resultados. La capacidad queda reservada al confirmar una visita, después de verificar la jornada.",
    "targets": [
      {
        "respuestaTab": true
      },
      {
        "selector": ".prisma-solicitudes-cabecera",
        "whole": true
      },
      {
        "selector": ".solicitudes-tabla thead",
        "whole": true
      }
    ],
    "scroll": ".prisma-solicitudes-cabecera"
  },
  {
    "view": "list",
    "nav": "Agenda",
    "section": "Agenda · Solicitudes",
    "title": "Encuentra la gestión que necesitas",
    "text": "Consulta el cliente, fecha, jornada, motivo y canal. Gestionar contacto permite continuar una propuesta pendiente. Visita vinculada muestra el estado actual de la intervención.",
    "targets": [
      {
        "respuestaTab": true
      },
      {
        "selector": ".solicitudes-tabla thead",
        "whole": true
      },
      {
        "respuestaRow": "respuesta-jornada"
      },
      {
        "respuestaOpener": "respuesta-jornada"
      }
    ],
    "scroll": ".solicitudes-tabla"
  },
  {
    "view": "contact",
    "section": "Solicitudes · Gestionar contacto",
    "title": "Consulta los detalles de la propuesta",
    "text": "Revisa el motivo, estado y preferencias del cliente. Cuando se trata de una visita, encontrarás también su fecha, jornada y duración; una verificación remota tiene su propio resultado.",
    "targets": [
      {
        "selector": "#modal-body .solar-contact-head",
        "whole": true
      },
      {
        "selector": "#modal-body .solar-contact-metrics",
        "whole": true
      },
      {
        "selector": "#modal-body .solar-contact-preferences",
        "whole": true
      }
    ],
    "scroll": "#modal-body .solar-contact-head"
  },
  {
    "view": "contact",
    "section": "Solicitudes · Canal de contacto",
    "title": "Elige el canal de contacto",
    "text": "Gmail permite enviar comunicaciones y procesar respuestas automáticamente. Con Teléfono y WhatsApp puedes registrar el resultado de forma manual. El cambio de canal queda registrado en la gestión.",
    "targets": [
      {
        "selector": "#modal-body .solar-contact-channels",
        "whole": true
      },
      {
        "selector": "#modal-body .solar-contact-gmail",
        "whole": true
      },
      {
        "selector": "#modal-body .solar-contact-send",
        "whole": true
      },
      {
        "selector": "#modal-body .solar-contact-phone",
        "whole": true
      }
    ],
    "scroll": "#modal-body .solar-contact-channels"
  },
  {
    "view": "contact",
    "manual": true,
    "section": "Solicitudes · Resultado del contacto",
    "title": "Registra la respuesta del cliente",
    "text": "Consulta las opciones de aceptación, rechazo, otra fecha o jornada y sin respuesta. Una aceptación presencial se confirma tras verificar capacidad; una verificación remota permite indicar si se restableció la conectividad.",
    "targets": [
      {
        "selector": "#modal-body .solar-op-fields",
        "whole": true
      },
      {
        "selector": "#modal-body .solar-contact-save",
        "whole": true
      }
    ],
    "scroll": "#modal-body .solar-op-fields"
  },
  {
    "view": "contact",
    "section": "Solicitudes · Más acciones",
    "title": "Adapta la propuesta al cliente",
    "text": "Más acciones permite editar o cancelar una solicitud. Las visitas confirmadas se reagendan o cancelan desde Agenda, conservando sus propios estados y antecedentes.",
    "targets": [
      {
        "selector": "#modal-body .solar-contact-head",
        "whole": true
      },
      {
        "selector": "#modal-body .solicitud-menu-toggle",
        "whole": true
      }
    ],
    "scroll": "#modal-body .solar-contact-head"
  },
  {
    "view": "history",
    "section": "Solicitudes · Ver gestión",
    "title": "Consulta el resultado de una gestión",
    "text": "Ver gestión reúne el resultado histórico, las comunicaciones y la visita vinculada, cuando existe. Este ejemplo cerrado puede pertenecer a otro cliente. Desde Agenda puedes continuar con su intervención.",
    "targets": [
      {
        "selector": "#modal-body .solar-op-heading",
        "all": true,
        "limit": 2,
        "whole": true
      },
      {
        "selector": "#modal-body .solar-op-metrics",
        "all": true,
        "limit": 2,
        "whole": true
      },
      {
        "selector": "#modal-body .solar-contact-details > summary",
        "all": true,
        "limit": 2,
        "whole": true
      }
    ],
    "scroll": "#modal-body .solar-op-heading"
  }
];
