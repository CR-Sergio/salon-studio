# Avance · Fase 1

| Sprint | Estado |
|---|---|
| 1 · Base, multi-tenant y CRM Kanban | ✅ Aprobado por MrM (04/11/2026) |
| 2 · Ficha del lead, catálogo y recintos | ✅ Aprobado por MrM (05/11/2026) |
| **3 · Motor de reglas y cotizador** | **Terminado; espera la revisión de MrM** |
| 4 · PDF, cierre comercial y dashboard | Pendiente |

Plan: `docs/PLAN_FASE1.md` · Decisiones: `docs/DECISIONES.md` · Sprints de 1 semana (DEC).

---

## Sprint 3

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
