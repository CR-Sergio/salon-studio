# Ficha del lead (A03)

El vendedor ve y edita el expediente del lead, agenda citas, lee la bitácora y atiende su conversación de WhatsApp (tomarla, escribir, devolverla al bot). Con el lead ganado, el ADMIN puede reenviar el acceso del anfitrión.

## Sub-features

- `a03-expediente` editar datos ("Editar datos") y etapa ("Etapa:").
- `a03-citas` agendar en la región "Citas y degustaciones" ("+ Agendar", "Agendar cita"), cambiar "Estado de <título>" (p. ej. "Confirmada") y "Reagendar".
- `a03-bitacora` región "Bitácora de actividad": cada cambio deja una línea ("Movió de Nuevo a Contactado", "Tomó la conversación de WhatsApp").
- `a03-archivar` "Archivar" (solo ADMIN, diálogo "Archivar lead") → vuelve a `/crm` sin la tarjeta; la ficha archivada queda de solo lectura con "Lead archivado el …".
- `a03-conversacion` región "Conversación de WhatsApp": burbujas con `data-sender` CONTACT / BOT / AGENT, "Tomar conversación", cuadro "Mensaje para el cliente", "Enviar", "Devolver al bot".
- `a03-reenviar-acceso` "Reenviar acceso" (solo ADMIN, lead WON): enlace nuevo; si no sale por WhatsApp aparece "Copiar enlace".
- `a03-restablecer-acceso` "Restablecer acceso" (solo ADMIN, anfitrión ya activado; ocupa el lugar de "Reenviar acceso"): el diálogo dice a qué teléfono y correo va; al confirmar, la contraseña anterior da 401 y sale un enlace nuevo.

## How to get to it (user POV)

- CRM `/crm` (Kanban) → clic en la tarjeta del lead.
- Desde A06: enlace con el nombre del lead.

## Driving it with control-salon

Preconditions:

- `cs login mariana`. Un lead con conversación: escríbele antes con `cs sim-send <tel> …` (simulador-whatsapp.md); el guion C01 crea el lead.
- `LID=$(cs api-get /crm/leads --expr "d => (d.items ?? d).find(l => JSON.stringify(l).includes('<7 últimos dígitos del tel>')).id")`.

- **Abrir.** `cs goto /crm/$LID` (o, si el nombre es único, `cs goto /crm` y `cs click --text "<nombre del lead>"`; los leads del simulador se llaman todos "Contacto simulado"). Luego `cs snapshot` → h1 con el nombre.
- **Conversación.** `cs snapshot --within "Conversación de WhatsApp"` → insignia "Atiende: bot" y burbujas "Asistente IA Salón Studio".
- **Tomar.** `cs click --within "Conversación de WhatsApp" --role button --name "Tomar conversación"` y `cs wait-text "Atiende: humano"`. En el snapshot, "Mensaje para el cliente" ya no sale `[disabled]`.
- **Escribir.**
  1. `cs fill --within "Conversación de WhatsApp" --label "Mensaje para el cliente" --value "Prueba <hora>"`.
  2. `cs click --within "Conversación de WhatsApp" --role button --name Enviar --exact`.
  3. `cs wait-text "Prueba <hora>"` → aparece una burbuja azul marino con el nombre de Mariana (`data-sender="AGENT"`).
- **Lado del dato.**
  - `cs api-get /whatsapp/leads/$LID/conversation --expr "d => ({mode: d.mode, ultimo: d.messages.at(-1)})"` → `mode: "HUMAN"`, y el último mensaje trae `sender: "AGENT"` y el `agent_name` de Mariana.
  - `cs sim-read <tel>` → el cliente ve el texto y `modo: HUMAN`. Además, `cs sim-send <tel> "Gracias"` imprime "(sin respuesta del bot…)".
- **Devolver.** `cs click --within "Conversación de WhatsApp" --role button --name "Devolver al bot"`. Luego `cs api-get /whatsapp/leads/$LID/conversation --expr "d => d.mode"` → `BOT`.
- **Reenviar acceso.** Con el lead WON (cotizador.md), `cs click --role button --name "Reenviar acceso"` y luego `cs snapshot`:
  - con canal, el aviso "Se mandó un acceso nuevo por WhatsApp; el anterior ya no sirve.";
  - sin canal, el botón "Copiar enlace" (ver [propuesta-b04.md](propuesta-b04.md) para lo que se puede abrir).
- **Citas y etapa.**
  1. `cs click --within "Citas y degustaciones" --role button --name "+ Agendar"`.
  2. `cs fill --label "Título *" --value "Cita Prueba <hora>"`.
  3. `cs fill --label "Fecha y hora *" --value 2027-01-15T18:00`.
  4. `cs select --within "Citas y degustaciones" --label Recinto --value "Jardín Principal"` (opcional; con recinto, la cita sale en A04).
  5. `cs click --role button --name "Agendar cita"` y `cs wait-text "Cita Prueba <hora>"`.
  6. `cs select --label "Estado de Cita Prueba <hora>" --value Confirmada` → `elegido: CONFIRMED`.
  7. `cs select --label "Etapa:" --value "<n>. <etapa>"` con la siguiente etapa del lead (las opciones llevan número: "2. Contactado", "3. Cita agendada"…), y `cs wait-text "Movió de <actual> a <nueva>"` en la bitácora.
  8. `cs api-get /crm/leads/$LID/appointments --expr "d => (d.items ?? d).map(a => a.status)"` → `["CONFIRMED"]`, y `cs api-get /crm/leads/$LID --expr "d => d.stage"` → la etapa nueva.
- **Archivar.** Con un lead de prueba (`Prueba <hora>` de crm-kanban.md):
  1. `cs goto /crm/<id>`, `cs click --role button --name Archivar --exact` y `cs click --within "Archivar lead" --role button --name Archivar --exact`.
  2. `cs wait-settle` → `quieto en /crm`, sin la tarjeta.
  3. `cs api-get /crm/leads/<id> --expr "d => d.archived_at"` → una fecha, no `null`.

## Gotchas

- "Archivar" abre el diálogo "Archivar lead": "Cancelar" no archiva.
- La hora de la cita y de la bitácora es la del salón (zona del tenant), no la del navegador ni UTC: 18:00 escrito en el formulario sale "18:00" en la bitácora.
- El snapshot muestra el select de estado de la cita como `combobox "Estado de <título>"`. El campo "Título *" se encuentra por su etiqueta o por su placeholder "Recorrido de salón y degustación".
- La conversación se refresca cada 5 s: espera la burbuja con `cs wait-text`, no el clic.
- Escribir sin tomar la conversación devuelve 409 "Primero toma la conversación".
- Fuera de la ventana de 24 h el texto libre se rechaza (409 WINDOW_CLOSED): escribe antes con `cs sim-send` para abrirla.
- El enlace del anfitrión aparece como `/anfitrion/acceso/•••` en el historial a propósito.
- Carlos (SALES) no ve "Reenviar acceso" ni "Archivar", y la API le responde 403 (`cs api-post /leads/$LID/host-access/resend --as carlos` → `403 …`).
- "Reenviar acceso" da 409 si el lead no es WON o si el anfitrión ya activó su cuenta (la ficha muestra entonces "Restablecer acceso").
- Un lead sin WhatsApp no muestra botón ni cuadro: dice "Este lead todavía no escribe por WhatsApp.".
- La etapa Ganado no se elige a mano y un lead WON no sale de WON (409).
- Los errores de la conversación salen como alert dentro de la región; los de etapa, cita o reenvío, en el aviso `role="status"` de abajo a la derecha.
- Editar con un teléfono que ya tiene otro lead avisa del duplicado.
