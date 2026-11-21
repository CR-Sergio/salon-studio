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

- **Abrir.** `/ambientacion?cotizacion=<id>` → "Cita de venta en vivo", cámara "Cámara E2E · Mesas", pestaña "Mesas / Banquete" seleccionada.
- **Capas.** En "Capas de la zona" pulsa "Mantel Velvet Terracota", "Silla Crossback", "Centro de mesa Imperial" y "Ámbar Velas" → "Decoración seleccionada: +$…".
- **Render.** "Vista previa rápida" → "Listo en N s" y el deslizador "Comparar antes y después". "Generar render en alta calidad" → "alta calidad 2K/4K" y "Descargar 4K"; la sesión queda con 2 renders.
- **Guardar y adjuntar.** "Guardar combinación" → status "Combinación guardada…" (`GET /api/v1/crm/leads/<id>` → `ambiance_preferences.lighting_preset: "AMBER"`). "Adjuntar a cotización" → "Render adjuntado…" (`GET /api/v1/quotations/<id>/renders` → 1 render).
- **WhatsApp.** "Enviar por WhatsApp": aviso "Render enviado por WhatsApp a <lead>.". En A03 hay una burbuja de imagen con la leyenda y `sender: "AGENT"`.

## Gotchas

- La cotización que deja el guion C01 es del Salón Gran Imperial, que no tiene fotos listas ("Este recinto no tiene fotos listas en la zona"). Cambia el select "Recinto" (el combobox que muestra "Salón Gran Imperial") a "Jardín Principal" para ver "Cámara E2E · Mesas".
- Los nombres accesibles de los botones de la barra son su `title`: "Guarda la combinación en el lead (P-19)", "Adjunta el render a la cotización formal (SRS §2.4)" y "Manda el render como imagen…". Las capas se encuentran por el nombre del insumo ("Centro de mesa Imperial Alto"). Probado el 20/11/2026: "Listo en 1 s", "· alta calidad 2K/4K · LOCAL", `lighting_preset: "AMBER"`, 1 render adjunto y la última burbuja `image` / `AGENT`.

- Sin el contenedor `storage` la foto sembrada queda sin imagen; `verify.sh up` lo levanta.
- El render real (GPU) no se prueba aquí: `E2E_FAKE_RENDER=1`.
- ADMIN y SALES pueden usarla; exige el módulo AMBIENTACION_IA.
- Repetir la misma combinación sale de la caché ("Desde la caché, al instante"); más de 6 renders por minuto da 429.
- Cambiar de zona o de cámara borra el render actual. Si el render no pasó las verificaciones, "Adjuntar" abre un `window.confirm`.
- Fuera de la ventana de 24 h el envío por WhatsApp da 409 `WINDOW_CLOSED`.
