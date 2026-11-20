# Simulador de WhatsApp

Un teléfono simulado manda mensajes por el mismo webhook firmado que Meta y el bot comercial contesta (política + RAG; LLM falso en esta instancia). Guion C01/C01b: boda de 250 personas el 20/03/2027 con presupuesto de 400 mil termina con apartado de 48 h y el lead en QUALIFIED.

## Sub-features

- `sim-rag` pregunta del salón → respuesta con datos del tenant.
- `sim-ajena` pregunta ajena → "No tengo ese dato" y oferta de persona.
- `sim-c01` guion C01/C01b con botones (apartar / otra fecha).
- `sim-asesor` "quiero hablar con un asesor" → pasa a humano y el bot calla.

## How to get to it (user POV)

- Menú lateral → "Simulador de WhatsApp" (`/simulador-whatsapp`); solo existe con `WHATSAPP_SIMULATOR=1` (verify.sh lo enciende).

## Driving it with the built-in browser

Preconditions:

- Sesión de Mariana. Teléfono nuevo por corrida en "Teléfono del cliente" (p. ej. `81 4` + 7 dígitos).

- **Mensaje.** En la región "Teléfono simulado", llena el cuadro "Mensaje" y clic "Enviar". La lista "Conversación" muestra el texto y, en menos de 20 s, la respuesta.
- **RAG.** Primer mensaje "Hola" → saludo ("Soy el asistente virtual…"); luego "¿Cuántas personas caben en el Salón Gran Imperial?" → contiene "Recinto: Salón Gran Imperial".
- **C01.** "Hola, queremos una boda de 250 personas el 20 de marzo 2027, presupuesto 400 mil" → oferta con botón del recinto; clic → "Te aparté … por 48 horas".
- **Lado del dato.** Kanban `/crm`: lead nuevo en QUALIFIED; A04 `/calendario` en marzo 2027 muestra el apartado.

## Gotchas

- "somos 250 personas" y "presupuesto 400 mil" NO pasan a asesor (suite `services/whatsapp-broker/eval/rag_suite.json` → `asesor`).
- El LLM es falso (`E2E_FAKE_LLM`): sirve para el flujo, no para juzgar la redacción del bot.
- Desde el Sprint 10 el **primer** mensaje de un teléfono nuevo recibe el saludo comercial (pide tipo de evento, fecha, invitados y presupuesto), no la respuesta del RAG: manda la pregunta del salón en un segundo mensaje. Probado el 20/11/2026: "Aforo del Salón Gran Imperial" como segundo mensaje → "Recinto: Salón Gran Imperial…"; `GET …/conversation` dio `IN CONTACT` / `OUT BOT`.
- Los embeddings falsos solo acercan frases con palabras en común. Las de aforo ("cuántas", "personas", "caben", "capacidad", "invitados", "cupo") están en `FAKE_SYNONYMS` de `services/whatsapp-broker/app/llm.py`; otra pregunta nueva puede dar "No tengo ese dato" sin que falle el bot real.
