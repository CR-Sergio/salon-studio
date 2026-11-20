# Cotizador (A06)

El vendedor arma la cotización con conceptos del catálogo y reglas, la envía (congela el desglose), registra la aceptación y el anticipo; el anticipo pasa el lead a WON y crea el acceso del anfitrión (P-43). Puede bajar el PDF o mandarlo por WhatsApp.

## Sub-features

- `a06-conceptos` región "Desglose de conceptos": "Agregar concepto del catálogo", "Agregar"; total en `data-testid="quotation-total"`.
- `a06-enviar` "Enviar propuesta al cliente" (DRAFT → SENT).
- `a06-aceptar` "Registrar aceptación del cliente" (SENT → ACCEPTED).
- `a06-anticipo` en "Esquema de pagos", el formulario "Registrar pago" (Anticipo / 2.º pago / Liquidación, monto, fecha, método) y el botón "Registrar". El pago que cubre el anticipo pasa el lead a WON, crea el evento y el HOST.
- `a06-cupon` "Código de cupón" → "Aplicar" / "Quitar cupón"; uno inválido da "Cupón no válido". El bloque "Reglas aplicadas" explica los recargos y descuentos.
- `a06-lista` `/cotizador`: tabla con folio, cliente, fecha, estado, vigencia y total; "Nueva cotización para" + "Crear".
- `a06-apartar` "Apartar fecha sin anticipo" (48 h) desde una cotización con fecha y recinto.
- `a06-whatsapp` "Enviar por WhatsApp" (solo SENT/ACCEPTED): PDF como documento con el enlace de B04.

## How to get to it (user POV)

- A03 → "+ Nueva cotización", o `/cotizador` → enlace `COT-xxxx`.

## Driving it with the built-in browser

Preconditions:

- Sesión de Mariana; el seed trae `COT-0001`.

- **Abrir.** `navigate /cotizador`, clic en `COT-0001`. Encabezado "Cotización COT-0001".
- **Concepto.** "Agregar concepto del catálogo", elegir, "Agregar". El total cambia.
- **Enviar.** "Enviar propuesta al cliente". Estado "Enviada".
- **WhatsApp.** "Enviar por WhatsApp": aviso "Cotización enviada por WhatsApp.". En A03 del lead aparece la burbuja del documento con el enlace.
- **Cupón.** En `COT-0001` (DRAFT, de Camila Herrera, "$478,685.60 MXN"), "Código de cupón" = `boda-otono26` → "Aplicar" → "$447,354.00 MXN"; "Quitar cupón" lo devuelve.
- **Aceptar y anticipo.** "Registrar aceptación del cliente" → "Aceptada. Registra el anticipo…". En el formulario "Registrar pago" el monto ya trae el anticipo; pulsa "Registrar" → "Evento confirmado: la fecha quedó bloqueada".
- **Lado del dato.** `GET /api/v1/crm/leads/<lead>` → `stage: "WON"`; `GET /api/v1/quotations/<id>` → `status: "ACCEPTED"`, `event_id` no nulo y `paid_total` igual al anticipo.

## Gotchas

- No existe un botón "Registrar anticipo": es el título del formulario "Registrar pago"; el botón es "Registrar".
- Si el lead no escribió en las últimas 24 h, "Enviar por WhatsApp" muestra "Pasaron más de 24 h desde el último mensaje del cliente…" (409): escribe antes desde el simulador con su teléfono. En DRAFT dice "Primero envía la propuesta…".
- El nombre accesible de "Enviar propuesta al cliente" es su `title`: búscalo con `find "Congela los precios"` (probado el 20/11/2026).
- El nombre accesible del botón de WhatsApp es su `title` ("Manda el PDF como documento con el enlace para aceptarla en línea (B04)").
- "Enviar propuesta" falla sin conceptos ("Agrega al menos un concepto…") o sin fecha y recinto ("Define la fecha del evento y el recinto…"). "Descargar PDF" está deshabilitado sin conceptos.
- Fecha e invitados se guardan al perder el foco. Un pago con fecha futura o mayor al saldo da 422.
- La receta modifica las cotizaciones del seed: el siguiente `up` las restaura.
- El PDF necesita WeasyPrint: fuera de Docker en Windows responde 503 (las pruebas del PDF corren en el contenedor del core-api).
