# Plan de la Fase 2 · Motor de Ingesta Visual & Renderizado IA (Sprints 5-8)

> Fuente del alcance: **SRS §6 Fase 2**: "Carga de fotos de áreas del salón, generación de Depth-Maps, pipeline ControlNet + SDXL y renderizado fotorrealista de combinaciones decorativas".
> Citas: `SRS §x` = Requerimientos Técnicos v5.0 · `Op §x` = Definición Operativa v1.0 · `DEC` = `docs/DECISIONES.md` · `IV` = `docs/IDENTIDAD_VISUAL.md`.
> **⚠ P-n** = pendiente de decisión de MrM (DEC). Nada de lo marcado se programa sin su OK.

---

## 0. Hardware y dónde corre la GPU (⚠ P-22, decisión de MrM)

### Lo que hay hoy
| Pieza | Resultado |
|---|---|
| GPU | **NVIDIA GeForce GTX 1660, 6 GB de VRAM** (Turing, compute 7.5, sin Tensor Cores); driver 610.62. Unos 0.9 GB los usa la pantalla |
| Docker → GPU | **Sí.** Docker Desktop tiene el runtime `nvidia`, y `docker run --gpus all … nvidia-smi` ve la tarjeta dentro de un contenedor |
| CPU / RAM | Ryzen 5 5600X (6 núcleos) · 16 GB (Docker usa 7.7 GB) |

### ¿Da para la meta?
**No.** El SRS §1.1/§2.3 pide SDXL + ControlNet en GPU dedicada, y el SRS §2.4 y el Op §4 piden el render en unos 2.5-4.0 s.
- **Memoria:** solo SDXL en fp16 ocupa unos 6-7 GB. Con ControlNet Depth, IP-Adapter, el upscaler y los modelos de segmentación hacen falta **12-24 GB de VRAM**.
- **Velocidad:** en 6 GB habría que descargar el modelo a la RAM por partes, y un render tardaría **minutos**, no segundos. Además, la serie GTX 16xx tiene problemas conocidos con fp16 en SDXL (imágenes en negro o NaN), lo que obliga a usar fp32 en partes y la hace todavía más lenta.
- **Lo que sí sirve:** la 1660 alcanza para **desarrollo**: mapa de profundidad (Depth Anything V2 Small), segmentación (SAM 2 tiny), pruebas de que el pipeline funciona de punta a punta en baja resolución, y la cola y los contratos. No sirve para medir la meta de 4 s ni para producción.

Referencia de velocidad, de benchmarks públicos que no he medido yo: en una RTX 4090, SDXL a 1024 px con 30 pasos tarda unos 2 s, y SDXL-Lightning con 4 pasos, unos 0.5-0.7 s. ControlNet suma alrededor de 30% por paso ([gigagpu](https://gigagpu.com/rtx-4090-24gb-sdxl-benchmark/), [ucstrategies](https://ucstrategies.com/news/sdxl-lightning-speed-benchmarks-4-step-setup-lora-guide-2026/), [jarvislabs](https://jarvislabs.ai/ai-faqs/best-gpu-for-stable-diffusion)). Por eso la vista previa de menos de 4 s necesita una GPU de 24 GB o más **y** un SDXL de pocos pasos (⚠ P-23).

### Opciones (precios de terceros a nov-2026; verificar en la página del proveedor antes de contratar)
| | Opción | GPU | Costo aproximado (USD) | A favor | En contra |
|---|---|---|---|---|---|
| **A** (recomendada) | **GPU serverless** (RunPod Serverless o Modal), con 1 worker "tibio" en horario de ventas y que se apaga el resto del día | RTX 4090 24 GB o L40S 48 GB | 4090 activa ≈ $0.76/h y L40S ≈ $1.33/h (RunPod); L40S ≈ $1.95/h (Modal). **~$200/mes (4090) a ~$350-510/mes (L40S)** con 10 h/día × 26 días; fuera de horario solo se paga lo que se usa | Escala con la demanda, no hay hardware que mantener, cola incluida y facturación por segundo | El primer render tras estar apagado tarda 30-90 s (cold start); se depende de un proveedor |
| **B** | **GPU dedicada en la nube 24/7** (pod) | RTX 4090 o L40S | 4090 Secure ≈ $0.69/h → **~$500/mes**; L40S ≈ $0.99/h → **~$720/mes**; 4090 Community ≈ $0.34/h → ~$250/mes (menos confiable) | Siempre lista, sin cold start, la más sencilla de operar | Se paga aunque nadie la use; escala a mano |
| **C** | **GPU propia** en tu equipo o en un servidor del salón | RTX 5090 32 GB | **~$4,600** (precio en EE. UU., ago-2026; no encontré precio en México) + luz (~575 W) | Sin renta mensual; Docker ya tiene acceso a GPU aquí | Depende de tu internet y de que el equipo esté prendido; sin respaldo; hay que publicarla con seguridad; inversión inicial alta |

**Recomendación:** **A** con RTX 4090 para empezar (L40S si la calidad pide más memoria). Desarrollo en la 1660 local con modelos ligeros, y medición de la meta en la GPU de la nube. Si el uso real supera unas 12 h/día, conviene pasar a **B**.

Fuentes de precios: [RunPod Serverless](https://www.runpod.io/product/serverless) · [RunPod 2026 (flexprice)](https://flexprice.io/blog/runprod-pricing-guide-with-gpu-costs) · [RunPod H100 (spheron)](https://www.spheron.network/blog/runpod-h100-pricing-2026/) · [Modal 2026 (spheron)](https://www.spheron.network/blog/modal-gpu-pricing-2026-per-second-billing/) · [Modal (continuumcode)](https://continuumcode.ai/guides/modal-pricing/) · [RTX 5090 precio 2026](https://www.trackalacker.com/articles/news/nvidia-rtx-5090-price-increase-2026).

---

## 1. Principio de diseño: lo pesado se calcula al subir la foto

El SRS §2.4 paso 1 dice que el sistema "carga las fotos **pre-procesadas**" de las zonas. Por eso:
- **Al subir la foto** (una vez): mapa de profundidad (pipeline paso 1) y segmentación de mesas, piso y zonas (paso 2).
- **Al dar de alta un insumo** (una vez): su *embedding* y su parche de textura (paso 3).
- **Al pedir un render**: solo la generación (paso 4) y, en alta calidad, el escalado (paso 5).

Así, la vista previa solo paga el paso 4, que es el único que cabe en los 4 s.

**Render en dos niveles** (DEC, propuesta aprobada):

| Nivel | Pasos | Meta |
|---|---|---|
| **Vista previa** | 4 con SDXL de pocos pasos (⚠ P-23) a ~1024 px | **< 4.0 s** (Op §4, SRS §2.4) |
| **Alta calidad** | 5, más pasos de difusión + Upscaling 2K/4K | Asíncrono, con barra de progreso (A05: "Render en alta calidad · 78%") |

---

## Decisiones de MrM del 06/11/2026 (aprobación del plan; detalle en DEC)
- **P-22:** dos procesamientos completos e intercambiables desde el panel del super admin:
  - **LOCAL:** la GTX 1660, el que se usa por ahora. Modelos de uno en uno con la VRAM liberada entre pasos, CPU offload y VAE fp16-fix en SDXL.
  - **CLOUD_RUNPOD:** RunPod Serverless con el mismo pipeline y modelos, probado con simulaciones y con `docs/GUIA_GPU_NUBE.md`.
  - Interfaz única de proveedor, configuración en base de datos y cambio en caliente.
- **Meta < 4.0 s:** pendiente hasta medirla con un proveedor capaz. Siempre se guardan los tiempos reales y el proveedor de cada render.
- **P-23:** SDXL-Lightning para la vista previa (no SDXL-Turbo). **P-30:** también HEIC. **P-24 a P-29, P-31, P-32:** aprobados tal cual.

## Inicio del Sprint 5 · Módulos contratables y super admin (requisito nuevo de MrM; va antes que lo demás)
Extensión aprobada: no quita nada de los documentos. Todo se construye completo; solo se controla quién lo usa.
1. **Rol PLATFORM_OWNER** (sin salón) con un panel propio, separado del portal: crea tenants, asigna módulos y límites, ve el consumo y administra el procesamiento IA. El ADMIN del salón no puede cambiar sus módulos ni el proveedor de GPU.
2. **Módulos por tenant** (SRS §6): CORE (siempre activo), AMBIENTACION_IA, WHATSAPP_COMERCIAL, WHATSAPP_INVITADOS, CROQUIS_2D y CHECKIN_QR. **Límites:** renders/mes (P-32), usuarios, recintos y mensajes de WhatsApp/mes, con registro de consumo.
3. **Tres capas de protección:**
   - Backend: `require_module(...)` responde 403 `MODULE_NOT_ENABLED`.
   - Web: menú y pantallas según `GET /api/v1/me`; lo no contratado aparece oculto o con candado.
   - Microservicios: `ai-pipeline` y `whatsapp-broker` rechazan trabajos sin el módulo.
4. **Degradación limpia:** sin AMBIENTACION_IA, el PDF sale sin renders. Apagar un módulo no borra datos.
5. **Funciones en desarrollo** = banderas globales por entorno, separadas de los módulos contratados.
6. **Pruebas:** módulo activo e inactivo; ADMIN sin permisos y PLATFORM_OWNER sí; límite de renders alcanzado; PDF sin IA; cambio de proveedor en caliente; respaldo automático simulado; credenciales nunca completas.
7. Los tenants demo quedan con todos los módulos y el proveedor LOCAL.

**Panel "Procesamiento IA"** (PLATFORM_OWNER):
- Proveedor activo global y forzado por tenant.
- Credenciales cifradas y enmascaradas.
- "Probar conexión", obligatoria para activar un proveedor.
- Respaldo automático.
- Estado de cada proveedor y métricas (promedio, p50, p95 por proveedor y nivel).
- "Benchmark" contra la meta de < 4.0 s.
- Historial de cambios.

## Sprint 5 · Almacenamiento, ingesta de fotos y pre-proceso (pasos 1 y 2)

### Tablas
- `LOCATION_PHOTOS` tal cual: `id`, `location_id`, `area_type` (MESAS/ENTRADA/PISTA), `raw_photo_url`, `depth_map_url` (SRS §4).
- Columnas extra (⚠ P-27):
  - `segmentation_url`: máscaras del paso 2, para no recalcularlas en cada render.
  - `label`: nombre de la toma, como la "Cámara: Perspectiva Central 01" de A05.
  - `status`: PROCESSING / READY / FAILED.
  - `tenant_id`.
- Zona "Jardines y Zonas Exteriores" (SRS §2.1) contra `area_type` (SRS §4): ⚠ P-28.

### Endpoints
- **`POST /api/v1/locations/{id}/photos`** (SRS §5, "Sube foto del área del salón y genera mapas de profundidad"). Hoy responde 501.
  - Recibe `multipart/form-data` con `file` y `area_type`.
  - Valida el archivo (⚠ P-30), lo guarda, crea la fila en PROCESSING y **encola** depth + segmentación hacia el microservicio IA.
- `GET /api/v1/locations/{id}/photos` y `DELETE …/photos/{photo_id}`: archivado, si la foto ya se usó en renders.
- `ai-pipeline`:
  - `POST /internal/preprocess`: profundidad y máscaras.
  - `GET /health` con la GPU detectada.

### Pipeline (SRS §2.3)
- **Paso 1 · Depth-Map:** Depth Anything V2 **Small** (Apache-2.0; las versiones Base y Large son de uso no comercial) → `depth_map_url` (Z-buffer en PNG de 16 bits).
- **Paso 2 · Segmentación:** Grounding DINO (Apache-2.0) detecta "mesa", "piso", "silla", "pista" y "arco", y **SAM 2** (Apache-2.0) recorta las máscaras → `segmentation_url`.

### Infraestructura
- **Almacenamiento (⚠ P-24):** MinIO (compatible con S3) en `docker-compose` para desarrollo, y en producción el proveedor S3 que se decida. URLs firmadas con vencimiento; las fotos no son públicas.
- **Cola** (SRS §2.4, "encola la petición en el microservicio GPU"): Redis en `docker-compose` + un worker en `ai-pipeline`. Con la opción A de GPU, el worker es el endpoint serverless.
- `ai-pipeline` con imagen CUDA y `--gpus all`. En desarrollo usa la 1660 con modelos ligeros.

### Reglas
- Suben fotos ADMIN y SALES (Op §1.1; el SRS §2.1 también menciona a los clientes: ⚠ P-29).
- Se quita el GPS del EXIF (privacidad) y se corrige la orientación.

### Pantallas
- **A09 Recintos (fotos base):**
  - Banco de fotos por zona: subir, ver el mapa de profundidad y las máscaras superpuestas, y el estado de cada foto.
  - Indicador del tipo "4 de 4 fotos listas" de A09.

### Pruebas
- Validación de archivos (tipo, tamaño, resolución); EXIF sin GPS; aislamiento por tenant; la foto pasa de PROCESSING a READY.
- El pipeline con **modelos falsos** (sin GPU) en la integración continua.
- Una prueba real en la 1660, opcional y marcada `gpu`: la profundidad sale con la forma correcta.

### Terminado cuando
El administrador sube las fotos de un recinto por zona, ve su mapa de profundidad y sus máscaras, y el endpoint del SRS §5 deja de responder 501.

---

## Sprint 6 · Embedding Match y render de vista previa (pasos 3 y 4) + cola + caché

### Tablas
- `AI_RENDER_CACHE` tal cual: `id`, `quotation_id`, `selected_items_json`, `rendered_image_url`, `generation_time_ms` (SRS §4).
  - El SRS pone `quotation_id` como FK, pero el contrato de render no lo trae: ⚠ P-26.
  - Clave de caché: hash de (foto + insumos ordenados + luz + nivel) dentro de `selected_items_json`.
- `DECORATION_CATALOG`: embeddings de cada insumo (⚠ P-27; columna `embedding` con pgvector, o un archivo en el almacenamiento).

### Endpoints
- **`POST /api/v1/ai/render-decoration`** con el contrato **exacto** del SRS §5:
  - `location_photo_id` (uuid)
  - `selected_decoration_ids` (string[])
  - `lighting_preset` (WARM/AMBER/RGB_PARTY/NATURAL_DAY)

  Hoy responde 501. La forma de la respuesta no está en el SRS: ⚠ P-25. Propuesta: `200` con la imagen si sale en caché o en menos de ~6 s, si no `202` con un id para consultar.
- `GET /api/v1/ai/renders/{id}`: estado, URL y tiempo.

### Pipeline (SRS §2.3)
- **Paso 3 · Embedding Match:**
  - Cada `texture_sample_url` del catálogo se procesa al dar de alta el insumo: embedding CLIP/SigLIP y parche de textura.
  - En el render se toman los parches de los insumos elegidos (por ejemplo, "mantel velvet azul + plato dorado").
- **Paso 4 · Inpainting condicional:** SDXL + **ControlNet Depth** (mapa del paso 1) + **IP-Adapter** (parches del paso 3), con inpainting **solo dentro de las máscaras** del paso 2, para respetar la arquitectura (SRS §1.1, §2.3).
- La luz (`lighting_preset`) se traduce a la descripción de la escena y al tono.

### Reglas
- La caché evita volver a procesar en la GPU (SRS §4 AI_RENDER_CACHE): la misma combinación devuelve la imagen guardada.
- Límite de renders por tenant y por minuto para proteger el costo de la GPU (⚠ P-32).

### Pruebas
- **Contrato del SRS §5** en el OpenAPI (ya existe una prueba) más las respuestas nuevas.
- Caché: la segunda llamada no llega a la GPU. Validación de ids ajenos. Aislamiento.
- **Benchmark de la vista previa** (ver sección 3) en la GPU de la nube.

### Terminado cuando
Se pide un render con el contrato del SRS, la vista previa sale en **menos de 4.0 s (p95, con el worker tibio)** y la misma combinación se sirve desde la caché.

---

## Sprint 7 · Visualizador A05 y alta calidad (paso 5)

### Pipeline (SRS §2.3)
- **Paso 5 · Upscaling 2K/4K** con Real-ESRGAN (BSD-3), solo en el nivel **alta calidad**.
- Corre asíncrono, con progreso por pasos que el cliente consulta.

### Endpoints
- `POST /api/v1/ai/render-decoration` con el nivel `PREVIEW` o `HIGH` (⚠ P-25/P-23; es un campo extra sobre el contrato del SRS).
- `GET /api/v1/ai/renders/{id}` con el progreso.
- `POST /api/v1/quotations/{id}/renders/{render_id}`: adjuntar un render a la cotización (SRS §2.4 paso 4: "adjuntarla a la cotización formal en PDF").

### Pantallas
- **A05 Ambientación IA** (SRS §2.4 y Op §3.2):
  - Recinto y zona (Mesas / Pista / Entrada / Jardín ⚠ P-28) y "Cámara" (foto de la zona).
  - Panel de capas con el catálogo por categoría, igual que en SRS §2.2.
  - Botones "Vista previa rápida (≈3 s)" y "Generar render en alta calidad", con barra de progreso.
  - **Slider antes/después** "Foto real vacía" vs "Render IA" (SRS §2.4 paso 4, Op §3.2 paso 4).
  - Renders de la sesión.
  - **"Guardar combinación"**: la guarda en `LEADS.ambiance_preferences` con la forma de P-19.
  - **"Adjuntar a cotización"**.
  - "Enviar por WhatsApp" aparece deshabilitado hasta la Fase 3.
  - **Leyenda "Representación ilustrativa generada con IA"** sobre cada render (DEC).
- El aviso de impacto en la cotización al cambiar insumos (SRS §2.4 paso 2) se calcula con el motor de la Fase 1.

### Pruebas
- E2E de A05 con un **pipeline falso** que devuelve una imagen fija: zona, capas, vista previa, slider, guardar y adjuntar.
- Progreso de la alta calidad.

### Terminado cuando
El ejecutivo arma una combinación en A05, ve la vista previa en vivo, compara con el slider, genera la alta calidad 2K/4K, la guarda en el lead y la adjunta a la cotización.

---

## Sprint 8 · Renders en el PDF, calidad, desempeño y cierre

### Alcance
- **Renders en el PDF de la cotización**, con la leyenda (Op §2.2 "con las fotos renderizadas de la ambientación"; DEC).
- **A03, "Montajes de catálogo seleccionados":** miniaturas de los renders guardados.
- **Fidelidad** (Op §4 "alta concordancia"; SRS §1.1 "sin alterar la arquitectura real"):
  - **Métrica:** SSIM entre la foto vacía y el render **fuera de las máscaras**. La meta (≥ 0.9, a calibrar) muestra que muros, ventanas y techo no cambiaron.
  - **Revisión humana:** un set de 20 combinaciones, aprobado por MrM.
- **Desempeño:** warm-up al desplegar, ajuste fino (fp16, `torch.compile` o TensorRT si hace falta), tablero de tiempos y alarma si el p95 pasa de 4.0 s.
- **Costo:** medición de los segundos de GPU por render y reporte por tenant.

### Pruebas
- Prueba de punta a punta: subir la foto → render → adjuntar → PDF con imagen y leyenda.
- Benchmark final de la sección 3.
- Revisión de la fidelidad.

### Terminado cuando
Se cumplen los dos criterios de calidad del Op §4 que toca esta fase, render < 4.0 s y alta fidelidad, con números medidos, y se cierra la Fase 2.

---

## 3. Cómo se mide y se prueba la meta de < 4.0 s (Op §4, SRS §2.4)

| Aspecto | Definición |
|---|---|
| **Qué se mide** | Vista previa, del lado del servidor: desde que `POST /ai/render-decoration` recibe la petición hasta que la imagen está guardada con su URL. Se guarda en `generation_time_ms` (SRS §4); además se registra el tiempo total que ve el cliente |
| **Condiciones** | Worker **tibio** (modelos ya cargados); la foto ya pre-procesada (SRS §2.4 paso 1); sin caché. Los aciertos de caché y los cold starts se reportan **aparte** (el cold start no cuenta para la meta, pero se mide y se reporta) |
| **Muestra** | Script `services/ai-pipeline/bench/` con **50 renders**: 3 fotos (una por zona) × combinaciones de 3 a 6 insumos × los 4 `lighting_preset` |
| **Criterio** | **p95 < 4.0 s** y p50 < 3.0 s en la GPU elegida (P-22). Si no se cumple, el sprint no está terminado |
| **Cuándo** | Al cerrar los Sprints 6 y 8, y en cada cambio de modelo. El reporte va a `docs/AVANCE.md` |
| **En la integración continua** | Sin GPU: un pipeline falso con latencia simulada prueba que la cola, la caché y los tiempos se registran bien |

---

## 4. Pendientes para MrM (también en DEC)
| # | Tema | Propuesta |
|---|---|---|
| **P-22** | Dónde corre la GPU | Opción **A** (serverless, RTX 4090/L40S, worker tibio en horario); la 1660 solo para desarrollo |
| P-23 | Modelo para la vista previa | **SDXL-Lightning o Turbo** (SDXL destilado, de 4 a 8 pasos) para la vista previa, y SDXL completo para alta calidad. Sigue siendo la familia SDXL del SRS §2.3; sin esto no se llega a < 4 s |
| P-24 | Almacenamiento de imágenes | MinIO (S3) en desarrollo; en producción, un S3 compatible (Cloudflare R2 o AWS S3) |
| P-25 | Respuesta de `/ai/render-decoration` (el SRS solo define la entrada) | `200` con la imagen si sale en caché o en menos de ~6 s, si no `202` con id; `GET /ai/renders/{id}`. Nivel `PREVIEW` o `HIGH` como campo extra opcional |
| P-26 | `AI_RENDER_CACHE.quotation_id` (FK del SRS) contra un render sin cotización | `quotation_id` opcional en la petición (campo extra) y FK que puede quedar vacía hasta adjuntar el render a una cotización |
| P-27 | Columnas extra | `LOCATION_PHOTOS`: `segmentation_url`, `label`, `status`, `tenant_id`. `DECORATION_CATALOG`: `embedding` (pgvector) |
| P-28 | "Jardines y Zonas Exteriores" (SRS §2.1, A05 "Jardín") contra `area_type` MESAS/ENTRADA/PISTA (SRS §4) | Agregar **`JARDIN`** al enum, como se hizo con las etapas del CRM (los tres valores del SRS existen tal cual) |
| P-29 | Quién sube fotos | Fase 2: ADMIN y SALES. Los clientes (SRS §2.1), cuando exista el portal del anfitrión |
| P-30 | Archivos aceptados | JPEG, PNG o WebP; máx. 25 MB; lado corto ≥ 1024 px; se quita el GPS del EXIF |
| P-31 | Modelos y licencias (SaaS comercial) | Depth Anything V2 **Small** (Apache-2.0), Grounding DINO y SAM 2 (Apache-2.0), CLIP/SigLIP, SDXL + ControlNet Depth SDXL + IP-Adapter (OpenRAIL++/Apache), Real-ESRGAN (BSD-3). Se evitan las variantes no comerciales |
| P-32 | Límite de uso | Tope de renders por tenant al mes y por minuto, configurable, para controlar el costo de la GPU |
