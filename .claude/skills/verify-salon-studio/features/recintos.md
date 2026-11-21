# Recintos y fotos por zona

`/recintos` ("Recintos y zonas") muestra tarjetas con superficie, largo × ancho, "N banq · N cóctel" y coordenadas (link a OSM) o "Sin coordenadas". Solo ADMIN ve "Registrar espacio" y "Editar <nombre>". Los recintos no se archivan ni se borran.

Debajo está la región "Fotos base para ambientación con IA" (PhotoBank, con el módulo AMBIENTACION_IA). Ahí ADMIN y SALES suben fotos por zona (`area_type` MESAS/ENTRADA/PISTA, más JARDIN). Solo ADMIN ve "Quitar" y "Corregir clases".

## Sub-features

- `rec-alta` alta y edición con coordenadas, aforos y medidas. Latitud y longitud van juntas.
- `rec-fotos` subir una foto (`POST /api/v1/locations/{id}/photos`). La validación del lado corto exige 1024 px o más, y el límite de tamaño es 25 MB.
- `rec-estado` estados "Procesando…" / "Lista" / "Rehacer foto".
- `rec-quitar` "Quitar" archiva la foto si ya se usó en un render y la borra si no.

## How to get to it (user POV)

- Menú lateral → "Recintos". Si hay más de un recinto, el selector "Fotos del recinto" elige de cuál se ven las fotos.

## Driving it with control-salon

Preconditions: `cs login mariana` y `cs goto /recintos` (el seed trae "Jardín Principal" y "Salón Gran Imperial").

- **Alta.**
  1. `cs click --role button --name "Registrar espacio"`.
  2. Llena cada campo con `cs fill --css 'dialog input[name="<campo>"]' --value <valor>` (o por su etiqueta: "Nombre *", "Latitud", "Aforo de banquete (personas)"…):
     - `name` = `Terraza Prueba <hora>`;
     - `lat` = 25.6866 y `lng` = -100.3161;
     - `banquet_capacity` = 180 y `cocktail_capacity` = 250;
     - `area_m2` = 210, `length_m` = 15 y `width_m` = 14.
  3. `cs click --role button --name Guardar --exact`.
  4. `cs snapshot` → la tarjeta muestra "25.6866, -100.3161", "210 m²", "15 m × 14 m" y "180 banq · 250 cóctel".
  5. `cs click --role button --name "Editar Terraza Prueba <hora>"`, luego `cs fill --css 'dialog input[name="banquet_capacity"]' --value 200` y `Guardar`. Después `cs wait-text "200 banq"`.
- **Negativo.** En un alta nueva llena solo `name` y `lat`, y pulsa `Guardar` → `cs wait-text "Latitud y longitud van juntas"` (alert). Cierra con `cs click --role button --name Cancelar`.
- **Fotos.** Van en la región "Fotos base para ambientación con IA". Esa región toma su nombre de un heading, así que no uses `--within`: los campos se encuentran por su etiqueta.
  1. `cs upload --label Foto --exact --file apps/web/e2e/fixtures/foto-chica.jpg` y `cs click --role button --name "Subir foto"`.
  2. `cs wait-text "el lado corto debe medir al menos 1024 px"` (alert).
  3. `cs select --label Zona --value "Pista y escenario"` → `elegido: PISTA`.
  4. `cs fill --label "Nombre de la toma (opcional)" --value "Toma Prueba <hora>"` y `cs upload --label Foto --exact --file apps/web/e2e/fixtures/salon-vacio.jpg`.
  5. `cs click --role button --name "Subir foto"` y `cs wait-text "Procesando…"` → aparece la tarjeta.
- **Quitar.** En la tarjeta de la foto que subiste, `cs click --role button --name Quitar --exact --last` y luego `cs click --within "Quitar foto" --role button --name Quitar --exact`. Comprueba antes con `cs snapshot` que el último "Quitar" sea el de esa tarjeta, no el de la foto sembrada. Después la foto desaparece.
- **Lado del dato.**
  - `cs api-get /locations --expr "d => (d.items ?? d).find(l => l.name.includes('Terraza Prueba')).banquet_capacity"` → `200`. Con `.lat` en lugar de `.banquet_capacity` → `25.6866`.
  - `cs api-get /locations/<id>/photos --expr "d => (d.items ?? d).map(p => [p.label, p.status, p.area_type])"` → `["Toma Prueba <hora>","PROCESSING","PISTA"]`. Después de quitarla ya no aparece. El `<id>` es el del recinto de PhotoBank (Jardín Principal en el seed).

## Gotchas

- Con `upload` y el diálogo "Quitar foto" el flujo de fotos ya no necesita un script de Playwright suelto. Probado el 20/11/2026 con ese script: la chica da "La foto es muy pequeña (800×600); el lado corto debe medir al menos 1024 px" y la buena muestra "Procesando… · Calculando profundidad y segmentando…".
- En el diálogo "Registrar espacio" los campos tienen `name` y etiqueta: Nombre, Dirección, Latitud, Longitud, aforo de banquete, aforo de cóctel, Superficie, Largo y Ancho.
- "Cancelar" en el diálogo "Quitar foto" deja la foto.
- **No alcanzable en verify: llegar a "Lista" (READY).** El pre-proceso va a la cola real y verify.sh no levanta el ai-pipeline, así que una foto nueva se queda en "Procesando…". Lo mismo pasa con las pestañas "Profundidad" y "Máscaras", "Clases detectadas" y "Corregir clases" sobre una foto nueva. Para ver READY usa la foto sembrada "Cámara E2E · Mesas", que está en cada recinto.
- FAILED ("Rehacer foto") requiere apagar redis. No lo hagas: rompe el resto de la instancia.
- No quites la foto sembrada: la usan los renders de [ambientacion.md](ambientacion.md).
- PhotoBank muestra el recinto activo de la barra superior, no el primero de la lista. Cámbialo con `cs select --label "Recinto activo" --value "<recinto>"`. Un salón sin recintos no muestra la región.
- Con SALES no aparecen "Registrar espacio", "Editar", "Quitar" ni "Corregir clases".
