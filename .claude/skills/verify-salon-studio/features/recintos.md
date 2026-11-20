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

## Driving it with the built-in browser

Preconditions: sesión de Mariana (el seed trae "Jardín Principal" y "Salón Gran Imperial").

- **Alta.**
  1. Pulsa "Registrar espacio". Llena "Nombre *" con `Terraza Prueba <hora>`, "Latitud" 25.6866, "Longitud" -100.3161, los aforos 180 y 250, "Superficie (m²)" 210, "Largo (m)" 15 y "Ancho (m)" 14. Pulsa "Guardar".
  2. La tarjeta muestra "25.6866, -100.3161", "210 m²", "15 m × 14 m" y "180 banq · 250 cóctel".
  3. Edita el aforo de banquete a 200 → "200 banq".
- **Negativo.** Con solo la latitud sale el alert "Latitud y longitud van juntas".
- **Fotos.**
  1. Sube `apps/web/e2e/fixtures/foto-chica.jpg` → alert "el lado corto debe medir al menos 1024 px".
  2. Elige la Zona "Pista y escenario" y sube `salon-vacio.jpg` → aparece una tarjeta con "Procesando…".
- **Quitar.** Acepta el `confirm()` nativo y pulsa "Quitar" en la foto que subiste. La foto desaparece.
- **Lado del dato.**
  - `GET /api/v1/locations` → `banquet_capacity: 200` y `lat` 25.6866.
  - `GET /api/v1/locations/{id}/photos` → la foto nueva con `status: "PROCESSING"`, y ya no aparece después de quitarla.

## Gotchas

- El navegador integrado no puede elegir archivos ni aceptar el `confirm()` de "Quitar". Para las fotos usa un script de Playwright suelto (no `playwright test`) contra 3011, con la región "Fotos base para ambientación con IA": `getByLabel("Foto").setInputFiles(...)`, "Subir foto", `getByLabel("Zona").selectOption("PISTA")`, "Nombre de la toma (opcional)" y `page.once("dialog", d => d.accept())` antes de "Quitar". Probado el 20/11/2026: la chica da "La foto es muy pequeña (800×600); el lado corto debe medir al menos 1024 px" y la buena muestra "Procesando… · Calculando profundidad y segmentando…".
- En el diálogo "Registrar espacio" los campos no tienen nombre accesible: en orden son Nombre, Dirección, Latitud, Longitud, aforo de banquete, aforo de cóctel, Superficie, Largo y Ancho.

- **No alcanzable en verify: llegar a "Lista" (READY).** El pre-proceso va a la cola real y verify.sh no levanta el ai-pipeline, así que una foto nueva se queda en "Procesando…". Lo mismo pasa con las pestañas "Profundidad" y "Máscaras", "Clases detectadas" y "Corregir clases" sobre una foto nueva. Para ver READY usa la foto sembrada "Cámara E2E · Mesas", en "Jardín Principal".
- FAILED ("Rehacer foto") requiere apagar redis. No lo hagas: rompe el resto de la instancia.
- No quites la foto sembrada: la usan los renders de [ambientacion.md](ambientacion.md).
- PhotoBank muestra el recinto activo de la barra superior, no el primero de la lista.
- Con SALES no aparecen "Registrar espacio", "Editar", "Quitar" ni "Corregir clases".
