# Rumi Bot — Documento de desarrollo

**Versión:** 1.0 — Borrador para aprobación
**Encargado del desarrollo:** Por definir
**Persona que aprueba:** Dueño/a de la Network RUMI

---

## 1. Propósito y visión general

**Rumi Bot** es un asistente central de la Network RUMI dentro de Discord. Su objetivo es ordenar y automatizar la gestión diaria del servidor de Discord de la network: atender a los usuarios, recoger opiniones y sugerencias, notificar cuando los streamers afiliados están en vivo, y dar una buena primera impresión a quienes entran.

Este documento describe **qué hace el bot y cómo se comporta**, en lenguaje claro y sin requerir conocimientos técnicos.

###
## 2. Sistema de tickets

### Objetivo
Permitir que los usuarios pidan ayuda o reporten problemas de forma ordenada, y que el equipo (staff) los atienda en canales privados.

### Cómo funciona para el usuario
1. En un canal público del servidor hay un **mensaje con varias botones de categoría**.
2. El usuario pulsa la categoría que corresponde:
   - **Soporte general** — dudas sobre el servidor, reglas, etc.
   - **Reporte de jugador** — denunciar a un jugador por infringir las reglas.
   - **Reporte de bug/fallo** — errores del servidor o de plugins.
   - **Postulación a staff** — petición para unirse al equipo (inhabilitado por defecto).
   - **Donaciones/compras** — problemas con compras del servidor.
3. Se abre un **formulario de Discord** con preguntas **distintas según la categoría**:
   - *Reporte de jugador:* nombre del jugador, motivo y pruebas.
   - *Reporte de bug:* qué falló, dónde y cómo reproducirlo.
   - *Postulación:* motivo y experiencia.
   - *Soporte y compras:* descripción de la consulta.
4. Al enviar el formulario, el bot crea un **canal privado** al que solo tienen acceso el usuario y el staff.

### Cómo funciona para el staff
- Al crearse el ticket, de forma paralela se publica un **mensaje de control en un canal privado del staff** (oculto para los usuarios).
- Ese mensaje tiene botones según el tipo de ticket:
  - **Reclamar (claim)** — el staff se asigna el ticket y pasa a atenderlo.
  - **Cerrar con transcript** — disponible siempre.
  - **Según categoría:**
    - *Reporte de jugador:* botón **sanción** para registrar la sanción aplicada.
    - *Postulación:* botones **aprobar / rechazar** (con motivo).
    - *Compra:* botón **asistencia verificada** para marcar la compra atendida.

### Cierre y registro (transcript)
- Los tickets **solo se cierran manualmente** por el staff (no hay cierre automático por inactividad).
- Al cerrar, el **historial completo de la conversación** se guarda de dos formas:
  - **Archivo adjunto** con todo el contenido del ticket.
  - **Copia en el canal de logs del staff**, para consulta futura.

### Quién es "staff"
- El bot considera staff a los **roles configurados** en el archivo de configuración (p. ej. moderador, administrador, manager). Solo esos roles ven el canal de control y los tickets.

---

## 3. Sistema de encuestas

### Objetivo
Que el equipo recopile opiniones del servidor de forma rápida y con datos claros.

### Reglas
- **Solo el staff** puede crear encuestas.
- Cada encuesta puede tener **varias preguntas**, y cada pregunta varias opciones.

### Formatos de respuesta
- **Sí / No con botones** — respuestas rápidas de un clic.
- **Opción múltiple** — el usuario elige entre varias opciones.
- **Temporizador** — la encuesta se cierra automáticamente al terminar el tiempo indicado.

### Comportamiento de votación
- Un usuario puede **cambiar su voto** mientras la encuesta siga abierta.
- Mientras está abierta, los resultados y porcentajes **no se muestran**.
- Al finalizar, **todos ven el resultado**: conteo de votos y **porcentajes** de cada opción.

---

## 4. Sistema de sugerencias

### Objetivo
Recoger ideas de la comunidad de forma ordenada y controlada, sin que el canal público se llene de mensajes sin filtrar.

### Los tres canales
El sistema usa **tres canales** con funciones distintas:

1. **Canal de panel** — contiene un mensaje fijo con la información relevante y un botón **"Nueva sugerencia"**. Al pulsarlo se abre un formulario de Discord que incluye un **campo de nombre**: la persona puede escribir cualquier nombre que elija (apodo, nombre de jugador, lo que quiera) o indicar explícitamente que prefiere ir **anónimo**. Ese nombre no se comprueba contra su cuenta, es libre.
   - Aun así, el **mensaje del canal de log siempre indicará quién es el autor real** (su usuario de Discord), para que el staff sepa en todo momento quién envió la sugerencia.
2. **Canal de log / administración** (privado para el staff) — aquí llegan las sugerencias en primer lugar.
3. **Canal público de sugerencias** — aquí se publican únicamente las sugerencias aceptadas.

### Flujo completo
1. El usuario pulsa el botón en el panel y envía el formulario.
2. La sugerencia **no se publica automáticamente**: primero entra al **canal de log** en estado **Pendiente**.
3. El staff la revisa y la marca como:
   - **Válida** → la sugerencia **se publica en el canal público** y se activan los botones de votación.
   - **Inválida** → se descarta indicando el **motivo**.
4. En el canal público, cualquier usuario puede votar con botones (p. ej. aprobar / rechazar). Al pulsar un botón, **todos los botones se desactivan para ese usuario** (un voto por persona).
5. El **mensaje del canal de log se transforma** para reflejar la evolución de la sugerencia y ofrece al staff las acciones disponibles:
   - **Aceptar (implementar)** con motivo.
   - **Rechazar** con motivo.
   - **Marcar como duplicada** (con referencia a la sugerencia original).
   - **Dejar sin decisión final** (nombre del estado a definir): el staff no quiere aceptarla ni rechazarla todavía, pero tampoco dejarla sin respuesta, así que se le **da una respuesta** al autor quedando la sugerencia en un estado intermedio. Aun así, el **mensaje del canal de log mantiene activos los botones de aceptar y rechazar**, para que el staff pueda decidir en el momento que considere oportuno.

### Estados por los que pasa una sugerencia

| Estado              | Descripción                                                                                                                                                                           |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Pendiente           | Recibida, a la espera de revisión del staff.                                                                                                                                          |
| Válida / Inválida   | Decisión de la revisión inicial del staff.                                                                                                                                            |
| Implementada        | Aceptada y realizada, con motivo.                                                                                                                                                     |
| Rechazada           | No se implementará, con motivo.                                                                                                                                                       |
| Duplicada           | Ya existe una sugerencia igual, con referencia.                                                                                                                                       |
| Sin decisión final¹ | Se responde al autor sin aceptar ni rechazar todavía; los botones de aceptar/rechazar siguen activos en el canal de log y al aceptar o rechazar se sobreescribe el motivo y decisión. |

- **Cualquier estado definitivo (implementada, rechazada, duplicada) siempre requiere escribir el motivo.**
- En el estado de **sin decisión final**, la sugerencia no está cerrada pero aún así se puede dar un motivo: el staff puede decidir **aceptar o rechazar en cualquier momento posterior**, y las sugerencias que quedaron sin decidir permanecen visibles/configurables para su seguimiento.
- Las sugerencias son **definitivas**: el autor no puede editarlas ni retirarlas una vez enviadas.
## 6. Notificaciones de Twitch

### Objetivo
Avisar a la comunidad cuando los **streamers afiliados a la Network RUMI** se pongan en vivo.

### Gestión de streamers
- El staff añade o elimina streamers con **comandos** (p. ej. `añadir streamer`, `quitar streamer`).
- El bot guarda la lista de streamers vigilados.

### Comprobación
- El bot revisa si algún streamer está en vivo **cada 5 minutos**.

### Anuncio de "en vivo"
- Los anuncios se publican en un **canal dedicado a Twitch**.
- El aviso es una **tarjeta (embed)** con:
  - La **miniatura** del stream en directo.
  - El **nombre** del streamer.
  - El **juego** que está transmitiendo.
  - Un botón **"Ver en Twitch"** que lleva directo al canal del streamer.

---

## 8. Configuración general

Todo lo ajustable del bot vive en un **archivo de configuración** que edita el dueño, sin necesidad de tocar código:

- **Canales**: dónde están los paneles de tickets y sugerencias, canal de control del staff, canal de logs, canal de Twitch, canal de bienvenida, etc.
- **Roles**: qué roles son "staff", qué rol se entrega al unirse, etc.
- **Categorías de tickets**: cuáles están activas (por ejemplo, la postulación a staff está **inhabilitada por defecto** y puede activarse cuando el equipo lo decida).

El idioma del bot es **español**.
