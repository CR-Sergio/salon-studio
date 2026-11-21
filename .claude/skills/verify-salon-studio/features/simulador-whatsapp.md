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

## Driving it with control-salon

Preconditions:

- `cs login mariana` y `cs goto /simulador-whatsapp` (crea el canal).
- Un teléfono nuevo por corrida (`814` + 7 dígitos), que aquí se llama `$TEL`.

- **Mensaje desde la página.** Hazlo una vez: es el camino del usuario.
  1. `cs fill --label "Teléfono del cliente" --value $TEL`.
  2. `cs fill --within "Teléfono simulado" --label Mensaje --value Hola`.
  3. `cs click --within "Teléfono simulado" --role button --name Enviar --exact`.
  4. `cs wait-text "Soy el asistente virtual" --timeout 20`. La lista "Conversación" muestra el texto y, en menos de 20 s, la respuesta.
- **RAG.** El resto del guion puede ir con `cs sim-send`, que escribe como el cliente por la misma API de la página.
  - `cs sim-send $TEL "Hola"` → `← BOT …Soy el asistente virtual…`. Solo si el teléfono es nuevo: el primer mensaje recibe el saludo.
  - `cs sim-send $TEL "¿Cuántas personas caben en el Salón Gran Imperial?"` → la respuesta contiene "Recinto: Salón Gran Imperial".
- **C01.** Con otro teléfono nuevo, `$TEL2`:
  1. `cs sim-send $TEL2 "Hola"`.
  2. `cs sim-send $TEL2 "Hola, queremos una boda de 250 personas el 20 de marzo 2027, presupuesto 400 mil"` → "¡Buenas noticias!" con una lista de tres filas: `[hold:<id Jardín> · Apartar Jardín Principal]`, `[hold:<id Salón> · Salón Gran Imperial]` y `[otra_fecha · Ver otra fecha]`. La fila del Salón lleva "Apartar" en la descripción porque el título no cabe en 24 caracteres; en pantalla sale "Apartar Salón Gran Imperial".
  3. `cs sim-send $TEL2 --reply-id hold:<id Salón> --reply-title "Salón Gran Imperial"` → "¡Listo! Te aparté Salón Gran Imperial … por 48 horas sin costo".
  4. `cs goto /simulador-whatsapp`, `cs fill --label "Teléfono del cliente" --value $TEL2` y `cs screenshot --path .verify-run/evidencia/simulador/c01.png`, para que la conversación se vea en pantalla.
- **Asesor.** Con otro teléfono, `$TEL3`:
  1. `cs sim-send $TEL3 "Hola"`.
  2. `cs sim-send $TEL3 "Quiero hablar con un asesor"` → "Te comunico con un asesor: te atiende una persona de Salón Studio… y te escribe en breve por aquí.".
  3. `cs sim-send $TEL3 "¿Sigues ahí?"` → "(sin respuesta del bot…)".
  4. `cs sim-read $TEL3` → `modo: HUMAN`. En la página, el panel dice "la atiende un asesor".
  - **Primer mensaje.** Con un teléfono nuevo, `$TEL4`, `cs sim-send $TEL4 "Quiero hablar con un asesor"` → "¡Hola! Te comunico con un asesor: te atiende una persona de …", sin el saludo comercial (no pide tipo de evento ni presupuesto), y `cs sim-read $TEL4` → `modo: HUMAN`.
- **Ajena.** `cs sim-send $TEL "¿Venden boletos de avión?"` → "No tengo ese dato" y la oferta de una persona.
- **Lado del dato.**
  - `cs api-get /crm/leads --expr "d => (d.items ?? d).find(l => JSON.stringify(l).includes('<7 últimos dígitos de TEL2>')).stage"` → `QUALIFIED`.
  - `cs goto /crm` y `cs snapshot --within Calificado` → el lead nuevo, como "Contacto simulado" (`sim-send` no manda nombre de perfil).
  - A04: `cs goto /calendario`, luego "Mes siguiente" hasta marzo 2027, muestra el apartado ([calendario.md](calendario.md)).

## Gotchas

- "somos 250 personas" y "presupuesto 400 mil" NO pasan a asesor (suite `services/whatsapp-broker/eval/rag_suite.json` → `asesor`).
- El LLM es falso (`E2E_FAKE_LLM`): sirve para el flujo, no para juzgar la redacción del bot.
- No uses el teléfono que trae el campo por defecto (`8112345678`): arrastra el estado de otras corridas.
- Con más de 3 opciones o títulos largos el bot manda una lista: el título de fila llega hasta 24 caracteres (límite de Meta) y lo que no cabe pasa a la descripción. `--reply-title` lleva el título tal como lo imprime `sim-send`, y el id sale de la misma salida.
- El lead pasa a QUALIFIED en cuanto tiene los 4 datos, no por el apartado.
- Todos los leads que crea `sim-send` se llaman "Contacto simulado": para abrir uno en A03 usa `cs goto /crm/<id>` con el id por teléfono, no `cs click --text`.
- La bandeja del simulador guarda completos los enlaces de B04 y del anfitrión (`cs open-link <tel> propuesta|anfitrion` los abre); el historial del lead en A03 guarda enmascarado el del anfitrión.
- La ventana de 24 h no se puede forzar desde el simulador: fuera de ella los envíos dan 409 `WINDOW_CLOSED`.
- `sim-send` espera hasta 90 s una respuesta nueva del bot (`--timeout s`). Si el teléfono lo atiende un asesor, imprime "(sin respuesta del bot…)".
- Desde el Sprint 10 el **primer** mensaje de un teléfono nuevo recibe el saludo comercial (pide tipo de evento, fecha, invitados y presupuesto), no la respuesta del RAG: manda la pregunta del salón en un segundo mensaje. Probado el 20/11/2026: "Aforo del Salón Gran Imperial" como segundo mensaje → "Recinto: Salón Gran Imperial…"; `GET …/conversation` dio `IN CONTACT` / `OUT BOT`.
- Los embeddings falsos solo acercan frases con palabras en común. Las de aforo ("cuántas", "personas", "caben", "capacidad", "invitados", "cupo") están en `FAKE_SYNONYMS` de `services/whatsapp-broker/app/llm.py`; otra pregunta nueva puede dar "No tengo ese dato" sin que falle el bot real.
