# Simulador de WhatsApp

Un teléfono simulado manda mensajes por el mismo webhook firmado que Meta y el bot comercial contesta (política + RAG; LLM falso en esta instancia). Guion C01/C01b: boda de 250 personas el 20/03/2027 con presupuesto de 400 mil termina con apartado de 48 h y el lead en QUALIFIED.

## Sub-features

- `sim-rag` pregunta del salón → respuesta con datos del tenant.
- `sim-ajena` pregunta ajena → "No tengo ese dato" y oferta de persona.
- `sim-c01` guion C01/C01b con botones (apartar / otra fecha).
- `sim-asesor` "quiero hablar con un asesor" → pasa a humano y el bot calla.

## How to get to it (user POV)

- Menú lateral → "Simulador WhatsApp" (`/simulador-whatsapp`). El enlace siempre aparece; sin `WHATSAPP_SIMULATOR=1` la página solo muestra un aviso (verify.sh lo enciende).
- Abrir la página crea el canal SIMULADOR del salón. Antes de eso, los envíos por WhatsApp fallan con `NO_CHANNEL`: la receta del anfitrión de [propuesta-b04.md](propuesta-b04.md) depende de ese orden.

## Driving it with the built-in browser

Preconditions:

- Sesión de Mariana. Teléfono nuevo por corrida en "Teléfono del cliente" (p. ej. `81 4` + 7 dígitos).

- **Mensaje.** En la región "Teléfono simulado", llena el cuadro "Mensaje" y clic "Enviar". La lista "Conversación" muestra el texto y, en menos de 20 s, la respuesta.
- **RAG.** Primer mensaje "Hola" → saludo ("Soy el asistente virtual…"); luego "¿Cuántas personas caben en el Salón Gran Imperial?" → contiene "Recinto: Salón Gran Imperial".
- **C01.** "Hola, queremos una boda de 250 personas el 20 de marzo 2027, presupuesto 400 mil" → "¡Buenas noticias!" con los botones "Apartar Jardín Princ", "Apartar Salón Gran I" y "Ver otra fecha"; clic en "Apartar Salón Gran I" → "¡Listo! Te aparté Salón Gran Imperial … por 48 horas sin costo".
- **Asesor.** Con otro teléfono, manda primero "Hola" y luego "Quiero hablar con un asesor" → "Te comunico con un asesor del salón; te escribe en breve por aquí." Si "Quiero hablar con un asesor" es el **primer** mensaje del teléfono, el modo sí pasa a HUMAN pero la respuesta es el saludo comercial y el aviso al cliente nunca sale (visto el 20/11/2026; es un hueco del producto, no lo tomes como paso del guion); el panel pasa a "la atiende un asesor" y el siguiente mensaje no recibe respuesta (`mode: "HUMAN"` en `GET /api/v1/whatsapp/simulator/messages?phone=…`).
- **Lado del dato.** Kanban `/crm`: lead nuevo en QUALIFIED; A04 `/calendario` en marzo 2027 muestra el apartado.

## Gotchas

- "somos 250 personas" y "presupuesto 400 mil" NO pasan a asesor (suite `services/whatsapp-broker/eval/rag_suite.json` → `asesor`).
- El LLM es falso (`E2E_FAKE_LLM`): sirve para el flujo, no para juzgar la redacción del bot.
- No uses el teléfono que trae el campo por defecto (`8112345678`): arrastra el estado de otras corridas.
- Los botones se cortan a 20 caracteres (límite de Meta): "Apartar Salón Gran I".
- El lead pasa a QUALIFIED en cuanto tiene los 4 datos, no por el apartado.
- Con el simulador los enlaces del anfitrión se guardan enmascarados (`/anfitrion/acceso/•••`); los de B04 no.
- La ventana de 24 h no se puede forzar desde el simulador: fuera de ella los envíos dan 409 `WINDOW_CLOSED`.
- Desde el Sprint 10 el **primer** mensaje de un teléfono nuevo recibe el saludo comercial (pide tipo de evento, fecha, invitados y presupuesto), no la respuesta del RAG: manda la pregunta del salón en un segundo mensaje. Probado el 20/11/2026: "Aforo del Salón Gran Imperial" como segundo mensaje → "Recinto: Salón Gran Imperial…"; `GET …/conversation` dio `IN CONTACT` / `OUT BOT`.
- Los embeddings falsos solo acercan frases con palabras en común. Las de aforo ("cuántas", "personas", "caben", "capacidad", "invitados", "cupo") están en `FAKE_SYNONYMS` de `services/whatsapp-broker/app/llm.py`; otra pregunta nueva puede dar "No tengo ese dato" sin que falle el bot real.
