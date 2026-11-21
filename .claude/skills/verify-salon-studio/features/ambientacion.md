# Ambientación IA (A05)

El vendedor elige recinto, cámara e insumos, genera un render (falso en esta instancia, ~1 s), lo adjunta a una cotización en borrador o lo manda por WhatsApp al lead con la leyenda "Representación ilustrativa generada con IA".

## Sub-features

- `a05-render` render con la foto sembrada "Cámara E2E · Mesas".
- `a05-adjuntar` "Adjuntar a cotización" (solo DRAFT).
- `a05-whatsapp` "Enviar por WhatsApp" (render listo y lead conocido por la cotización).

## How to get to it (user POV)

- Menú → "Ambientación IA", o A06 en borrador → "Ambientación IA" (`/ambientacion?cotizacion=<id>`).

## Driving it with control-salon

Preconditions:

- `cs login mariana`. Una cotización en borrador (`$QID`) de un lead (`$LID`) que ya escribió con `cs sim-send` (ventana de 24 h abierta).

- **Abrir.** `cs goto "/ambientacion?cotizacion=$QID"` y luego `cs snapshot` → "Cita de venta en vivo · <recinto>", `combobox "Cámara"` con "Cámara E2E · Mesas" `[selected]` y la pestaña "Mesas / Banquete" seleccionada. Si el recinto no tiene fotos listas, `cs select --within "Zona y cámara" --label Recinto --value "Jardín Principal"`.
- **Capas.** `cs click --within "Capas de la zona Mesas y banquete" --text "<insumo>"` con "Mantel Velvet Terracota", "Silla Crossback", "Centro de mesa Imperial" y "Ámbar Velas". Luego `cs wait-text "Decoración seleccionada"` → "+$…".
- **Render.**
  1. `cs click --role button --name "Vista previa rápida"` y `cs wait-text "Listo en"`. El snapshot muestra el deslizador "Comparar antes y después".
  2. `cs click --role button --name "Generar render en alta calidad"`, luego `cs wait-text "alta calidad 2K/4K"` y `cs wait-text "Descargar 4K"`. La sesión queda con 2 renders.
  3. `cs screenshot --path .verify-run/evidencia/ambientacion/render.png`.
- **Guardar y adjuntar.**
  1. `cs click --title "Guarda la combinación en el lead (P-19)"` y `cs wait-text "Combinación guardada"`.
  2. `cs api-get /crm/leads/$LID --expr "d => d.ambiance_preferences.lighting_preset"` → `AMBER`.
  3. `cs click --title "Adjunta el render a la cotización formal (SRS §2.4)" --accept-dialog` y `cs wait-text "Render adjuntado"`. La bandera acepta el `confirm()` que sale cuando el render no pasó las verificaciones.
  4. `cs api-get /quotations/$QID/renders --expr "d => (d.items ?? d).length"` → `1`.
- **WhatsApp.**
  1. `cs click --title "Manda el render como imagen"`. `--title` busca por subcadena, así que basta el principio del título.
  2. `cs wait-text "Render enviado por WhatsApp a"`.
  3. `cs api-get /whatsapp/leads/$LID/conversation --expr "d => d.messages.at(-1)"` → un mensaje `image` con la leyenda y `sender: "AGENT"`. En A03 se ve como burbuja de imagen.

## Gotchas

- La cotización que deja el guion C01 (DRAFT, lead con la ventana abierta) es del Salón Gran Imperial, que no tiene fotos listas ("Este recinto no tiene fotos listas en la zona"). Cambia el select "Recinto" de la región "Zona y cámara" a "Jardín Principal" (paso Abrir) para ver "Cámara E2E · Mesas". `cs wait-text` no sirve para el nombre de la cámara: es una `<option>`; léelo en `cs snapshot`.
- Los nombres accesibles de los botones de la barra son su `title`: "Guarda la combinación en el lead (P-19)", "Adjunta el render a la cotización formal (SRS §2.4)" y "Manda el render como imagen…". Las capas se encuentran por el nombre del insumo ("Centro de mesa Imperial Alto"). Probado el 20/11/2026 con el navegador integrado: "Listo en 1 s", "· alta calidad 2K/4K · LOCAL", `lighting_preset: "AMBER"`, 1 render adjunto y la última burbuja `image` / `AGENT`.
- Sin el contenedor `storage` la foto sembrada queda sin imagen; `verify.sh up` lo levanta.
- El render real (GPU) no se prueba aquí: `E2E_FAKE_RENDER=1`.
- ADMIN y SALES pueden usarla; exige el módulo AMBIENTACION_IA (`cs module AMBIENTACION_IA off` muestra el candado; vuelve a `on` al terminar).
- Repetir la misma combinación sale de la caché ("Desde la caché, al instante"); más de 6 renders por minuto da 429.
- Cambiar de zona o de cámara borra el render actual. Si el render no pasó las verificaciones, "Adjuntar" abre un `window.confirm`: agrega `--accept-dialog` a ese clic.
- Fuera de la ventana de 24 h el envío por WhatsApp da 409 `WINDOW_CLOSED`.
