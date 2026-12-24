# Cierre del evento (A10)

ADMIN y SALES cierran desde el día del evento. El HOST no ve la pantalla (403).

## Driving it with control-salon

Preconditions: `cs login mariana`. El seed no trae un evento de hoy, así que se crea uno por el camino comercial (por API; la pantalla es [cotizador.md](cotizador.md)):

```bash
TODAY=$(TZ=America/Mexico_City date +%F)
LID=$(cs api-get /crm/leads --as mariana --expr "d => (d.items ?? d).find(l => l.first_name === 'Camila Herrera').id")
LOC=$(cs api-get /locations --as mariana --expr "d => d[0].id")
IT=$(cs api-get /catalog/items --as mariana --expr "d => d.find(c => c.charge_unit === 'POR_PERSONA').id")
Q=$(cs api-post /quotations --as mariana --json "{\"lead_id\":\"$LID\"}" --expr "d => d.id")
cs api-post /quotations/$Q --as mariana --method PATCH --json "{\"event_date\":\"$TODAY\",\"location_id\":\"$LOC\",\"guest_count\":100}"
cs api-post /quotations/$Q/items --as mariana --json "{\"catalog_item_id\":\"$IT\",\"quantity\":100}"
cs api-post /quotations/$Q/send --as mariana --json '{}'; cs api-post /quotations/$Q/accept --as mariana --json '{}'
D=$(cs api-get /quotations/$Q --as mariana --expr "d => d.breakdown.payments[0].amount")
E=$(cs api-post /quotations/$Q/payments --as mariana --json "{\"kind\":\"DEPOSIT\",\"amount\":\"$D\"}" --expr "d => d.event_id"); echo $E > .verify-run/ev11b.txt
```

1. Si vas a correr [encuesta-c05.md](encuesta-c05.md) con invitados, importa e invita como en [invitados-b03.md](invitados-b03.md) y confirma al menos una fila **antes** de cerrar.
2. `cs goto /eventos/$E/cierre`, `cs fill --label "Asistentes reales" --value 108` → `cs wait-text "3 invitados sobre la tolerancia"`.
3. `cs select --label "Agregar consumo del catálogo" --value "Hora extra de barra libre · \$4,800.00 MXN / h"`, `cs fill --label "Cantidad de Hora extra de barra libre" --value 2` → `cs wait-text "9,600.00"`. Total con IVA: $15,138.00.
4. El saldo sale en rojo y no impide cerrar.
5. `cs click --role button --name "Cerrar evento"` y, en la confirmación, `cs click --within "Cerrar evento" --role button --name "Cerrar evento" --exact` → `cs wait-text "Cerrado el"`.
6. **Lado del dato.** `cs api-get /events/$E/closure --as mariana --expr "d => [d.closure.total, d.survey_due_at, d.closed_by]"` → `["15138.00", …T16:00:00+00:00, "Mariana Garza"]` (10:00 en México).

Corrido el 22/12/2026 con esos números.

### Reabrir (solo ADMIN)

7. `cs api-post /events/$E/reopen --as carlos --json '{}'` → 403.
8. `cs click --role button --name "Reabrir evento"` y `cs click --within "Reabrir evento" --role button --name "Reabrir evento" --exact` → `cs wait-text "El cierre anterior decía 108"`. El consumo sigue capturado.
9. `cs fill --label "Asistentes reales" --value 112` → `cs wait-text "7 invitados sobre la tolerancia"`. Se cierra igual que en el paso 5.
10. **Lado del dato.** `cs api-get /events/$E/closure --as mariana --expr "d => [d.closure.attendance, d.closure.total]"` → `[112, "20474.00"]`.

Corrido el 24/12/2026 con esos números.

## Gotchas

- "Cerrar evento" está deshabilitado hasta que el servidor regresa el cálculo.
- Un evento futuro dice desde qué día se puede cerrar.
