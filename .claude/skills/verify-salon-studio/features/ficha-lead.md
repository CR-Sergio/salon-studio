# Ficha del lead (A03)

El vendedor ve y edita el expediente del lead, agenda citas, lee la bitácora y atiende su conversación de WhatsApp (tomarla, escribir, devolverla al bot). Con el lead ganado, el ADMIN puede reenviar el acceso del anfitrión.

## Sub-features

- `a03-expediente` editar datos ("Editar datos") y etapa ("Etapa:").
- `a03-citas` agendar en la región "Citas y degustaciones" ("+ Agendar", "Agendar cita").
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
- **Reenviar acceso.** Con el lead WON (cotizador.md), "Reenviar acceso": aviso "Se mandó un acceso nuevo…" o botón "Copiar enlace".

## Gotchas

- La conversación se refresca cada 5 s; espera la burbuja, no el clic.
- Escribir sin tomar la conversación devuelve 409 "Primero toma la conversación".
- Fuera de la ventana de 24 h el texto libre se rechaza (409 WINDOW_CLOSED): escribe desde el simulador para abrirla.
- El enlace del anfitrión aparece como `/anfitrion/acceso/•••` en el historial a propósito.
- Carlos (SALES) no ve "Reenviar acceso" y la API le responde 403.
