# Avance · Fase 1

| Sprint | Estado |
|---|---|
| 1 · Base, multi-tenant y CRM Kanban | ✅ Aprobado por MrM (04/11/2026) |
| 2 · Ficha del lead, catálogo y recintos | ✅ Aprobado por MrM (05/11/2026) |
| 3 · Motor de reglas y cotizador | ✅ Aprobado por MrM (05/11/2026) |
| **4 · PDF, cierre comercial y dashboard** | **Terminado; espera la revisión de MrM. Con él se cierra la Fase 1** |

Plan: `docs/PLAN_FASE1.md` · Decisiones: `docs/DECISIONES.md` · Sprints de 1 semana (DEC).

---

## Sprint 4 · cierre de la Fase 1

### 1. Correcciones aprobadas al cierre del Sprint 3
| # | Corrección | Qué se hizo | Pruebas |
|---|---|---|---|
| 1 | **P-21 + vigencia** | El descuento por volumen se aplica por defecto a **BANQUETE + BEBIDAS** (sigue configurable en A07). La migración `0010` cambia las reglas que tenían el valor inicial. La cotización de ejemplo COT-0001 queda con un descuento de **$15,840** y un total de $478,685.60. La vigencia por defecto es de 7 días | `test_pricing.py`, `test_quotations.py`, `test_seed.py` y el E2E del cotizador, con los números nuevos |
| 2 | **Festivos por año** | Los de ley (art. 74 LFT, incluidos los lunes móviles y el 1 de octubre cada 6 años) + 31 de diciembre se **calculan al vuelo** para el año del evento. Cada salón agrega fechas propias, **cada año** (`MM-DD`) o **una vez** (`AAAA-MM-DD`), y desactiva festivos de ley. `GET /business-rules/holidays?year=` da la lista de un año. A07 tiene una sección "Días festivos" con selector de año. La migración `0010` convierte la lista fija anterior (las fechas que no eran de ley quedan como fechas propias de una vez) | Unitarias con **2028 y 2029** (fechas de ley, fecha propia anual y única, 29/02 en año bisiesto y no bisiesto, festivo excluido); API; migración; E2E (agrega el 14/02, quita "Fin de año" y la cotización del 14/02/2031 lleva recargo) |
| 3 | **Pagos con plazo vencido** | Si la fecha del 2.º pago o de la liquidación ya pasó al cotizar, vence **hoy** y se marca (`due_adjusted`). A06 lo muestra en rojo ("Vence hoy: el plazo ya había pasado al cotizar") y el PDF dice "(vence hoy)" | Unitarias (a 78 y a 10 días del evento, y justo en la fecha límite) y de API |

Proceso: los archivos de `docs/` se editaron con cambios puntuales y se revisó su diff antes de cada commit (DEC 05/11/2026).

### 2. Lo planeado para el Sprint 4
**Flujo comercial** (Operativo §2.2-§2.3 · DEC "Diseño del Sprint 4"):
| Paso | Endpoint | Qué hace |
|---|---|---|
| Enviar | `POST /quotations/{id}/send` | Pide conceptos, fecha y recinto. **Congela el desglose** (`breakdown_json`): las reglas nuevas ya no lo cambian. Fija la vigencia desde hoy y pasa el lead a PROPOSAL_SENT |
| Vencer | (al consultar o aceptar) | Una propuesta SENT con la vigencia pasada queda EXPIRED y no se puede aceptar |
| Apartar | `POST /quotations/{id}/hold` | Apartado tentativo con las horas de las reglas (48 h) |
| Aceptar | `POST /quotations/{id}/accept` | La registra el ejecutivo (P-15) |
| Pagos | `GET/POST /quotations/{id}/payments` | Tabla **PAYMENTS** (P-16). No se puede pagar más del total |
| Anticipo → evento | (al registrar el pago) | Cuando lo pagado alcanza el anticipo: se crea el **EVENT** (recinto, fecha, invitados y tipo), el apartado pasa a CONVERTED y el lead a **WON**. Si la fecha está tomada, el pago no se guarda (409) |
| PDF | `GET /quotations/{id}/pdf` | Cotización con folio, conceptos por sección, descuento, recargo, IVA, total, esquema de pagos, tolerancia de aforo, política de cancelación y vigencia. Usa **WeasyPrint** (DEC): la imagen Docker trae Pango; en Windows sin GTK responde 503 con un mensaje claro |

**Bloqueo de fechas** (`app/agenda.py`, notas aprobadas del Sprint 4):
- **Vencimiento perezoso:** antes de apartar o confirmar, los apartados vencidos de ese recinto y fecha pasan a EXPIRED.
- **Validación cruzada:** no se aparta una fecha con evento, ni se confirma un evento sobre el apartado vigente de otro lead.
- **Un evento por recinto por día:** lo impone un índice único.

**Seguridad:** tras la revisión automática, enviar, aceptar, apartar y pagar **bloquean la fila** de la cotización (`SELECT … FOR UPDATE`). Además, dos operaciones simultáneas sobre el mismo recinto y día dan 409, no 500. Hay una prueba con dos pagos simultáneos.

**Dashboard A01** (`GET /dashboard/summary?month=AAAA-MM`; definiciones en DEC):
- Leads activos y altas de los últimos 7 días.
- Tasa de conversión WON / (WON + LOST); la meta del 30% es solo referencia visual.
- Eventos del mes por tipo.
- Anticipos del mes contra el mes anterior.
- Próximos eventos con su estado de pago.
- Pagos vencidos o que vencen en los próximos 7 días, según el esquema congelado.

**Web**
- **`/dashboard`** es la pantalla de inicio, después del login.
- **A06** gana las acciones:
  - Descargar PDF y Enviar propuesta.
  - Un panel de "siguiente paso": apartar fecha, registrar aceptación y "Evento confirmado".
  - Registrar pagos, con el monto sugerido de la siguiente parcialidad.
- **A03:**
  - "Registrar anticipo" lleva a la cotización aceptada.
  - Si el lead ya es WON, muestra "Evento confirmado".
- **Kanban:** la columna Ganado se llena sola con los anticipos.

**Seed:** usa los mismos endpoints del flujo.
- Eventos confirmados con anticipo: **Fernanda Garza** (14/11/2026) y **Lucía Canales** (12/12/2026).
- Propuesta enviada: Ana Paula Santos.

### Cómo correrlo (vigente)
Los mismos pasos del Sprint 3 (sección de abajo). Después de actualizar, reconstruye la API, porque la imagen ahora instala Pango para el PDF:
```bash
docker compose up -d --build
```
```bash
docker compose exec core-api python -m app.seed
```
Para probar el PDF real dentro de Docker (en Windows sin GTK, la prueba local verifica el 503):
```bash
docker compose run --rm -v ./services/core-api:/app -e TEST_DATABASE_URL=postgresql+psycopg://salon:salon@db:5432/salon_test core-api sh -c "pip install -q -r requirements-dev.txt && pytest tests/test_pdf.py"
```

### Pruebas que pasan
- **pytest: 93/93** (alrededor de 1 min). Nuevas o ampliadas en este sprint:

| Archivo | Pruebas | Qué cubre |
|---|---|---|
| `test_commercial_flow.py` | 8 | Enviar (congela, vigencia, etapa), requisitos para enviar, propuesta vencida, aceptación y anticipo parcial y completo que confirma el evento (EVENT, CONVERTED, WON y bitácora), pagos posteriores y tope del total, apartado de 48 h e idempotente, validación cruzada y vencimiento perezoso, aislamiento por tenant, validaciones de pago y **dos pagos simultáneos** |
| `test_dashboard.py` | 1 | Todas las cifras de A01 con el flujo real, alerta próxima y vencida, cambio de estado al pagar, eventos por mes, aislamiento y validación del mes |
| `test_pdf.py` | 2 | HTML del PDF (escapado, conceptos, totales, pagos, cancelación) y endpoint: **PDF real en Docker** (WeasyPrint 70) y 503 en Windows |
| `test_pricing.py` | 11 | + festivos 2028/2029, fechas propias y exclusiones, pagos con plazo vencido |
| `test_business_rules.py`, `test_quotations.py`, `test_migrations.py`, `test_seed.py` | — | P-21, vigencia, festivos de un año, evento próximo, migración 0010 y seed del Sprint 4 |

- Las migraciones 0010 y 0011 suben y bajan limpias, y `alembic check` no detecta diferencias.
- **Playwright: 12/12**, contra su propia base. Nuevas pruebas:
  - **Ciclo comercial completo:** cotización, PDF, enviar, apartar, aceptar, anticipo, evento confirmado, lead en Ganado y dashboard.
  - **Fecha bloqueada para otro lead.**
  - **Festivos en A07.**
- `tsc --noEmit` y `next build` sin errores. El dashboard se revisó a ojo contra A01.

### Desviaciones y pendientes
**Para revisar** (DEC "Diseño del Sprint 4"):
- Las definiciones del dashboard.
- Que el anticipo se cuente por suma de pagos (puede llegar en varias partes).
- Que el lead pase a PROPOSAL_SENT al enviar solo si estaba en NEW, CONTACTED o APPOINTMENT.
- Que el título del evento sea el nombre del lead.

**Fuera de la Fase 1:**
- "Capacidad mensual" del menú: ningún documento la define.
- "Enviar recordatorio" y el envío de la propuesta por WhatsApp: Fase 3.
- Enlace público de la propuesta (P-15) y pago en línea (P-16).
- Pantalla de calendario A04 (P-17).
- Página "Eventos" del menú: los eventos confirmados se ven en el Dashboard.
- Renders en el PDF: Fase 2, con la leyenda de DEC.

**Notas:**
- Las fechas del seed (eventos del 14/11 y 12/12/2026) son fijas, como en los mockups. Cuando esas fechas pasen, el dashboard de la demo los dejará de mostrar como "próximos".
- El revisor de seguridad marcó la carrera en los pagos y ya está corregida.

### Cierre de la Fase 1 (SRS §6)
"Multi-tenant, CRM de Leads (Kanban), catálogo de banquetes/servicios y cotizador PDF": las cuatro piezas están hechas y probadas. El recorrido que pedía el plan funciona de punta a punta: lead → cotización con reglas → PDF → aceptación → anticipo → lead WON + evento → dashboard. Con tu aprobación, sigue la **Fase 2 · Motor de Ingesta Visual & Renderizado IA** (Sprints 5-8).

---

## Sprint 3 (aprobado)

### 1. Cambios aprobados al cierre del Sprint 2
| # | Cambio | Qué se hizo | Pruebas |
|---|---|---|---|
| 1 | **Unidades de cobro: 6** | Se agregan POR_HORA (horas extra, Operativo §3.1) y POR_MESA (mantelería, A06/A08). Migración `0007`. Los manteles del seed pasan a POR_MESA | `test_seis_unidades_de_cobro`; en el cotizador, `test_conceptos_del_catalogo_y_calculo_con_reglas` usa ambas |
| 2 | **Recintos con aforos y medidas** | `banquet_capacity`, `cocktail_capacity`, `area_m2`, `length_m`, `width_m` (Operativo §1.1, §2.4, §3.1). Migración `0008`. Se capturan en el alta y edición y se ven en la tarjeta, como en A09 | `test_aforos_y_medidas` y E2E `recintos.spec.ts` |
| 3 | **E2E con base propia** | Playwright levanta su propia API (puerto 8001) sobre la base **`salon_e2e`**, que se recrea en cada corrida con migraciones y seed, y una web de pruebas (puerto 3001, build en `.next-e2e`). La base de desarrollo ya no se toca; se limpiaron los 18 leads "Prueba/Otro E2E" y el recinto "Terraza E2E" | Suite completa: 9/9 |
| 4 | **Archivar insumos** | `DELETE /catalog/items/{id}` marca `archived_at`. El insumo archivado sale del catálogo y del cotizador, se sigue consultando por id, no se edita y libera su SKU. Migración `0007` | `test_admin_da_de_alta_edita_y_archiva` y E2E del catálogo |

Las notas del Sprint 4 (vencimiento perezoso de apartados, validación cruzada apartado/evento y un evento por recinto por día) quedaron en PLAN_FASE1, sin programar.

### 2. Motor de reglas y cotizador

**Motor (`services/core-api/app/pricing.py`)**: funciones puras, probadas con los ejemplos de los documentos.
| Regla | Cómo funciona | Fuente |
|---|---|---|
| Subtotal | Σ cantidad × precio de los conceptos | Operativo §2.2 |
| Descuento por volumen | El tramo más alto alcanzado (por defecto 150+ invitados −5%, 200+ −8%), aplicado a las categorías configuradas | Operativo §2.2 · A07 · **P-21** |
| Cupón | % sobre el subtotal; valida que esté activo, vigente y con usos disponibles | Operativo §2.2 · P-9 |
| Descuentos juntos | No se acumulan: gana el mayor | P-13 |
| Recargo festivo | % sobre la renta del recinto si la fecha es festiva (días de descanso de ley, art. 74 LFT, + 31 de diciembre; editables) | Operativo §2.2 · A07 |
| IVA | % sobre (subtotal − descuento + recargo) | P-11 |
| Esquema de pagos | Anticipo al aceptar, 2.º pago N días antes y liquidación M días antes (30/40/30, 90 y 15 días). La liquidación absorbe el redondeo | Operativo §2.3, §3.1 |
| Tolerancia de aforo | +5% de invitados sin costo; costo por persona excedente | Operativo §3.1 |
| Cancelación | Tramos: ≥91 días 80%, ≥30 días 50%, ≥0 días 0% | Operativo §3.1 |
| Redondeo | A centavos, mitad hacia arriba | — |

**Core API**
| Endpoint | Qué hace |
|---|---|
| `GET/PUT /api/v1/business-rules` | Reglas del tenant (una fila; se crea con los valores iniciales). PUT solo ADMIN. Valida que los pagos sumen 100%, que el 2.º pago venza antes de la liquidación, que la cancelación tenga un tramo desde 0 días y que no haya tramos repetidos |
| `GET/POST/PATCH /api/v1/coupons` | Cupones: código único por tenant en mayúsculas, %, vigencia, usos máximos y activo. Los usos se cuentan por las cotizaciones que lo tienen aplicado |
| `POST/GET /api/v1/quotations` | Alta en borrador para un lead: copia fecha, invitados y recinto, asigna folio `COT-0001` consecutivo por tenant y calcula la vigencia. Se registra en la bitácora del lead |
| `GET /api/v1/quotations/{id}` | Cotización con conceptos y desglose. **Un borrador se recalcula con las reglas vigentes** (A07: "se sincronizarán las cotizaciones pendientes de firma") |
| `PATCH /api/v1/quotations/{id}` | Fecha, invitados, recinto y cupón (`coupon_code`; null lo quita) |
| `POST/PATCH/DELETE /api/v1/quotations/{id}/items` | Conceptos del catálogo activo (no archivados y "disponibles en cotizador"), con **copia del nombre, categoría, unidad y precio**: si el catálogo cambia, la cotización no |
| `POST /api/v1/quotations/{id}/calculate` | Recalcula explícitamente |

Solo se edita en DRAFT (409 en otro estado); enviar, aceptar y PDF son del Sprint 4. Migración `0009`: columnas P-9 en BUSINESS_RULES, tabla COUPONS, extensión de QUOTATIONS (`tenant_id`, fecha, invitados, recinto, cupón, recargo, IVA, vigencia y fechas de alta y cambio) y tabla QUOTATION_ITEMS.

**Web**
- **A07 Reglas de negocio** (`/reglas`):
  - Pestañas: pagos y apartados (con la barra de proporción), cancelación por tramos, descuentos por volumen con las categorías a las que aplica y cupones, aforo y horas extra, e IVA con recargo y fechas festivas.
  - Barra "Tienes cambios sin guardar" con Descartar y Guardar. Los errores de validación se muestran tal cual los explica la API ("Anticipo + 2.º pago + liquidación deben sumar 100%…").
  - El ejecutivo de ventas ve todo, pero no puede editar.
- **A06 Cotizador** (`/cotizador/[id]`):
  - Encabezado con folio, estado, cliente y tipo; fecha, aforo y recinto editables.
  - Desglose por las 4 secciones de A06. Cantidades editables y botón para quitar.
  - "Agregar concepto del catálogo" sugiere la cantidad según la unidad: invitados por persona o pieza, 1 mesa por cada 10 invitados.
  - Reglas aplicadas (volumen, cupón, recargo y tolerancia) y campo de cupón.
  - Resumen con IVA y total, vigencia y esquema de pagos con fechas.
  - "Descargar PDF", "Enviar propuesta" y "Bloquear fecha y confirmar" aparecen deshabilitados hasta el Sprint 4.
- **`/cotizador`**: lista de cotizaciones y alta desde un lead.
- **A03**: "Cotizaciones vinculadas" con su total y el botón "+ Nueva cotización".
- **Seed:** reglas iniciales, cupones de A07 (BODA-OTONO26 10% y EXPO-GALA 5%), insumos de horas extra (salón y barra POR_HORA, desalojo tardío) y la cotización **COT-0001** de Camila con los conceptos de A06. Suma $428,500, como el mockup.

## Cómo correrlo (Windows)
1. Abre **Docker Desktop**. En otro equipo, crea el `.env` de la raíz con `JWT_SECRET` (ver `.env.example`).
2. Base de datos + API (aplica las migraciones 0001 a 0009):
   ```bash
   docker compose up -d --build
   ```
3. Datos demo (agrega lo que falte de cada sprint):
   ```bash
   docker compose exec core-api python -m app.seed
   ```
4. Web:
   ```bash
   cd apps/web
   ```
   ```bash
   npm install
   ```
   ```bash
   npm run dev
   ```
   Abre http://localhost:3000. Los usuarios están en `services/core-api/app/seed.py`: Mariana es ADMIN y Carlos es SALES.
5. Pruebas del core-api (con el contenedor `db` arriba):
   ```bash
   cd services/core-api
   ```
   ```bash
   .venv\Scripts\python -m pytest
   ```
6. Pruebas de interfaz (solo necesitan el contenedor `db`; levantan su propia API y su propia web):
   ```bash
   cd apps/web
   ```
   ```bash
   npx playwright test
   ```

## Pruebas que pasan
- **pytest: 76/76** (unos 40 s). Las nuevas de este sprint:

| Archivo | Pruebas | Qué cubre |
|---|---|---|
| `test_pricing.py` | 8 | Motor puro: cancelación del Operativo §3.1, tramos de volumen, días festivos de ley, **cotización de A06 al centavo** (total $483,789.60 y pagos 30/40/30 con fechas), categorías configurables (−$25,440 como A06), cupón contra volumen (P-13), recargo solo sobre la renta y casos límite (sin conceptos, 0 invitados, redondeo) |
| `test_business_rules.py` | 5 | Valores iniciales, ADMIN guarda y SALES solo lee, 8 validaciones, aislamiento por tenant y cupones |
| `test_quotations.py` | 8 | Folio consecutivo y copia de datos del lead, conceptos y cálculo, precio congelado frente a cambios del catálogo, borrador sincronizado con reglas nuevas, recargo festivo, cupones (vencido, inactivo, sin usos), solo DRAFT se edita, aislamiento y lead archivado |
| Ajustes | +3 | Unidades, aforos y archivado de insumos |

- Las migraciones 0007 a 0009 suben y bajan limpias, y `alembic check` no detecta diferencias. La spec sigue siendo OpenAPI 3.0.3 válida.
- **Playwright: 9/9**, contra su propia base:
  - Catálogo (2).
  - Ficha y Kanban (2).
  - Recintos (1).
  - **Cotizador (2):** reglas automáticas, cupón que gana y se quita, cupón inválido, agregar, editar y quitar un concepto POR_HORA, aforo debajo del tramo, esquema de pagos, y nueva cotización desde la ficha.
  - **Reglas (2):** pagos que no suman 100% se rechazan, guardar y recargar, tramos de cancelación, crear cupón, horas extra, y SALES de solo lectura.
- `tsc --noEmit` y `next build` sin errores. A06 y A07 se revisaron a ojo en el navegador.

## Desviaciones y pendientes
**Pendiente P-21: necesito tu respuesta.** Los mockups no coinciden en la base del descuento por volumen:
- A07 lo aplica al cubierto de banquete; A06, a renta + banquete + barra.
- Lo dejé **configurable por categorías** en A07, con banquete por defecto.
- El cupón se aplica sobre todo el subtotal.
- La sugerencia de "1 mesa por cada 10 invitados" sale de A06 y A09.

**Para revisar:** diseño derivado de los documentos (DEC "Diseño del Sprint 3"):
- Los valores iniciales: 30/40/30, 90 y 15 días, 7 días de vigencia (Operativo), $1,150 por persona excedente, tramos de volumen y 20% festivo (A07).
- La lista de días festivos: art. 74 LFT + 31 de diciembre.
- Las horas extra como insumos del catálogo.

**Fuera de este sprint:**
- "Historial de versiones" de A07 (P-14).
- La extensión de 24 h del apartado (A07): el apartado completo es del Sprint 4.
- "v2" del folio de A06: no hay versiones de cotización. Cada cambio en borrador se guarda en la misma.
- PDF, envío y bloqueo de fecha: Sprint 4.

**Atajos conocidos** (marcados con `shortcut:` en el código):
- Fuera de borrador, el desglose se recalcula al verlo, sin guardarse. El Sprint 4 congelará el desglose al enviar.
- Siguen los anteriores: token en `localStorage` y Kanban sin paginar.

## Qué sigue · Sprint 4 (PLAN_FASE1.md)
- **PDF** de la cotización (WeasyPrint) con folio, conceptos, descuentos, IVA, vigencia y pagos.
- **Enviar y aceptar:** congelar el desglose y manejar la vigencia vencida.
- **Apartado de 48 h y anticipo** (PAYMENTS): el lead pasa a WON y se crea el EVENT con su recinto. Incluye las notas aprobadas: vencimiento perezoso, validación cruzada apartado/evento y un evento por recinto por día.
- **Dashboard A01.**

---

## Sprint 2 (aprobado) · resumen
- **Ajustes:**
  - Listas cerradas de tipo y origen, y P-19 validado.
  - Teléfono E.164 con aviso de duplicados.
  - Archivado de leads (solo ADMIN).
  - EVENTS con recinto y la tabla de apartados de 48 h.
- **Catálogo A08:** categorías, SKU, unidad de cobro y "disponible en cotizador".
- **Recintos** con PostGIS.
- **Ficha A03:** citas y bitácora.
- **Kanban:** próxima cita en la tarjeta y filtro por recinto activo.
- **Primeras pruebas de interfaz con Playwright.**

## Sprint 1 (aprobado) · resumen
- **Monorepo:** core-api; whatsapp-broker y ai-pipeline como esqueletos; web; mobile solo con README. docker-compose con PostGIS en 127.0.0.1:5433.
- **Backend:** esquema v5.0 completo (SRS §4) más TENANTS y USERS; JWT por tenant; aislamiento por `tenant_id`; OpenAPI 3.0.3 "Event, AI Visual Rendering & CRM API" 5.0.0.
- **Web:** tokens de IDENTIDAD_VISUAL, layout del portal, login y Kanban A02.
