# Ficha del lead (A03)

El vendedor ve y edita el expediente del lead, agenda citas, lee la bitácora y atiende su conversación de WhatsApp (tomarla, escribir, devolverla al bot). Con el lead ganado, el ADMIN puede reenviar el acceso del anfitrión.

## Sub-features

- `a03-expediente` editar datos ("Editar datos") y etapa ("Etapa:").
- `a03-citas` agendar en la región "Citas y degustaciones" ("+ Agendar", "Agendar cita"), cambiar "Estado de <título>" (p. ej. "Confirmada") y "Reagendar".
- `a03-bitacora` región "Bitácora de actividad": cada cambio deja una línea ("Movió de Nuevo a Contactado", "Tomó la conversación de WhatsApp").
- `a03-archivar` "Archivar" (solo ADMIN, confirm nativo) → vuelve a `/crm` sin la tarjeta; la ficha archivada queda de solo lectura con "Lead archivado el …".
- `a03-conversacion` región "Conversación de WhatsApp": burbujas con `data-sender` CONTACT / BOT / AGENT, "Tomar conversación", cuadro "Mensaje para el cliente", "Enviar", "Devolver al bot".
- `a03-reenviar-acceso` "Reenviar acceso" (solo ADMIN, lead WON): enlace nuevo; si no sale por WhatsApp aparece "Copiar enlace".

## How to get to it (user POV)

- CRM `/crm` (Kanban) → clic en la tarjeta del lead.
- Desde A06: enlace con el nombre del lead.

## Driving it with the built-in browser

Preconditions:

- Sesión de Mariana. Un lead con conversación: escríbele antes desde el simulador (simulador-whatsapp.md); el guion C01 crea el lead.

- **Abrir.** `navigate http://localhost:3011/crm`, `find` el nombre del lead, clic. h1 con el nombre.
- **Conversación.** `read_page` de la región "Conversación de WhatsApp": insignia "Atiende: bot" y burbujas "Asistente IA Salón Studio".
- **Tomar.** Clic en "Tomar conversación". La insignia pasa a "Atiende: humano" y se habilita "Mensaje para el cliente".
- **Escribir.** Llena "Mensaje para el cliente" y clic en "Enviar". Aparece una burbuja azul marino con el nombre de Mariana (`data-sender="AGENT"`).
- **Lado del dato.** `GET /api/v1/whatsapp/leads/<id>/conversation` como Mariana: último mensaje con `sender: "AGENT"` y `agent_name` de Mariana; `mode: "HUMAN"`. En el simulador el cliente ve el texto y el bot no contesta.
- **Devolver.** Clic en "Devolver al bot": `mode: "BOT"`.
- **Reenviar acceso.** Con el lead WON (cotizador.md), "Reenviar acceso": aviso "Se mandó un acceso nuevo por WhatsApp; el anterior ya no sirve." o, sin canal, "Copiar enlace" (ver [propuesta-b04.md](propuesta-b04.md) para conseguir un enlace usable).
- **Citas y etapa.** "+ Agendar" con "Título *", "Fecha y hora *" y "Recinto" → "Agendar cita"; luego "Estado de <título>" = "Confirmada". En "Etapa:" elige Contactado → la bitácora muestra "Movió de Nuevo a Contactado". API: `GET /api/v1/crm/leads/<id>/appointments` → `status: "CONFIRMED"`.
- **Archivar.** Con un lead de prueba, acepta el diálogo y pulsa "Archivar" → `/crm` sin la tarjeta; `GET /api/v1/crm/leads/<id>` trae `archived_at`.

## Gotchas

- "Archivar" usa `confirm()` nativo, que el navegador integrado no acepta: antes del clic ejecuta `window.confirm=()=>true` con `javascript_tool` (probado el 20/11/2026, `archived_at` se llenó y la vista volvió a `/crm`).
- `find` muestra el select de estado de la cita con el texto de la opción ("Programada"); su `aria-label` es "Estado de <título>". El campo "Título *" se encuentra por su placeholder "Recorrido de salón y degustación".
- La conversación se refresca cada 5 s; espera la burbuja, no el clic.
- Escribir sin tomar la conversación devuelve 409 "Primero toma la conversación".
- Fuera de la ventana de 24 h el texto libre se rechaza (409 WINDOW_CLOSED): escribe desde el simulador para abrirla.
- El enlace del anfitrión aparece como `/anfitrion/acceso/•••` en el historial a propósito.
- Carlos (SALES) no ve "Reenviar acceso" ni "Archivar", y la API le responde 403.
- "Reenviar acceso" da 409 si el lead no es WON o si el anfitrión ya activó su cuenta.
- Un lead sin WhatsApp no muestra botón ni cuadro: dice "Este lead todavía no escribe por WhatsApp.".
- La etapa Ganado no se elige a mano y un lead WON no sale de WON (409).
- Los errores de la conversación salen como alert dentro de la región; los de etapa, cita o reenvío, en el aviso `role="status"` de abajo a la derecha.
- Editar con un teléfono que ya tiene otro lead avisa del duplicado.
