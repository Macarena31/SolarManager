/* Disponibilidad: consultas de configuración, nunca acciones de guardado. */
window.PrismaDisponibilidadTour = [
  {
    "view": "page",
    "nav": "Agenda",
    "section": "Agenda · Disponibilidad",
    "title": "Consulta tu disponibilidad habitual",
    "text": "Las jornadas AM y PM muestran la capacidad semanal efectiva. Horarios, excepciones y bloqueos ayudan a organizar las visitas, incluyendo desplazamientos y márgenes de tiempo.",
    "targets": [
      {
        "availabilityTab": true
      },
      {
        "availabilityCard": "Disponibilidad habitual"
      }
    ],
    "scrollCard": "Disponibilidad habitual"
  },
  {
    "view": "page",
    "section": "Agenda · Excepciones semanales",
    "title": "Adapta tu semana de trabajo",
    "text": "Con las excepciones semanales puedes habilitar fines de semana, ajustar horarios o deshabilitar jornadas recurrentes. Los bloqueos permiten gestionar fechas concretas.",
    "targets": [
      {
        "availabilityCard": "Excepciones semanales"
      },
      {
        "availabilityOpener": "config-jornada"
      }
    ],
    "scrollCard": "Excepciones semanales"
  },
  {
    "view": "config-jornada",
    "section": "Disponibilidad · Configurar jornada",
    "title": "Configura una jornada",
    "text": "Selecciona el día y la jornada AM o PM. Habilitar jornada para recibir visitas permite incorporarla a tu disponibilidad semanal, también durante el fin de semana.",
    "targets": [
      {
        "selector": "#modal-body .prisma-av-form-grid",
        "whole": true
      },
      {
        "selector": "#modal-body .prisma-av-check",
        "whole": true
      }
    ],
    "scroll": "#modal-body .prisma-av-form-grid"
  },
  {
    "view": "config-jornada",
    "section": "Disponibilidad · Horario y capacidad",
    "title": "Ajusta horarios y capacidad",
    "text": "Configura las horas de inicio y término y el máximo de visitas de una jornada habilitada. Solar Manager comprueba los compromisos existentes al guardar; Restablecer valores recupera la configuración base.",
    "targets": [
      {
        "selector": "#config-jornada-horarios",
        "whole": true
      },
      {
        "selector": "#modal-body .prisma-av-capacity-row",
        "whole": true
      },
      {
        "selector": "#modal-body .prisma-av-form-actions",
        "whole": true
      }
    ],
    "scroll": "#config-jornada-horarios"
  },
  {
    "view": "page",
    "section": "Agenda · Bloqueos de fechas",
    "title": "Organiza los bloqueos de fechas",
    "text": "Utiliza Gestionar bloqueos y feriados para reservar una jornada o un día completo en el que no podrás atender visitas. Las excepciones autorizadas se gestionan de forma individual.",
    "targets": [
      {
        "availabilityCard": "Bloqueos de fechas"
      },
      {
        "availabilityOpener": "bloquear-jornada"
      }
    ],
    "scrollCard": "Bloqueos de fechas"
  },
  {
    "view": "bloquear-jornada",
    "section": "Disponibilidad · Bloqueos y feriados",
    "title": "Administra bloqueos y feriados",
    "text": "Selecciona la fecha, jornada y acción: Bloquear, Desbloquear, Habilitar feriado o Restablecer feriado. Habilitar un feriado modifica solo su restricción nacional, conservando los bloqueos particulares y la disponibilidad semanal.",
    "targets": [
      {
        "selector": "#modal-body .prisma-av-form-grid",
        "whole": true
      },
      {
        "selector": "#modal-body .prisma-av-block-action",
        "whole": true
      },
      {
        "selector": "#modal-body .prisma-av-form-actions",
        "whole": true
      }
    ],
    "scroll": "#modal-body .prisma-av-form-grid"
  },
  {
    "view": "page",
    "section": "Agenda · Feriados nacionales",
    "title": "Consulta los próximos feriados",
    "text": "Los feriados nacionales se bloquean por defecto. Consulta las excepciones habilitadas y las jornadas disponibles. Mantener actualizado el calendario permite planificar también los próximos años.",
    "targets": [
      {
        "availabilityCard": "Feriados nacionales de Chile"
      }
    ],
    "scrollCard": "Feriados nacionales de Chile"
  }
];
