# Fase 4 · Croquis 2D y pase QR en la puerta: diseño

> Base: SRS v5.0 §6 Fase 4 y §4 (GUESTS, INVITATIONS, LOCATIONS); Definición Operativa §2.4, §2.5 y §4; mockups B02, D01, D02 y D03; `docs/SPRINT11_DISENO.md` §8 (pase y puerta) y las respuestas de MrM a Q1-Q26 en `docs/DECISIONES.md`.

## 1. Qué incluye

- **B02 · Croquis de mesas** en el portal: el plano a la escala del recinto, con mesas, pista, escenario y barra que se arrastran, y las personas asignadas a cada mesa.
- **App de recepción** (`apps/mobile`): D01 escáner, D02 resultado y D03 lista de llegadas. Funciona sin internet.
- **B01 y A10** se enteran de la puerta: llegadas en vivo y asistencia ya capturada al cerrar.

## 2. Módulos

`CROQUIS_2D` y `CHECKIN_QR` ya existían apagados. Ahora vienen encendidos por omisión; el dueño de la plataforma los apaga por salón, y `FEATURES_DISABLED` los apaga en toda la instalación.

## 3. Datos (migraciones 0031 y 0032)

| Tabla | Qué guarda |
|---|---|
| `event_tables` | Gana la geometría: figura, centro, medidas en metros, giro y lugares. Sin figura, la mesa existe (venía en el Excel) pero no está en el plano |
| `event_layouts` | Una fila por evento: `version`, los elementos que no son mesas y `last_save` (qué pantalla guardó al último y su número de guardado) |
| `check_ins` | Una fila por entrada: invitado, personas, puerta, método (QR o a mano), teléfono, usuario y hora. El `id` lo pone el teléfono |

Una entrada no se edita ni se borra: es lo que pasó en la puerta. Si fue un error se anula (`voided_at`, `voided_by`) y deja de contar en todas partes; el filtro es uno solo, `arrivals.COUNTS`.

`invitations.pass_table_number` guarda la mesa que dice el último pase enviado, para saber cuáles quedaron con la anterior.

## 4. Croquis (B02)

**Unidades.** Todo se guarda en metros, con el origen en la esquina superior izquierda del recinto. La pantalla solo multiplica por píxeles por metro. Un recinto sin largo y ancho no tiene croquis: la pantalla pide capturarlos en Recintos.

**Reglas del servidor** (`app/seating.py`, `app/routers/layout.py`)
1. Ninguna figura, ya girada, sale del recinto (`OUT_OF_ROOM`).
2. En una mesa no se sientan más personas que lugares (`TABLE_FULL`). Vale igual en el croquis y en B03, al cambiar la mesa o al dar más pases a una fila sentada. La importación del Excel entra completa: el croquis marca la mesa que quedó pasada. Quien declinó no ocupa lugar; si vuelve a confirmar y su mesa ya se llenó, queda sin mesa. Con `CROQUIS_2D` apagado no hay cupo, porque nadie podría dar más lugares.
3. Quitar una mesa con personas pide confirmación (`TABLE_HAS_GUESTS`).
4. Quien guarda sobre un croquis viejo recibe `LAYOUT_CHANGED` y ve la versión nueva. Lo suyo no se encima.

Todo lo que mueve mesas o personas toma los candados en el mismo orden: croquis, evento e invitados. Así el cupo se revisa una vez a la vez y dos personas trabajando no se bloquean entre sí.

**Si falla la red**, el cambio se queda en pantalla como «Sin guardar» y se reintenta solo. Cada pantalla abierta numera sus guardados: si la red pierde una respuesta, el servidor reconoce la repetición y no la toma por otra persona. Al recargar o salir se manda el plano final y se deja una copia en la pestaña, que se repite al volver a abrir el croquis. Salir con «Sin guardar» pregunta antes. Si alguien más guardó antes, se carga lo suyo y se vacía el historial: deshacer sobre el plano viejo borraría sus cambios.

**Sentar o corregir a alguien que otra persona ya movió** se rechaza (`GUEST_MOVED`, `GUEST_CHANGED`): la pantalla manda lo que veía y el servidor lo compara. Así una corrección en B03 tampoco borra la alergia que el bot anotó mientras la ficha estaba abierta. «Confirmar asistencia» y «No asistirá» usan la misma comparación.

**Avisos que no impiden guardar** (`lib/layout-geometry.ts`): pasillo menor a 1.20 m y figuras encimadas. El pasillo se mide entre sillas ocupadas: 0.45 m por silla en cada lado con lugares.

**Asignar por grupo.** Cada grupo va a la mesa donde ya hay alguien suyo; si no, a la más justa donde cabe entero; si no cabe, se reparte empezando por la más libre. No mueve a nadie que ya tenga mesa y no separa las personas de una fila.

## 5. Puerta (D01-D03)

**Quién entra.** ADMIN, SALES y el trabajador (`WORKER`), que solo ve el evento de hoy y el de anoche (`events_visible_to`). El trabajador no entra al portal web. Sus entradas pendientes se reciben hasta 7 días después (`UPLOAD_DAYS`), sin devolverle la lista (`door: null`) y sin dejarle anular lo que registraron otros: esas anulaciones vuelven en `not_voided` y la app las muestra con lo que el salón no aceptó.

**Antes de abrir**, con red, el teléfono baja `GET /events/{id}/door`: la llave pública del salón, las filas con su mesa y platillo, el hash del pase de las confirmadas y las entradas que ya hubo.

**Un pase abre** si se cumple todo, sin red:
1. la firma Ed25519 es del salón;
2. el pase es de este evento;
3. su hash es el de una fila confirmada de la lista;
4. a la fila le quedan personas por entrar.

| Lo que ve recepción | Cuándo |
|---|---|
| Verde, directo | Fila de una persona |
| Verde, «¿Cuántos entran?» | Fila de varias: entran por partes hasta completar |
| Rojo, «Este pase ya se usó a las…» | Ya entraron todas |
| Rojo, pase no válido | Falla la firma, el evento o el hash |
| «Todavía no es el evento» | Antes del día del evento, en la zona del salón |

**Guardar y sincronizar.** La entrada se escribe en el teléfono **antes** de pintar el verde. Si no se pudo escribir, no hay verde. La cola se manda con `POST /events/{id}/check-ins` y cada entrada sale de la cola cuando el servidor la contesta. Reenviar no duplica, porque el `id` ya existe.

**Anular.** «Anular esta entrada» en el resultado y «Anular última entrada» en la lista. La anulación se guarda en el teléfono como una entrada, deja de contar de inmediato y se manda en el mismo `POST`, en `voids`; el servidor la aplica después de las entradas, así que una puede llegar ya anulada. Repetirla no cambia nada.

**Con red**, antes del verde el teléfono pregunta al servidor qué registraron las otras puertas y espera hasta 1.5 s; si no contesta, decide con su lista. Si aun así entraron más personas que pases, el resultado lo avisa. Las respuestas del servidor se ordenan por `generated_at`: la más vieja se descarta.

Quien acaba de confirmar y todavía no está en la lista del teléfono también se consulta antes del rojo.

**Las entradas pendientes** se mandan cada 15 s desde cualquier pantalla de la app, aunque la puerta ya esté cerrada.

**La hora** usa la diferencia entre el reloj del servidor y el del teléfono, medida en cada sincronización.

**Lo que cambia al entrar alguien:** cuenta como confirmado aunque no haya contestado (`arrivals.attending`), su respuesta queda congelada (Q20, Q26), B01 lo muestra en «Llegadas» y A10 llena los asistentes con las personas que entraron (Q14); se puede corregir. Si entra alguien mientras se cierra el evento, el cierre no se guarda con el número viejo (`ARRIVALS_CHANGED`): se muestra el nuevo y se vuelve a confirmar.

**Límite conocido (Q19).** Dos teléfonos sin red al mismo tiempo no se ven entre sí, y una fila de N puede entrar de más. El servidor registra las dos entradas, porque ya pasaron, y B01 avisa «Entraron más personas que pases».

**Datos en el teléfono.** La sesión va en el llavero del sistema. Las listas de eventos se borran a los 3 días, al cerrar sesión o al entrar con otra cuenta, salvo que deban entradas.

## 6. Pruebas

| Qué | Dónde |
|---|---|
| Asientos, croquis y puerta en el servidor | `tests/test_seating.py`, `test_layout.py`, `test_door.py`, `test_croquis_a_la_vez.py` |
| El mismo pase en servidor y teléfono | `tests/test_pass_vectors.py` y `apps/mobile/src/door/door.test.mts` |
| Cola, cortes de red y reinicios del teléfono | `apps/mobile/src/door/store.test.mts` |
| Croquis y puerta en pantalla, con la imagen real del pase | `apps/web/e2e/sprint12.spec.ts` |
