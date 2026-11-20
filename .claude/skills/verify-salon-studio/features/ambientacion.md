# Ambientación IA (A05)

El vendedor elige recinto, cámara e insumos, genera un render (falso en esta instancia, ~1 s), lo adjunta a una cotización en borrador o lo manda por WhatsApp al lead con la leyenda "Representación ilustrativa generada con IA".

## Sub-features

- `a05-render` render con la foto sembrada "Cámara E2E · Mesas".
- `a05-adjuntar` "Adjuntar a cotización" (solo DRAFT).
- `a05-whatsapp` "Enviar por WhatsApp" (render listo y lead conocido por la cotización).

## How to get to it (user POV)

- Menú → "Ambientación IA", o A06 en borrador → "Ambientación IA" (`/ambientacion?cotizacion=<id>`).

## Driving it with the built-in browser

Preconditions:

- Sesión de Mariana; cotización en borrador de un lead que ya escribió por el simulador (ventana de 24 h abierta).

- **Render.** Elige insumos y genera; aparece la imagen.
- **WhatsApp.** "Enviar por WhatsApp": aviso "Render enviado por WhatsApp a <lead>.". En A03 hay una burbuja de imagen con la leyenda y `sender: "AGENT"`.

## Gotchas

- Sin el contenedor `storage` la foto sembrada queda sin imagen; `verify.sh up` lo levanta.
- El render real (GPU) no se prueba aquí: `E2E_FAKE_RENDER=1`.
