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

## Driving it with control-salon

Preconditions:

- `cs login mariana`; el seed trae `COT-0001`.
- `QID=$(cs api-get /quotations --expr "d => (d.items ?? d).find(q => JSON.stringify(q).includes('COT-0001')).id")`, y `LID` de la misma forma con `.lead_id`.

- **Abrir.** `cs goto /cotizador` y `cs click --role link --name COT-0001`. Luego `cs wait-text "Cotización COT-0001"`.
- **Cupón.** En `COT-0001` (DRAFT, de Camila Herrera, "$478,685.60 MXN"):
  1. `cs fill --label "Código de cupón" --value boda-otono26` y `cs click --role button --name Aplicar --exact`.
  2. `cs wait-text '$447,354.00 MXN'`.
  3. `cs click --role button --name "Quitar cupón"` y `cs wait-text '$478,685.60 MXN'`.
  4. Inválido: `cs fill --label "Código de cupón" --value NOEXISTE`, luego `Aplicar` y `cs wait-text "Cupón no válido"`.
- **Concepto.**
  1. `cs click --within "Desglose de conceptos" --text "Agregar concepto del catálogo"`.
  2. `cs select --within "Desglose de conceptos" --label "Insumo del catálogo" --value "<texto de la opción>"`. La opción lleva precio y unidad ("Servilleta de tela con aro metálico · $18.00 MXN pzas"): cópiala de `cs snapshot --within "Desglose de conceptos"`. Al elegirlo, la cantidad sugerida se llena sola.
  3. `cs click --within "Desglose de conceptos" --role button --name Agregar --exact`.
  4. `cs snapshot --within "Resumen de cotización"` → el total (`data-testid="quotation-total"`) cambió.
- **Enviar.** `cs click --role button --name "Enviar propuesta al cliente"` y `cs wait-text Enviada`.
- **WhatsApp.** Abre la ventana de 24 h escribiendo desde el teléfono del lead sin el `+52` (Camila: `cs sim-send 8182490007 "Hola"`). Luego `cs click --role button --name "Enviar por WhatsApp"` y `cs wait-text "Cotización enviada por WhatsApp."`. En A03 del lead aparece la burbuja del documento con el enlace: `cs goto /crm/$LID` y `cs snapshot --within "Conversación de WhatsApp"`, donde el enlace sale como `/propuesta/•••`.
- **Aceptar y anticipo.** Si el guion C01 ya apartó el 20/03/2027 en Salón Gran Imperial, el anticipo de `COT-0001` no pasa ("La fecha está apartada para otro prospecto"): corre esta receta antes de C01 o libera la fecha en [calendario.md](calendario.md). Si B04 ya aceptó la cotización, salta al paso 2.
  1. `cs click --role button --name "Registrar aceptación del cliente"` y `cs wait-text "Aceptada. Registra el anticipo"`.
  2. En el formulario "Registrar pago" el monto ya trae el anticipo: `cs click --within "Registrar pago" --role button --name Registrar --exact`.
  3. `cs wait-text "Evento confirmado: la fecha quedó bloqueada"`.
- **Lado del dato.**
  - `cs api-get /crm/leads/$LID --expr "d => d.stage"` → `WON`.
  - `cs api-get /quotations/$QID --expr "d => ({status: d.status, event_id: d.event_id, paid_total: d.paid_total})"` → `ACCEPTED`, `event_id` no nulo y `paid_total` igual al anticipo.

## Gotchas

- No existe un botón "Registrar anticipo": es el título del formulario "Registrar pago" (`aria-label="Registrar pago"`); el botón es "Registrar".
- Si el lead no escribió en las últimas 24 h, "Enviar por WhatsApp" muestra "Pasaron más de 24 h desde el último mensaje del cliente…" (409): escribe antes con `cs sim-send <tel del lead> "Hola"`. El teléfono sale en `cs api-get /crm/leads/$LID`. En DRAFT dice "Primero envía la propuesta…".
- Los botones se encuentran por su texto ("Enviar propuesta al cliente", "Enviar por WhatsApp"); el `title` solo explica qué hacen. La regla `local/button-name` de ESLint (apps/web) falla si un botón queda sin texto ni `aria-label`.
- "Enviar propuesta" falla sin conceptos ("Agrega al menos un concepto…") o sin fecha y recinto ("Define la fecha del evento y el recinto…"). "Descargar PDF" está deshabilitado sin conceptos.
- Fecha e invitados se guardan al perder el foco: después de `cs fill --label "Fecha del evento"` o `--label Invitados`, manda `cs press Tab` para Invitados; en "Fecha del evento" Tab solo salta entre día, mes y año en Chromium, así que haz clic fuera (`cs click --role heading --name "Desglose de conceptos"`). El "Recinto" de la cotización se elige con `cs select --label Recinto --value "<recinto>"`. Un pago con fecha futura o mayor al saldo da 422.
- La receta modifica las cotizaciones del seed: el siguiente `up` las restaura.
- El PDF necesita WeasyPrint: fuera de Docker en Windows responde 503 (las pruebas del PDF corren en el contenedor del core-api).
