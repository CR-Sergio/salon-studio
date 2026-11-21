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

## Driving it with control-salon

Preconditions: base recién sembrada, `cs login mariana` y `cs goto /reglas`.

- **Validar.**
  1. `cs fill --within "Esquema de pagos" --label Porcentaje --value 20`. Es el primer "Porcentaje".
  2. `cs wait-text "Suma total: 90% de la cotización"`.
  3. `cs click --role button --name "Guardar cambios"` y `cs wait-text "deben sumar 100%"` (alert).
  4. `cs click --role button --name Descartar` y `cs snapshot` → ya no está "Tienes cambios sin guardar".
- **Guardar.**
  1. `cs fill --within "Vigencia de cotización" --label "Días de validez" --value 15`.
  2. `cs click --role button --name "Guardar cambios"` y `cs wait-text "Reglas guardadas"`.
  3. `cs goto /reglas` y `cs snapshot --within "Vigencia de cotización"` → sigue en 15.
- **Cupón.**
  1. `cs click --role tab --name "Descuentos y cupones"`.
  2. `cs fill --within Cupones --label "Código *" --value PRUEBA<hora>`.
  3. `cs fill --within Cupones --label "Descuento (%) *" --value 7`.
  4. `cs click --within Cupones --role button --name "+ Crear cupón"` y `cs snapshot --within Cupones` → el código y "7% OFF".
- **Festivos.**
  1. `cs click --role tab --name "Impuestos y recargos"`.
  2. Repite `cs click --within "Días festivos" --role button --name "Año siguiente"` hasta 2029. Luego `cs wait-text "Día de la Constitución"` y comprueba "05/02/2029" en `cs snapshot --within "Días festivos"`.
  3. `cs fill --within "Días festivos" --label "Nueva fecha del salón" --value 2029-02-14`.
  4. `cs check --within "Días festivos" --label "Repetir cada año"`.
  5. `cs click --within "Días festivos" --role button --name "Agregar fecha"`.
  6. `cs snapshot --within "Días festivos"` → la fila nueva dice "Fecha del salón · cada año", no "· una vez".
  7. `cs click --within "Días festivos" --label "Aplicar Fin de año"`, que la desmarca, y `cs click --role button --name "Guardar cambios"`.
- **SALES.** `cs login carlos` y `cs goto /reglas`. `cs snapshot` → `spinbutton "Días de validez días"` sale `[disabled]`, se lee "Solo el administrador las cambia." y en "Descuentos y cupones" no está "+ Crear cupón".
- **Lado del dato.**
  - `cs api-get /business-rules --expr "d => ({v: d.quote_validity_days, c: d.custom_holidays, x: d.excluded_legal_holidays})"` → `15`, `["02-14"]` y `["FIN_DE_ANIO"]`.
  - `cs api-get /coupons --expr "d => (d.items ?? d).map(c => c.code)"` → el código en MAYÚSCULAS.
  - `cs api-get "/business-rules/holidays?year=2031" --expr "d => (d.items ?? d).filter(h => h.source === 'SALON')"` → incluye el 14/02.
  - `cs api-post /business-rules --method PUT --as carlos --json '{}'` → `403 …`.

## Gotchas

- "Repetir cada año" y "Agregar fecha" van en la misma fila. Con el navegador integrado, el clic en "Agregar fecha" a veces caía en la etiqueta y desmarcaba la casilla. Entonces la fecha se guardaba como única (`"2029-02-14"` en `custom_holidays`, no `"02-14"`). Por eso el paso 6 revisa la fila antes de "Guardar cambios". Probado el 20/11/2026: con la casilla bien quedó `"04-11"`, y `holidays?year=2031` lo devolvió con `source: "SALON"`.
- Los errores de cupones (409 por código repetido) salen en el toast `role=status`, no en un alert.
- Las fechas propias solo existen en pantalla hasta "Guardar cambios". Las de "una vez" solo se ven en su año. El 29/02 se omite en años no bisiestos.
- "Horas extra" es de solo lectura: viene del catálogo.
- Los usos de un cupón no son un contador: se calculan contando las cotizaciones DRAFT, SENT o ACCEPTED que lo tienen.
