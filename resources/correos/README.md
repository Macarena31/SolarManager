# Correos Prisma Solar A — integración operativa

Los HTML y textos son los siete diseños aprobados. `services/plantillas_correo_solar.py` resuelve sus variables y construye los mensajes MIME con imágenes PNG inline. Las vistas previas usan imágenes embebidas solo para el navegador. No cambiar marcadores de variables ni tokens de respuesta sin revisar el contrato operativo.

- C01/C05: envío explícito desde Gestionar contacto; conservan token y mecanismo de respuesta existentes. Aceptar no reserva capacidad hasta validación y confirmación.
- C02/C06: se encolan dentro de la aceptación efectiva; nunca se envían si la capacidad impide confirmar. Se reutiliza el destinatario explícito de la propuesta enviada o el correo autorizado que el técnico ingresa voluntariamente en el registro manual. No se envía a un correo sintético de ficha por defecto.
- C03: se programa solo para nuevas confirmaciones de esta versión que tengan destinatario autorizado, a las 11:00 de Chile (America/Santiago) del día calendario anterior. Si la aplicación se encuentra apagada, se puede enviar cuando vuelva a conectarse ese mismo día; al llegar la fecha de la visita vence. Una confirmación registrada después de la hora de recordatorio no genera recordatorio. No se crean recordatorios retroactivos para visitas históricas.
- C04: cancelación de visita confirmada, únicamente si existe destinatario explícito asociado a la confirmación de esa versión de visita. Cancelar una solicitud pendiente no equivale a cancelar una visita. No se crean avisos retroactivos.
- C07: responde mediante el mismo token de Gmail; SI = conectividad restablecida según el cliente, NO = persiste, CONTACTARME = requiere contacto. El texto libre se deriva a revisión manual. No cierra la anomalía ni crea una visita.
- Ampliación de actividades sin cambiar jornada: variante contextual de C01/C02, no se presenta como reprogramación.
- Teléfono corporativo: configurar la variable de entorno `SOLAR_TELEFONO_SERVICIO` antes de iniciar el proceso si se conoce el número real. Sin número configurado se muestra el correo de servicio ya existente, en vez del número provisional del diseño.
- SQLite crea `gmail_avisos` automáticamente al usar la cola. No sustituye registros anteriores. El receptor y las confirmaciones siguen usando el mismo worker Gmail. Los envíos inciertos no se repiten automáticamente.

Antes de probar: detener aplicación y emulador, respaldar SQLite, incorporar archivos, reiniciar. Los mensajes que ya se encuentren en cola conservan su contenido histórico. Las pruebas del paquete usaron SQLite temporal y SMTP simulado; no se enviaron mensajes reales ni se validó el render de Gmail en dispositivos reales.
