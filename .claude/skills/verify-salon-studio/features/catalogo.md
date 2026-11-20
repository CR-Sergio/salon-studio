# Catálogo de decoración (A08)

`/catalogo` (h1 "Catálogo de decoración") lista los insumos de DECORATION_CATALOG del salón, sin los archivados. Tiene la insignia "N insumos activos", un buscador (nombre o SKU), chips de categoría "<Categoría> (n)" y la vista Galería/Tabla. Al hacer clic en un insumo se abre el panel "Detalle del insumo". ADMIN y SALES leen. Solo ADMIN ve "Nuevo insumo" y "Editar insumo" y puede usar el switch "Disponible en cotizador".

## Sub-features

- `cat-alta` "Nuevo insumo" → diálogo → "Guardar". Un SKU repetido da "Ya existe un insumo con ese SKU".
- `cat-switch` "Disponible en cotizador: <nombre>" activa o desactiva el insumo para el cotizador.
- `cat-editar` "Editar insumo", cambiar precio y "Guardar".
- `cat-archivar` "Editar insumo" → "Archivar" (confirm nativo). Es un borrado lógico (`archived_at`).
- `cat-filtros` buscador, chips de categoría y vista Tabla.

## How to get to it (user POV)

- Menú lateral → "Catálogo de Decoración".

## Driving it with the built-in browser

Preconditions: sesión de Mariana.

- **Alta.** "Nuevo insumo": "Nombre *" `Copa Prueba <hora>`, "Categoría *" Vajilla y cristalería, "SKU *" `E2E-<hora>`, "Precio unitario (MXN) *" 38.50, "Unidad de cobro *" Por pieza → "Guardar". El panel muestra el nombre y "$39 MXN".
- **Duplicado.** Repite el alta con el mismo SKU → alert "Ya existe un insumo con ese SKU" → "Cancelar".
- **Switch.** "Disponible en cotizador: <nombre>" → `aria-checked=false` y el panel dice "No disponible en cotizador".
- **Editar.** "Editar insumo", precio 45 → "$45 MXN".
- **Tabla.** Chip que empieza con "Vajilla y cristalería" y luego "Tabla" → aparece la fila con el SKU.
- **Archivar.** "Editar insumo" → acepta el diálogo → "Archivar" → el insumo desaparece.
- **SALES.** Como Carlos se ve "Silla Crossback roble envejecido", no existe "Nuevo insumo" y el switch está deshabilitado.
- **Lado del dato.**
  - `GET /api/v1/catalog/items?q=E2E-<hora>` → `unit_price: "45.00"` y `available_in_quoter: false`. Después de archivar → `[]`.
  - `GET /api/v1/catalog/items/<id>` → 200 con `archived_at`.
  - `POST /api/v1/catalog/items` con el token de Carlos → 403.

## Gotchas

- El navegador integrado no acepta el `confirm()` nativo: "Archivar" no hace nada. Simula el "Aceptar" del usuario con `javascript_tool` → `window.confirm=()=>true` y pulsa "Archivar" otra vez (probado el 20/11/2026). En Playwright usa `page.once('dialog', d => d.accept())`.
- Los campos del diálogo "Nuevo insumo" no tienen nombre accesible: en orden son `textbox` (Nombre), combobox "Elige una categoría", `textbox` (SKU), `textbox type=number` (precio), combobox "Elige una unidad". Las opciones de unidad van en minúsculas ("por pieza").

- La pantalla redondea el precio (38.50 → "$39 MXN"): el valor exacto se lee por API.
- El chip lleva el conteo en el nombre: búscalo por prefijo o regex.
- Si el switch falla, la vista vuelve sola al estado anterior y solo avisa con un toast `role=status`.
- Alta y cambio de textura encolan un embedding para la IA. Sin pipeline, el insumo se guarda igual.
- No reutilices el SKU del seed `INS-SIL-042`.
