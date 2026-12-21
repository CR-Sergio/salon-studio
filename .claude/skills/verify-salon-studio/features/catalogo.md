# Catálogo de decoración (A08)

`/catalogo` (h1 "Catálogo de decoración") lista los insumos de DECORATION_CATALOG del salón, sin los archivados. Tiene la insignia "N insumos activos", un buscador (nombre o SKU), chips de categoría "<Categoría> (n)" y la vista Galería/Tabla. Al hacer clic en un insumo se abre el panel "Detalle del insumo". ADMIN y SALES leen. Solo ADMIN ve "Nuevo insumo" y "Editar insumo" y puede usar el switch "Disponible en cotizador".

## Sub-features

- `cat-alta` "Nuevo insumo" → diálogo → "Guardar". Un SKU repetido da "Ya existe un insumo con ese SKU".
- `cat-switch` "Disponible en cotizador: <nombre>" activa o desactiva el insumo para el cotizador.
- `cat-editar` "Editar insumo", cambiar precio y "Guardar".
- `cat-archivar` "Editar insumo" → "Archivar" → diálogo "Archivar insumo". Es un borrado lógico (`archived_at`).
- `cat-filtros` buscador, chips de categoría y vista Tabla.

## How to get to it (user POV)

- Menú lateral → "Catálogo de Decoración".

## Driving it with control-salon

Preconditions: `cs login mariana` y `cs goto /catalogo`.

- **Alta.**
  1. `cs click --role button --name "Nuevo insumo"`.
  2. `cs fill --label "Nombre *" --value "Copa Prueba <hora>"`.
  3. `cs select --label "Categoría *" --value "Vajilla y cristalería"` → `elegido: VAJILLA_CRISTALERIA`.
  4. `cs fill --label "SKU *" --value E2E-<hora>` y `cs fill --label "Precio unitario (MXN) *" --value 38.50`.
  5. `cs select --label "Unidad de cobro *" --value "por pieza"` → `elegido: POR_PIEZA`.
  6. `cs click --role button --name Guardar --exact` y luego `cs snapshot` → el panel muestra el nombre y "$38.50 MXN".
- **Duplicado.** Repite el alta con el mismo SKU → `cs wait-text "Ya existe un insumo con ese SKU"` y `cs click --role button --name Cancelar`.
- **Switch.** `cs click --role switch --name "Disponible en cotizador: Copa Prueba <hora>"` y `cs snapshot` → el switch sale sin `[checked]` y el panel dice "No disponible en cotizador".
- **Editar.** `cs click --role button --name "Editar insumo"`, luego `cs fill --label "Precio unitario (MXN) *" --value 45` y `cs click --role button --name Guardar --exact`. Después `cs wait-text '$45.00 MXN'`.
- **Tabla.** `cs click --role button --name "Vajilla y cristalería"`. Sin `--exact` busca por prefijo, así no importa el conteo. Luego `cs click --role button --name Tabla --exact` y `cs wait-text E2E-<hora>` → aparece la fila con el SKU.
- **Archivar.**
  1. Con el panel del insumo abierto (si no, `cs click --role button --name "Ver detalle de Copa Prueba <hora>"`), `cs click --role button --name "Editar insumo"`.
  2. `cs click --role button --name Archivar --exact` y luego `cs click --within "Archivar insumo" --role button --name Archivar --exact`.
  3. `cs fill --label "Buscar insumo" --value E2E-<hora>` y `cs snapshot` → el insumo ya no está.
- **SALES.** `cs login carlos` y `cs goto /catalogo`. Luego `cs wait-text "Silla Crossback roble envejecido"`. `cs snapshot` → no existe "Nuevo insumo" y el switch sale `[disabled]`.
- **Lado del dato.**
  - Antes de archivar: `cs api-get "/catalog/items?q=E2E-<hora>" --expr "d => (d.items ?? d).map(i => [i.id, i.unit_price, i.available_in_quoter])"` → `"45.00"` y `false`. Después de archivar, el mismo GET da `[]`.
  - `cs api-get /catalog/items/<id> --expr "d => d.archived_at"` → una fecha (200).
  - `cs api-post /catalog/items --as carlos --json '{}'` → `403 …`.

## Gotchas

- "Archivar" abre el diálogo "Archivar insumo": "Cancelar" no archiva.
- Los campos del diálogo "Nuevo insumo" se encuentran por su etiqueta: "Nombre *", "Categoría *", "SKU *", "Precio unitario (MXN) *" y "Unidad de cobro *". Las opciones de unidad van en minúsculas ("por pieza").
- La pantalla muestra el precio con centavos (38.50 → "$38.50 MXN"), igual que la API.
- El chip lleva el conteo en el nombre: búscalo por prefijo (sin `--exact`).
- Si el switch falla, la vista vuelve sola al estado anterior y solo avisa con un toast `role=status`.
- Alta y cambio de textura encolan un embedding para la IA. Sin pipeline, el insumo se guarda igual.
- No reutilices el SKU del seed `INS-SIL-042`.
