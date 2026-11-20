# Reglas de negocio (A07)

`/reglas` (BUSINESS_RULES, SRS §4) tiene 5 pestañas: Pagos y apartados, Cancelación, Descuentos y cupones, Aforo y extras, Impuestos y recargos.
- ADMIN edita. Al cambiar algo aparece la barra "Tienes cambios sin guardar", con "Descartar" y "Guardar cambios". Al guardar se recalculan los borradores de cotización.
- SALES ve todo deshabilitado, con "Solo el administrador las cambia.".

## Sub-features

- `rg-validar` los pagos deben sumar 100. El 2.º pago debe tener más días que la liquidación. Cancelación necesita un tramo desde 0 días.
- `rg-guardar` guardar y que el valor siga ahí al recargar.
- `rg-cupones` crear y activar/desactivar cupones. Se guardan en el momento, no con la barra.
- `rg-festivos` festivos de ley calculados por año, fechas propias del salón (una vez o cada año) y excluir festivos de ley.
- `rg-sales` vista de solo lectura para SALES.

## How to get to it (user POV)

- Menú lateral → "Reglas de Negocio".

## Driving it with the built-in browser

Preconditions: base recién sembrada, sesión de Mariana.

- **Validar.** En la región "Esquema de pagos", pon el primer "Porcentaje" en 20 → "Suma total: 90% de la cotización". "Guardar cambios" → alert "deben sumar 100%". "Descartar" quita la barra.
- **Guardar.** En la región "Vigencia de cotización", pon "Días de validez" en 15 → "Guardar cambios" → status "Reglas guardadas". Recarga: sigue en 15.
- **Cupón.** Pestaña "Descuentos y cupones", región "Cupones": "Código *" `PRUEBA<hora>`, "Descuento (%) *" 7, "+ Crear cupón" → la lista muestra el código y "7% OFF".
- **Festivos.** Pestaña "Impuestos y recargos", región "Días festivos":
  1. "Año siguiente" hasta 2029 → aparece "05/02/2029 Día de la Constitución".
  2. En "Nueva fecha del salón" pon 2029-02-14, marca "Repetir cada año" y pulsa "Agregar fecha".
  3. Desmarca "Aplicar Fin de año" y pulsa "Guardar cambios".
- **SALES.** Como Carlos, "Días de validez" está deshabilitado y no hay formulario de cupones.
- **Lado del dato.**
  - `GET /api/v1/business-rules` → `quote_validity_days: 15`, `custom_holidays: ["02-14"]`, `excluded_legal_holidays: ["FIN_DE_ANIO"]`.
  - `GET /api/v1/coupons` → el código en MAYÚSCULAS.
  - `GET /api/v1/business-rules/holidays?year=2031` → incluye el 14/02 con `source: "SALON"`.
  - `PUT /api/v1/business-rules` con el token de Carlos → 403.

## Gotchas

- "Repetir cada año" y "Agregar fecha" van en la misma fila. Con el navegador integrado, el clic por `ref` en "Agregar fecha" puede caer en la etiqueta y desmarcar la casilla: la fecha se guarda entonces como única (`"2029-02-14"` en `custom_holidays`, en lugar de `"02-14"`). Antes de "Guardar cambios", comprueba que la fila nueva diga "Fecha del salón · cada año" y no "Fecha del salón · una vez"; si no, haz clic en el botón por coordenada, tomada de una captura. Probado el 20/11/2026: así queda `"04-11"`, y `holidays?year=2031` lo devuelve con `source: "SALON"`.
- Los campos de cupón ("Código *", "Descuento (%) *") no tienen nombre accesible en el árbol: aparecen como `textbox` sin nombre justo antes de "+ Crear cupón" (haz `scroll_to` a ese botón para que aparezcan).

- Los errores de cupones (409 por código repetido) salen en el toast `role=status`, no en un alert.
- Las fechas propias solo existen en pantalla hasta "Guardar cambios". Las de "una vez" solo se ven en su año. El 29/02 se omite en años no bisiestos.
- "Horas extra" es de solo lectura: viene del catálogo.
- Los usos de un cupón no son un contador: se calculan contando las cotizaciones DRAFT, SENT o ACCEPTED que lo tienen.
