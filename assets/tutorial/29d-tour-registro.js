/* Registro de instalaciones: navegación de consulta, sin rellenar ni guardar. */
window.PrismaRegistroTour = [
  {
    "view": "page",
    "nav": "Clientes",
    "section": "Menú Clientes",
    "title": "Incorpora una instalación a tu cartera",
    "text": "Desde Clientes, selecciona Registrar instalación. Reúne los datos de contacto, ubicación, montaje y equipamiento para completar la ficha.",
    "targets": [
      {
        "registroOpener": "registrar-instalacion"
      }
    ]
  },
  {
    "view": "choice",
    "section": "Registrar instalación · Tipo de registro",
    "title": "Elige el tipo de registro",
    "text": "Nuevo cliente crea una ficha nueva. Cliente existente permite una ampliación, reemplazo o cambio de domicilio; al confirmar, se conserva el historial de la ficha anterior archivada.",
    "targets": [
      {
        "selector": "#modal-body .solar-choice",
        "all": true,
        "limit": 2,
        "whole": true
      }
    ]
  },
  {
    "view": "cliente",
    "label": "Cliente",
    "section": "Registrar instalación · Cliente",
    "title": "Registra los datos del cliente",
    "text": "Completa el nombre, teléfono, correo, canal preferido y disponibilidad. Estos antecedentes facilitan la coordinación de futuras intervenciones.",
    "targets": [
      {
        "registroTab": "Cliente"
      },
      {
        "registroField": "name"
      },
      {
        "registroField": "email"
      },
      {
        "registroField": "phone"
      },
      {
        "registroField": "perfil-canal_preferido"
      },
      {
        "registroField": "perfil-disponibilidad_cliente"
      }
    ],
    "scroll": "#alta-paso-cliente"
  },
  {
    "view": "propiedad",
    "label": "Propiedad",
    "section": "Registrar instalación · Propiedad",
    "title": "Verifica la ubicación",
    "text": "Indica comuna, calle y número. Buscar dirección ofrece coincidencias mediante Photon y OpenStreetMap. Selecciona la correcta o introduce coordenadas manualmente; se utilizan en el mapa, emulador y planificación geográfica.",
    "targets": [
      {
        "registroTab": "Propiedad"
      },
      {
        "registroField": "comuna"
      },
      {
        "registroField": "perfil-calle"
      },
      {
        "registroField": "perfil-numero_sintetico"
      },
      {
        "selector": "#alta-buscar-direccion",
        "whole": true
      },
      {
        "registroField": "lat"
      },
      {
        "registroField": "lon"
      },
      {
        "selector": "#alta-verificacion-ubicacion",
        "whole": true
      }
    ],
    "scroll": "#alta-paso-propiedad"
  },
  {
    "view": "propiedad",
    "label": "Propiedad",
    "section": "Registrar instalación · Condiciones de acceso",
    "title": "Prepara el trabajo en terreno",
    "text": "Describe la propiedad, cubierta, montaje, acceso y equipamiento necesario. Estos antecedentes ayudan a organizar los recursos de una visita y complementan la evaluación de seguridad en terreno.",
    "targets": [
      {
        "registroTab": "Propiedad"
      },
      {
        "registroField": "perfil-tipo_propiedad"
      },
      {
        "registroField": "perfil-pisos"
      },
      {
        "registroField": "perfil-cubierta"
      },
      {
        "registroField": "perfil-ubicacion_paneles"
      },
      {
        "registroField": "perfil-dificultad_acceso"
      },
      {
        "registroField": "perfil-equipamiento"
      },
      {
        "registroField": "perfil-observaciones_acceso"
      }
    ],
    "scrollField": "perfil-tipo_propiedad"
  },
  {
    "view": "equipo",
    "label": "Equipamiento",
    "section": "Registrar instalación · Equipamiento",
    "title": "Describe el equipamiento fotovoltaico",
    "text": "Selecciona panel, inversor, cantidad, orientación e inclinación. El resumen muestra la potencia de la configuración. El catálogo sintético sirve al escenario académico; la validación eléctrica requiere un diseño técnico específico.",
    "targets": [
      {
        "registroTab": "Equipamiento"
      },
      {
        "registroField": "alta-panel"
      },
      {
        "registroField": "panels"
      },
      {
        "registroField": "alta-inversor"
      },
      {
        "selector": "#alta-resumen-potencia",
        "whole": true
      },
      {
        "registroField": "alta-orientacion"
      },
      {
        "registroField": "alta-inclinacion"
      }
    ],
    "scroll": "#alta-paso-equipo"
  },
  {
    "view": "activacion",
    "label": "Activación",
    "section": "Registrar instalación · Activación",
    "title": "Revisa y activa la instalación",
    "text": "Comprueba las cuatro pestañas y la fecha de instalación. Al guardar, la ficha queda activa y el monitoreo simulado comienza desde su incorporación; la evaluación diaria utiliza jornadas completas.",
    "targets": [
      {
        "registroTab": "Activación"
      },
      {
        "registroField": "install-date"
      },
      {
        "selector": "#alta-resumen-duracion",
        "whole": true
      },
      {
        "registroSave": true
      }
    ],
    "scroll": "#alta-paso-activacion"
  }
];
