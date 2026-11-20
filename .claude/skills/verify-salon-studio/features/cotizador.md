# Cotizador (A06)

El vendedor arma la cotización con conceptos del catálogo y reglas, la envía (congela el desglose), registra la aceptación y el anticipo; el anticipo pasa el lead a WON y crea el acceso del anfitrión (P-43). Puede bajar el PDF o mandarlo por WhatsApp.

## Sub-features

- `a06-conceptos` región "Desglose de conceptos": "Agregar concepto del catálogo", "Agregar"; total en `data-testid="quotation-total"`.
- `a06-enviar` "Enviar propuesta al cliente" (DRAFT → SENT).
- `a06-aceptar` "Registrar aceptación del cliente" (SENT → ACCEPTED).
- `a06-anticipo` "Registrar anticipo" en "Esquema de pagos" → lead WON, evento y HOST creados.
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
- **Aceptar y anticipo.** "Registrar aceptación del cliente"; en "Esquema de pagos", "Registrar anticipo" por el monto del anticipo. `GET /api/v1/crm/leads/<lead>` → `stage: "WON"`.

## Gotchas

- Si el lead no tiene conversación abierta, "Enviar por WhatsApp" responde 409 (ventana o plantilla): escribe antes desde el simulador.
- El PDF necesita WeasyPrint: fuera de Docker en Windows responde 503 (las pruebas del PDF corren en el contenedor del core-api).
