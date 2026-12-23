# Avance · Fase 1

| Sprint | Estado |
|---|---|
| 1 · Base, multi-tenant y CRM Kanban | ✅ Aprobado por MrM (04/11/2026) |
| 2 · Ficha del lead, catálogo y recintos | ✅ Aprobado por MrM (05/11/2026) |
| 3 · Motor de reglas y cotizador | ✅ Aprobado por MrM (05/11/2026) |
| **4 · PDF, cierre comercial y dashboard** | **Terminado; espera la revisión de MrM. Con él se cierra la Fase 1** |

Plan: `docs/PLAN_FASE1.md` · Decisiones: `docs/DECISIONES.md` · Sprints de 1 semana (DEC).

## Roadmap · sin sprint asignado
- **Búsqueda global** (barra superior): sigue deshabilitada ("próximamente"). Queda en el roadmap y no entra en el Sprint 11 (DECISIONES, 21/11/2026). Mientras tanto se busca con "Buscar prospecto" del CRM y el buscador del catálogo.

## Fase 4 · Croquis 2D y pase QR en la puerta (23/12/2026) · espera la revisión de MrM
Diseño: `docs/FASE4_DISENO.md`. Decisiones y preguntas: DECISIONES, "Fase 4 · Croquis 2D y puerta".

- **Croquis B02:** plano a la escala del recinto, con aviso de pasillo estrecho, deshacer, asignación por grupo y guardado automático.
- **App de recepción (D01-D03):** valida sin internet la imagen del pase que sale por WhatsApp, admite a las familias por partes, rechaza el pase usado y manda las entradas cuando vuelve la red.
- **B01 y A10:** llegadas en vivo y asistencia ya capturada al cerrar.
- **Falta probar en teléfonos reales.** La app se probó en su versión web, con una cámara simulada. El código se empaqueta para Android, pero todavía no se genera la app instalable.
- Capturas: `docs/capturas/fase4/`.

## Fase 3 · Sprint 11b · Cierre A10, encuesta C05, cancelación y borrado a 90 días (22/12/2026) · espera la revisión de MrM
Con este sprint queda implementado todo el alcance de la Fase 3 (PLAN_FASE3 §10). Decisiones: DECISIONES, "Implementación del Sprint 11b".

Verificado en la app real (`verify-salon-studio`, base recién sembrada):
- **Cancelación:** evento a 60 días con $133,966.08 pagados → 50 %, $66,983.04. El aviso llegó al WhatsApp simulado del anfitrión, el calendario muestra la fecha disponible y el reembolso se registró en A06.
- **Cierre:** 100 contratados, 105 con tolerancia, 108 asistentes → 3 excedentes ($3,450.00) más 2 h de barra libre ($9,600.00) e IVA = $15,138.00.
- **Encuesta:** programada a las 10:00 del día siguiente; el anfitrión y un invitado confirmado la contestaron por WhatsApp y sus calificaciones y comentarios se ven en A10.
- **Borrado:** con la fecha 95 días atrás se borraron los teléfonos, el comentario y la conversación del invitado; quedaron los nombres y las calificaciones. El borrado de alergias lo cubre pytest.
- Capturas: `docs/capturas/sprint11b/`.

## Fase 3 · Sprint 10 · Bot comercial, A03 Conversación, envíos y B04 (20/11/2026) · en curso

### Render con y sin 5 conversaciones del bot (GTX 1660, 6 GB, mismo equipo)
`services/ai-pipeline/scripts/medir_bot_render.py` corre 1 render de calentamiento, 3 sin carga y 3 con 5 conversaciones continuas del bot (`services/whatsapp-broker/scripts/carga_llm.py continua 5`), todos con la misma foto (`mesas/prueba-mesas.jpg`). El reporte queda en `datos/reportes/carga/render_con_bot.json`.

| Render | Total (s) | Difusión (s) |
|---|---|---|
| Sin carga 1 / 2 / 3 | 2117 / 2051 / 1990 | 2068 / 2006 / 1952 |
| Con carga 1 / 2 / 3 | 5464 / 5459 / **1915** | 5318 / 5325 / 1881 |

- El reporte calcula las medianas en 2051 s sin carga y 5459 s con carga, y de ahí un "frenado" de 166%. **Ese número no mide al bot.** Durante los renders 1 y 2 con carga quedaban unos 2 GB de RAM libre de 15.9 GB, y el equipo usaba el disco como memoria: dentro de un mismo render, cada paso pasó de unos 45 s a 180-275 s. Antes del render 3 se cerraron apps ajenas (3.1 GB libres) y ese render, con el bot todavía activo, tardó 1915 s, lo mismo que sin carga.
- **Estado de la medición: inferido con 1 corrida sin swap.** La RAM del host es el límite. Con swap, el número mide el disco, no el bot.
- Conclusión (inferida con n=1 en la condición limpia): con RAM suficiente, el bot no frena el render de forma visible en este equipo. El cuello de botella es la RAM del host (WSL usa unos 6.4 GB), no la competencia por la GPU.
- El bot durante la carga dio 1518 respuestas, con una mediana de 27.8 s y un p95 de 38.3 s. Ese tiempo incluye el render en paralelo y el swap.
- La meta del render < 4.0 s (Operativo §4) sigue **PENDIENTE**: en la GTX 1660, con la descarga a CPU, un render tarda unos 34 min. Esto describe el equipo local, no un servidor con GPU (DEC 06/11/2026).

### Verificación en la app real (20/11/2026, skill `verify-salon-studio`, web 3011 / API 8011 / broker 8014, datos del seed)
- **Simulador (C01/C01b):** con un teléfono nuevo, "Hola" recibe el saludo comercial; "¿Cuántas personas caben en el Salón Gran Imperial?" responde "Recinto: Salón Gran Imperial…"; la boda de 250 personas del 20/03/2027 con 400 mil ofrece los dos recintos; el botón "Apartar Salón Gran I" contesta "Te aparté … por 48 horas". En la API el lead quedó en `QUALIFIED`.
- **A03 Conversación:** Tomar conversación → mensaje de Mariana → Devolver al bot. En `GET …/conversation` aparecen `CONTACT`, `BOT` y `AGENT` ("Mariana Garza"); el modo pasa de `HUMAN` a `BOT`.
- **A06 Enviar por WhatsApp:** a un lead que no escribió en las últimas 24 h, la app lo rechaza ("solo se pueden mandar plantillas aprobadas"). Después de que Ana Paula escribió desde el simulador, el PDF salió con el enlace a B04.
- **B04:** cumple con el mockup `B04-propuesta-pago` en estructura (encabezado, datos, desglose, totales, 3 hitos, términos y barra fija). Las diferencias ya estaban decididas: pago `MANUAL` en vez de tarjeta/SPEI/OXXO (DEC 14/11), y la ambientación solo aparece si la cotización tiene renders. Se corrigió "Boda diseñado" (ahora dice "Boda: celebración diseñada…"). Al aceptar, la fecha queda apartada 48 h; con el anticipo registrado en A06 el lead pasó a `WON` y el bot mandó el acceso del anfitrión, enmascarado (`•••`) en el historial.
- **Reenviar acceso (ADMIN):** responde "Se mandó un acceso nuevo por WhatsApp; el anterior ya no sirve."
- **Pendiente de revisión:** con el proveedor SIMULADOR nadie puede obtener el enlace del anfitrión. El proveedor no envía nada y el historial, que es lo que muestran A03 y el teléfono simulado, lo guarda enmascarado. Por eso la página `/anfitrion/acceso/<token>` no se pudo abrir de punta a punta en la demo; la cubren las pruebas de pytest.
- Evidencia: `docs/capturas/sprint10/` (`B04-propuesta-aceptada.png`, `A03-conversacion.png`, `C01-simulador.png`) y los registros en `.verify-run/`.

### Pruebas
- core-api: **197/197** (se arregló el orden no determinista de `test_a03_tomar_escribir_y_devolver_al_bot`). Broker: **44/44**.
- Playwright: **19 pasan, 1 omitida** (el pipeline de IA no está arriba). Se corrigieron dos pruebas: el seed ahora pone citas relativas a hoy, porque las de fecha fija ya habían pasado, y el botón "Enviar por WhatsApp" de A06 ya se espera habilitado.

## Fase 3 · Sprint 9 · Broker, simulador, LLM y RAG, A04 (14/11/2026) · ✅ Aprobado por MrM (14/11/2026)
Plan: `docs/PLAN_FASE3.md` (aprobado el 14/11/2026, P-38 a P-47). Decisiones de diseño: DECISIONES, "Diseño del Sprint 9".

**Hecho**
- **whatsapp-broker** (P-38): `POST/GET /api/v1/webhooks/whatsapp` con firma `X-Hub-Signature-256` sobre el cuerpo crudo, idempotencia por `message_id`, alta de Meta (`hub.challenge`), estados de entrega, cola en Redis con 5 reintentos y cola de fallidos.
- **Proveedor intercambiable** (P-39): SIMULADOR y META_CLOUD (Graph API; credenciales por salón cifradas en `/plataforma/whatsapp`, "Probar conexión" que sincroniza plantillas), ventana de 24 h, plantillas aprobadas y consumo contra `max_whatsapp_month` (429 `QUOTA_EXCEEDED`).
- **LLM y RAG** (P-40): Ollama `qwen3.5:4b` en GPU y `qwen3.5:2b` en CPU con render en curso; interfaz NUBE compatible con OpenAI (solo la interfaz); `bge-m3` en pgvector filtrado por salón; guardarrailes: sin datos → asesor, cualquier monto → asesor, el texto del cliente no es instrucción, cada turno queda en `bot_turns`.
- **A04 Calendario** (mockup Stitch): vista salones y vista mes, apartados de 48 h con anticipo requerido y ejecutivo, "Registrar anticipo y confirmar" y "Liberar fecha".
- **Simulador** en el portal con las burbujas de C01-C05; pasa por el mismo webhook firmado. `WHATSAPP_SIMULATOR=1` fuera de `development`/`test` impide arrancar al core-api y al broker (prueba).
- **Security-review del broker** y sus correcciones (ver DECISIONES).
- Capturas: `docs/capturas/sprint9/A04-calendario.png` y `simulador-whatsapp.png`.

**Prueba de carga (GTX 1660 de 6 GB, 16 GB de RAM con ~0.5 GB libres con Docker)**
- La RAM **no alcanza** para dejar calientes el 4B en GPU y el 2B en CPU mientras hay render: SDXL con offload ya deja la PC con 0.2-0.7 GB libres. Por lo tanto (MrM 14/11/2026): **mientras hay render, solo el 2B en CPU**; el 4B se suelta de la VRAM a los 60 s de su última respuesta.
- Con un render real en curso: **1 conversación** en CPU → 6.3 s por respuesta (4.5 s sin render); **5 conversaciones simultáneas** → mediana 22.6 s, p95 28.8 s, 0 errores (15 de 15 respuestas). El render terminó sus pasadas sin fallar, pero en la ventana de la prueba no estaba difundiendo, así que **no hay una medición limpia** del efecto del bot sobre el render; la referencia del render solo es de 30-37 s por paso (con mucha variación por la RAM).
- Umbral del RAG calibrado con bge-m3 real: 0.44 (preguntas del salón ≥ 0.449, ajenas ≤ 0.431; margen estrecho).

**Pruebas:** core-api 172, broker 24, ai-pipeline 113 (+1 omitida), Playwright 18 (+1 omitida sin ai-pipeline). Playwright levanta un broker de pruebas con `E2E_FAKE_LLM`.

**Pendiente / desviaciones**
- Elegir el LLM desde "Procesamiento IA" pasa al Sprint 10 (hoy por `LLM_PROVIDER`).
- Con 5 conversaciones simultáneas durante un render, 23-29 s por respuesta es lento para WhatsApp. Opciones para decidir: NUBE (P-40) en horas pico, o una GPU dedicada en producción.
- Atajos marcados en el código: límites por contacto y sincronización del RAG en memoria (pasar a Redis con varias réplicas); Fernet sin rotación.

## Paso 0 · Seguridad de la sesión antes de la Fase 3 (12/11/2026) ✅
- **Sesión en cookie httpOnly + SameSite=Strict + CSRF** (doble envío firmado). La web llama a `/api/v1` en su mismo origen (proxy de Next con `CORE_API_URL`) y nunca ve el JWT. Bearer solo para clientes nativos (`X-Client-Type: native`). Cerrar sesión revoca los tokens (`session_version`).
- **TOTP obligatorio para el PLATFORM_OWNER**: activación con QR en `/plataforma`, código en el login y 10 códigos de respaldo de un solo uso. Migración `0020`.
- **Security-review** (auth, módulos y `/plataforma`) y correcciones: límite de fallos en el login y en el TOTP, `FOR UPDATE` en el segundo paso, sin enumeración por tiempo, bcrypt de 72 bytes, claims obligatorios, pista de RunPod con 4 caracteres, `/api/v1/internal` fuera de la web, encabezados de seguridad y CORS acotado. Quedan para producción: CSP con nonce y límite en Redis (DECISIONES).
- **Pruebas (12/11/2026):** core-api 155 + 5 nuevas de límites (todas en verde), ai-pipeline 113 (+1 omitida), broker 3, Playwright 16 (+1 omitida sin ai-pipeline). La prueba de fotos necesita `docker compose up -d storage redis`.
- **Modelo local medido** (Plan Fase 3 §5.1): qwen3.5:4b 1.7 s en GPU; qwen3.5:2b 4.5 s en CPU; los dos llaman bien la herramienta de precio.
- **Siguiente:** `docs/PLAN_FASE3.md` y `docs/GUIA_WHATSAPP.md`, en revisión de MrM. **El Sprint 9 no empieza sin su OK.**

## ⏸ Calidad del render IA en pausa (12/11/2026, MrM)
SDXL sigue como motor del producto; P-36 (FLUX.2 klein) y P-37 (clic en la mesa) aprobadas pero **sin integrar**. Sin Kaggle. Pendiente para retomarlo (detalle en DECISIONES, 12/11/2026): pasos 4-6 del plan de métodos de edición, las 8 máscaras dudosas de `eval_fijo/ref_revisar.json`, ronda 4 de Reestilizar, fallas L1/L2 y la forma de medir el color. Sigue: Paso 0 (seguridad de la sesión) y el plan de la Fase 3 (`docs/PLAN_FASE3.md`).

## Fase 2 · Motor de Ingesta Visual & Renderizado IA (`docs/PLAN_FASE2.md`)
| Sprint | Estado |
|---|---|
| Fase 1 completa y corrección de zona horaria | ✅ Aprobadas por MrM (06/11/2026) |
| 5 · Módulos contratables, procesamiento IA intercambiable, almacenamiento y fotos por zona | ✅ Aprobado por MrM (06/11/2026), con P-33 |
| Máscaras v2 (antes del Sprint 6) | ✅ Aprobadas por MrM (06/11/2026), con P-34 aplicado |
| 6 · Embedding Match, render de vista previa, cola y caché | ✅ Aprobado por MrM en lo técnico (06/11/2026); la calidad se corrigió al inicio del Sprint 7 |
| 7 · Calidad del render, vajilla por instancia, A05, alta calidad 2K/4K y centros de mesa (P-35) | Revisado por MrM; la fidelidad pasó al reporte de investigación |
| Reporte de fidelidad: "borrar, componer y armonizar" (cambios 1-8) | Revisado por MrM: veredicto y bake-off (06/11/2026) |
| **Alinear con los documentos + bake-off gratis (encargo del 07/11/2026, fases 1-5)** | **Terminado; espera la decisión de MrM. Ningún motor nuevo integrado** |

---

## Encargo del 07/11/2026 · Vestir / Reestilizar y bake-off gratis (`docs/BAKEOFF_MOTORES.md`)
- **Alineación:**
  - Rumbo de MrM en `docs/DECISIONES.md` (fila 07/11/2026).
  - Capas y zonas en `docs/ESPEC_AMBIENTACION.md`.
  - A09 pide "zona vacía o con distribución base" y marca "Mesa montada (modo Reestilizar)" cuando hay piezas con confianza ≥ 0.45.
  - Sillas por defecto: generación del Sprint 7 con ControlNet Depth.
  - Vocabulario MESAS ampliado: copa, cubierteria, servilleta, camino y centro, con filtros de sentido común.
- **Fotos de prueba:** `salon-base-01` (Vestir) y `salon-interior-01` (Reestilizar).
  - Se escalaron ×4 con Real-ESRGAN para cumplir P-30 (lado corto ≥ 1024).
  - Se subieron a "Jardín Principal", zona MESAS.
  - Detección revisada mirando los overlays.
- **Catálogo demo:** 4 muestras con licencia libre (`docs/CATALOGO_DEMO_FUENTES.md`).
- **Motor a (pipeline SDXL), cambios:**
  - Causa de las sillas gris-azul: el objetivo de color era el gris del fondo del recorte; corregido con su prueba.
  - Modo Vestir (`setting.py`, items con `mode: "SET"`): un lugar por silla a escala.
  - Zoom por objeto (`RENDER_ZOOM`) e IP-Adapter Plus (`RENDER_IP_PLUS`).
  - En Reestilizar, el centro de mesa nuevo borra el existente.
  - "Cubertería" se reconoce como cubierto.
- **Bake-off:**
  - Arnés `scripts/bakeoff.py` y notebook de Kaggle (dataset privado, T4 gratis, token nunca impreso ni en el notebook).
  - Resultados mirados y medidos en `docs/BAKEOFF_MOTORES.md`.
  - Recomendación **exploratoria**: FLUX.2 [klein] 4B en los dos modos (Qwen segundo en Reestilizar). SDXL se queda como opción del SRS y respaldo.
  - Revisión del agente mle-reviewer: no concluyente con 2 fotos y 1 semilla; falta la revisión a ciegas de MrM y 3 semillas.
- **GPU:**
  - Kaggle ≈ 1.5 h de la cuota gratuita.
  - GTX 1660: 1.96 h (68 min Vestir, 50 min Reestilizar: el zoom por objeto multiplica las pasadas).
- **Pendiente** (en DECISIONES):
  - Core-api todavía no manda `mode: "SET"` (Vestir) al render.
  - Los 3 defectos medidos del modo Vestir de SDXL siguen abiertos.
  - Medidas de sillas sin calibrar para estas fotos.

---

## Reporte de fidelidad · borrar, componer y armonizar (`docs/INVESTIGACION_FIDELIDAD_RENDERS.md`)

Decisiones de MrM y extensiones del SRS §2.3 en `docs/DECISIONES.md`. Cada cambio se verificó con "Prueba mesas" (WARM, vista previa, GTX 1660) **mirando el render**, en el orden del reporte. Tiras y acercamientos en `datos/reportes/renders/` (fuera de git: foto de un cliente): `cmp-cambios.jpg` (foto → Sprint 7 → cambio 1 … final), `cmp-cambios-mesa.jpg` (acercamiento), `prueba-mesas-final-4luces.jpg` (los 4 presets) y un `cmp-cN*.jpg` por cambio.

| Cambio | Lo que se ve en el render (antes → después) | Tiempo total |
|---|---|---|
| Antes (Sprint 7, tira revisada por MrM) | Sillas con la silueta Chiavari vieja, las de la derecha fundidas con el follaje; mantel con textura de "borra" y borde dentado; restos de los platos viejos detrás de las copas; copas cortadas | 231 s |
| 1 · copas fuera del inpainting, fondo original fuera de la silueta | Copas enteras (ya no cortadas); servilletas y cubiertos sin halo; seto y pasto idénticos a la foto. Quedaba el plato viejo detrás de las copas y las sillas de la derecha con el respaldo cortado en recto (el fondo pegado recortaba lo que salía de la silueta vieja: lo arregla el cambio 3) | 237 s |
| 2 · borrado previo (LaMa) y profundidad limpia | La foto limpia quita bien las 13 sillas (seto y pasto rellenos, la mesa y sus patas en X intactas). Sin la silla vieja en la profundidad desaparecen los fantasmas Chiavari, pero las sillas salían débiles: patas y asientos que se deshacían en el pasto | 262 s |
| 3 · unión de siluetas + ControlNet Union ProMax (bordes + profundidad) | La forma ya es la Crossback del catálogo y el respaldo cabe completo, pero a fuerza completa SDXL las dibujaba planas, color óxido, casi como trazo; una silla duplicada en el borde derecho | 319 s |
| 4 · componer y armonizar (recorte real + denoise 0.45) | **Las sillas ya son la del catálogo** (respaldo en X, asiento de rattan, patas curvas). El detector daba una sola caja para la fila derecha: con una segunda pasada con zoom se pasó de 5 a ~9 sillas. Límites: todas miran a la cámara (la foto del catálogo es una sola vista) y casi no dan sombra en el pasto | 400–411 s |
| 6 · copas con matting (ViTMatte) | Las 18 copas con alfa (ninguna cayó al respaldo): a través del cristal se ven el mantel y el plato nuevos, sin restos del plato blanco viejo, con el borde de la copa original | (mismo render) |
| 7 · mantel estilo ZeST + detalle + borde liso | Tela lisa terracota con pliegues suaves en la caída frontal y bordes rectos (sin "borra" ni serrucho). Hubo que ajustar: el gris de partida con el brillo de la tela del catálogo (salía salmón), no medir el color sobre los platos (los teñía) y usar la cubierta completa (quedaban bloques rojos donde estaban los respaldos viejos) | 461 s |
| 5 · métricas por objeto | Ver abajo | +~30 s |
| 8 · fotos vacías y espacio libre | A09 marca "Mesa montada" y recomienda la foto vacía. En "Prueba mesas" (mesa montada) el centro de mesa se pintaba como una mancha dorada en el borde; ahora la franja se calcula sobre toda la cubierta y el render dice `NO_SPACE`: "sube una foto de la mesa vacía" | 511 s |
| **Final (los 4 presets)** | WARM 509 s · AMBER 482 s · RGB_PARTY 490 s · NATURAL_DAY 493 s. Mismas sillas, mantel y copas en las 4 luces; la luz cambia toda la escena | ~8 min |

**Lo que todavía se ve mal en el final** (para la revisión): las sillas miran todas a la cámara (no a la mesa); en la fila derecha hay ~3 sillas donde la foto tiene 5; casi sin sombra al pasto; en la esquina izquierda de la mesa el travesaño del respaldo de la silla de enfrente cruza la mesa con un tono rojizo; una mancha borrosa en el pasto del borde derecho (resto del borrado de LaMa). El tiempo en la GTX 1660 subió de ~4 a ~8.5 min por las pasadas nuevas (borrado, sillas, mantel, matting, métricas).

**Métricas (cambio 5) y calibración.** `scripts/calibrar.py` sobre 19 imágenes de "Prueba mesas" (la foto y 18 renders de los Sprints 6-7 y de los cambios) → 163 recortes de sillas etiquetados a ojo (32 bien, 89 mal, 42 no eran una silla), en `datos/calidad/` (medidas, etiquetas, hojas de recortes, umbrales).
- **Identidad**: un objeto pasa con SigLIP ≥ 0.743 o DINOv2 ≥ 0.626 → 85 % de acierto (siempre "mal" daría 74 %); deja pasar 2 de 89 sillas malas y rechaza 15 de 32 buenas (sobre todo sillas del fondo, que solo enseñan el respaldo). Un render se marca si falla alguna de sus 2 sillas más visibles o más de la mitad de las medibles.
- **Geometría** (respaldo cortado y área): sin calibrar (faltan siluetas etiquetadas). Al re-segmentar sillas encimadas el detector no las aísla; con IoU < 0.5 la medida es "no medible" en vez de fallar. En el render final, las 2 sillas de enfrente pasan (SigLIP 0.83 y 0.79, sin corte arriba) y las 7 encimadas son "no medibles".
- **Fondo (LPIPS/SSIM)**: por construcción del cambio 1, fuera de lo que se tocó el render es la foto con la luz del preset pixel por pixel (LPIPS 0.0, SSIM 1.0). En el set no hubo fondos dañados con qué calibrar.
- **Textura del mantel**: en el set no separó la "borra" (72 %, peor que siempre "mal"); queda informativa. En el final da 2.31 midiendo solo tela.
- **Armonía con libcom**: no se instaló (ver DECISIONES); pendiente.
- Lo que sigue marcando los renders finales es la **escala de los platos** (0.53 y 1.29): desde el matting, los platos que se ven a través de las copas confunden su re-detección. Por eso `checks_ok` queda en falso y el render no se adjuntaría solo.

**Pruebas:** ai-pipeline 88 + 1 real en GPU (nuevas: borrado solo dentro de la máscara, recorte con huecos, silla apoyada en el piso o desde arriba con la mesa delante, bordes, espacio libre para el centro, respaldo cortado, regla de las sillas visibles, fondo intacto/cambiado, textura); core-api 144 (A09: mesa montada); Playwright 16/16.

---

## Sprint 7 · calidad del render, vajilla por instancia, A05 y alta calidad (SRS §2.3 pasos 3-5, §2.4)

### 1. Calidad del render (revisión de MrM del Sprint 6; DEC 06/11/2026)
- **Causa principal de las alucinaciones:** las fotos de textura del demo (A08) son escenas completas (el mantel trae copas con bebida ámbar y flores; el plato, flores y velas; la silla es una captura de pantalla) y el IP-Adapter las copiaba. Ahora el paso 3 recorta **solo el insumo** (objeto sobre gris neutro o muestra limpia del material) y guarda su color (`texture_color`, migración 0019).
- Prompt negativo (comida, bebida, flores, frutas, objetos extra) con CFG 1.5; vajilla vacía.
- Material constante: texto con material y color del catálogo + verificación del color en cada preset (corrige el tono si se sale de la tolerancia).
- Forma nueva (profundidad difuminada dentro de lo que se reemplaza), mantel con caída, luz global por preset y costuras difuminadas.
- Guía para el salón: `docs/GUIA_FOTOS_CATALOGO.md`.

### 2. Vajilla por instancia (revisión de MrM de la tira de calidad)
La vajilla salía como dos charolas gigantes y se perdían platos, servilletas, cubiertos y copas. Ahora cada pieza se detecta y se clasifica por la frase de Grounding DINO (en "Prueba mesas": **7 platos, 6 servilletas, 6 cubiertos y 18 copas**); cada plato recibe la muestra del catálogo por homografía sobre su elipse, con un anillo suave de sombras; lo no elegido se conserva encima y el mantel nunca borra la vajilla. Verificaciones nuevas: **conteo** (±1) y **escala** (±25 %); si fallan, el render se marca y no se adjunta solo.

Tres ajustes salieron de las corridas reales (cada uno lo detectaron las verificaciones):
1. El anillo con la textura del plato "alargaba" los platos (+20 %, borde doble) → el anillo va sin textura.
2. La escala con la máscara de SAM no era comparable (en la foto toma el plato base; en el render, el plato de encima) → se mide con la caja del detector en ambos.
3. Halo blanco y restos de los platos viejos detrás de las copas transparentes → en cubiertos y copas se quitan las zonas sólidas que son la mesa o el plato viejo.

**"Prueba mesas", vista previa, GTX 1660** (silla Crossback + mantel Velvet Terracota + plato con filo dorado):

| Luz | Tiempo total | Color silla / mantel (tolerancia 12) | Platos (foto → render) | Escala de cada plato | Resultado |
|---|---|---|---|---|---|
| WARM | 231 s | 5.5 / 4.0 | 7 → 9 | 0.84 – 1.00 | ⚠ marcado (conteo) |
| AMBER | 238 s | 8.7 / 9.3 | 7 → 10 | 0.86 – 1.01 | ⚠ marcado (conteo) |
| RGB_PARTY | 229 s | 10.8 / 6.7 | 7 → 9 | 0.81 – 0.95 | ⚠ marcado (conteo) |
| NATURAL_DAY | 234 s | 4.4 / 2.8 | 7 → 8 | 0.82 – 1.00 | ✅ |

- Los platos de más que cuenta el detector en tres presets son **restos blancos de platos viejos detrás de las copas transparentes del centro** (donde además algunas copas se ven cortadas). Es justo lo que la verificación debe atrapar: esos renders salen con aviso `TABLEWARE_MISMATCH` y no se adjuntan solos. Ver "Para revisar".
- Fuera de las máscaras la diferencia media contra la foto con la luz del preset es 4.0–4.3 (ruido de compresión JPEG en el follaje; con modelos falsos y sin JPEG es 0).
- Tira y acercamiento: `datos/reportes/renders/prueba-mesas-vajilla-luces.jpg` y `zoom-vajilla-warm.jpg` (fuera de git: foto de un cliente).

### 3. Alta calidad (paso 5) y centros de mesa (P-35)
- Nivel `HIGH`: SDXL completo (24 pasos, CFG 5) + Real-ESRGAN ×4 → 4K (lado largo 4096) y 2K. **"Prueba mesas" WARM con los 3 insumos + "Centro de mesa Imperial Alto": 929 s en la GTX 1660** (difusión 905 s, escalado 10 s); color OK (el mantel se corrigió de 13.5 a 3.0), **vajilla 7 → 7 platos, escala 0.79–0.99 ✅**. Archivo: `datos/reportes/renders/prueba-mesas-alta-luces.jpg`.
- En esa foto el centro de la mesa tiene 18 copas que se conservan, así que la zona de colocación del centro de mesa queda casi toda ocupada y **el arreglo no se ve**. Ver "Para revisar".
- Avance en vivo (`progress`) por el callback firmado; la barra de A05 lo muestra.

### 4. A05 Ambientación IA (`/ambientacion`, mockup A05)
Recinto, zona y cámara; capas por categoría (mantelería, sillas, vajilla, centros de mesa, iluminación); vista previa y alta calidad con barra de avance; slider antes/después con la leyenda "Representación ilustrativa generada con IA"; modo presentación; renders de la sesión; "Guardar combinación" (lead, P-19); "Adjuntar a cotización" (pide confirmación si el render está marcado); impacto en la cotización con el motor de la Fase 1 y "Aplicar cambios al presupuesto"; "Enviar por WhatsApp" deshabilitado (Fase 3). Desde la cotización hay un botón "Ambientación IA".

### 5. Pruebas
- **ai-pipeline: 79 + 1 real en GPU.** Nuevas: nada fuera de lo pedido cambia (4 presets), color constante por preset, corrección de color, luz sin cambio de estructura, caída del mantel, franja del centro de mesa, profundidad suelta, prompt negativo, alta calidad 2K/4K con avance, recorte del insumo; vajilla: platos por instancia, el mantel no borra la vajilla, conteo y escala, plato sobre plato base, homografía, sin halo en cubiertos, la copa deja ver el plato nuevo.
- **core-api: 143.** Nuevas: alta calidad con avance y 4K, centro de mesa en modo agregar, adjuntar (borrador, copia para otra cotización, aislamiento), impacto en la cotización, render marcado no se adjunta solo.
- **Playwright:** E2E de A05 con pipeline falso (zona, capas, impacto, vista previa, slider, alta calidad con avance, guardar, adjuntar, aplicar al presupuesto). **Suite completa: 16/16.**

### 6. Para revisar
1. **Copas transparentes sobre platos reemplazados:** quedan restos del plato viejo y algunas copas se ven cortadas; el conteo lo marca en 3 de 4 presets. Propuesta: cuando se reemplazan los platos, las copas transparentes que los tapan se redibujan (inpainting solo en su silueta, con el plato nuevo detrás) en vez de conservarse.
2. **Centro de mesa en una mesa ya montada:** en "Prueba mesas" no hay espacio libre en el centro. Propuesta: que el arreglo vaya delante de las copas del centro (o pedir fotos base sin montaje, como dice A05: "Foto real vacía").
3. **Mantel en alta calidad:** con SDXL completo la tela sale más áspera que en la vista previa y el borde derecho de la caída es irregular.
4. **Tiempos en la GTX 1660:** vista previa ~230 s y alta calidad ~15 min (el prompt negativo y la vajilla por instancia agregan pasadas). La meta de < 4 s sigue pendiente de RunPod.

---

## Sprint 6 · render de vista previa (SRS §2.3 pasos 1-4)

### Antes de empezar
- **Respaldo:** repositorio **privado** `CR-Sergio/salon-studio` con `main`. Se verificó: `isPrivate: true` y sin acceso anónimo (404).
- **P-34 aplicado:** en traslapes entre objetos gana el más cercano a la cámara; la prioridad solo desempata. Con "Prueba mesas", el cojín de la silla de enfrente ya queda completo como silla.

### Qué se hizo
- **`POST /api/v1/ai/render-decoration`** con el contrato exacto del SRS §5 más `level` y `quotation_id` opcionales (P-25, P-26). Responde `200` si sale de la caché o termina en ~6 s; si no, `202` y se consulta en `GET /api/v1/ai/renders/{id}`.
- **Paso 3 · Embedding Match:**
  - Al guardar una textura en el catálogo se encola `EMBED_ITEM`: un parche de 512 px a nuestro almacenamiento y un embedding SigLIP a pgvector.
  - La categoría fija el destino (mantel → cubierta, plato → vajilla). En mobiliario, el Embedding Match decide entre silla y mesa.
- **Paso 4 · inpainting:**
  - SDXL-Lightning de 4 pasos + ControlNet Depth + IP-Adapter, con una máscara por insumo.
  - Solo se repinta la silueta de lo que se reemplaza, ampliada 6 px. Afuera, la foto queda idéntica, incluido el fondo protegido.
- **Caché:** la misma combinación responde al instante y **no consume cuota**. Un render fallido se devuelve a la cuota del mes. Hay tope por minuto.
- **Avisos claros por insumo:** sin foto de textura, no es decoración visible, no va en la vista previa (florales e iluminación, P-35) o no hay dónde ponerlo en esa foto.
- **Datos guardados:** el proveedor y `generation_time_ms` de cada render. El benchmark del panel ahora mide el render.
- **Base de datos:** imagen con pgvector (`docker/db/Dockerfile`), migración `0018`.
- **Texturas demo:** las fotos del mockup A08 para los insumos que las tienen.

### Problemas resueltos en la GTX 1660
- **Imagen negra (NaN) en fp16:** las convoluciones fp16 de cuDNN fallan en las GTX 16xx. En esas tarjetas se apaga cuDNN y se usa la atención "math". La imagen sale bien.
- **Memoria:** el UNet de SDXL (4.9 GB) no cabe en los ~5 GB libres. Se carga por fases (textos → texturas → UNet) con CPU offload secuencial, como se pidió.
- **Match:** con la foto de A08 (un mantel puesto sobre una mesa), SigLIP mandaba el mantel a la mesa. La categoría manda y el match solo decide en mobiliario.

### Prueba con "Prueba mesas" (por el sistema completo: core-api → cola → GPU)
Cambios pedidos:
- Sillas → **Silla Crossback roble envejecido**
- Mantel → **Mantel Velvet Terracota**
- Vajilla → **Plato base cristal con filo dorado**
- Más un **Menú de gala**, que debe salir con aviso

Las imágenes antes/después están en `datos/reportes/renders/`: `sistema-warm-antes-despues.jpg` y `sistema-warm-vs-amber.jpg`. Son locales porque contienen la foto del cliente.

| Qué | Resultado |
|---|---|
| Asignaciones | Silla → silla, mantel → cubierta (`mantel`), plato → vajilla. El menú sale con el aviso `NOT_VISUAL` |
| Lo que no se tocó | Muro rosa, follaje, pasto y patas doradas de la mesa (no se reemplazaron): idénticos a la foto |
| Repintado | 29.4 % de la imagen (las tres siluetas ampliadas) |
| Render 1 (WARM, texturas bajadas de A08) | `generation_time_ms` **257 522** (preparación 13 s + difusión 244 s) |
| Render 2 (AMBER, parche y embedding ya guardados) | `generation_time_ms` **148 117** (preparación 3 s + difusión 145 s) |
| Mismo pedido que el render 1, en otro orden | **200 al instante desde la caché**, `cached: true`, sin GPU y sin consumir cuota (consumo: 2) |
| `EMBED_ITEM` de cada textura | 1.8 – 2.5 s |
| Tamaño de la vista previa | 768 × 1024 (lado largo 1024) |

**Benchmark del panel en la GTX 1660** (3 renders de una escena sintética, desde "Procesamiento IA"): 308 s, 148 s y 114 s → p50 **148 s**, p95 **308 s**, `meets_target: false`, modo `sequential_offload`. La primera corrida incluye cargar los modelos desde el disco.

**Meta < 4.0 s: PENDIENTE.** En la GTX 1660 un render tarda 2.5 – 4 minutos por el CPU offload, así que la meta no se cumple en local, como ya se sabía (DEC 06/11/2026). Se medirá con un proveedor capaz (RunPod) siguiendo la guía.

### Pruebas
- **core-api: 138/138.** Nuevas en `test_renders.py`:
  - Avisos por insumo y la carga del trabajo.
  - Resultado y caché sin consumo.
  - Un render fallido no cuenta.
  - Nada que pintar → 422.
  - Cuota mensual y tope por minuto (la caché se sirve aunque no quede cuota).
  - Validaciones y aislamiento entre salones.
  - Foto en proceso → 409.
  - El parche y el embedding viajan al render, y se invalidan si cambia la textura.
- **ai-pipeline: 51 + 1 en GPU.** Nuevas en `test_render.py`:
  - Solo se repintan las siluetas (el fondo queda idéntico).
  - Avisos sin inventar y nada que pintar.
  - La composición no toca lo de afuera.
  - Protección SSRF de las texturas y conexión fijada a la IP validada.
  - Errores técnicos fuera de la respuesta.
  - Parche y embedding; match con margen.
  - P-34; el benchmark mide el render.
- Revisión de seguridad atendida: DNS rebinding en las texturas y errores técnicos que llegaban al usuario.

### Para revisar
- Los renders de "Prueba mesas" en `datos/reportes/renders/`.
- Las decisiones técnicas del Sprint 6 en DECISIONES.
- **P-35:** cómo agregar elementos que no existen en la foto (centros de mesa, flores).
- La meta < 4 s, que sigue pendiente hasta tener la cuenta de RunPod.

---

## Máscaras v2 · antes del Sprint 6 (DEC 06/11/2026)

MrM probó con una foto real de la zona Mesas ("Prueba mesas": jardín con muro de follaje, mesa montada, sillas Chiavari doradas, vajilla y copas). Problemas: "pista" y "arco" falsos, sillas incompletas, pasto cubierto a medias y faltaban clases que el render necesita.

### Qué cambió
- **Vocabulario por zona** (`services/ai-pipeline/app/pipeline/vocabulary.json`). Mesas busca mesa, mantel, silla, vajilla y cristalería, piso y fondo; lo de otras zonas ya no se busca.
- **Umbral de confianza por clase**, configurable en el mismo archivo. A09 muestra la confianza ("Silla 67%").
- **Calidad de máscara:**
  - Grounding DINO hace una pasada por clase (antes mezclaba frases).
  - Sillas y vajilla se buscan también por mosaicos.
  - Una máscara de SAM por caja. Las sillas van recortadas a mayor resolución y se toma su máscara más completa (marco + cojín).
  - Unión por clase, cierre morfológico, relleno de huecos y prioridad vajilla > mantel > mesa > silla > piso > fondo.
- **"fondo" protegido:** lleva un candado en A09 y el render del Sprint 6 no lo tocará.
- **Corrección manual (ADMIN):** "Corregir clases" → apagar una clase → "Volver a procesar". Cada proceso sube `masks_version`, que entrará en la llave de caché.
- **Vista "Máscaras":** leyenda de colores y un interruptor para cada clase.
- **Medición:** `services/ai-pipeline/scripts/fotos_reales.py` deja en `datos/reportes/<nombre>/index.html` la foto, la profundidad, las máscaras, cada clase por separado y el IoU por clase si hay máscaras a mano (`datos/README.md`). `datos/` no se sube a git.

### Antes y después con "Prueba mesas" (1536 × 2048, GTX 1660)
La imagen comparativa está en `datos/reportes/antes-despues-prueba-mesas.jpg` y el reporte en `datos/reportes/despues/index.html`. Los dos son locales porque contienen la foto del cliente.

| Clase | Antes (Sprint 5) | Después |
|---|---|---|
| Pista | **Falso positivo:** el pasto como pista (60%, 26.7% de la foto) | No se busca en Mesas |
| Arco | **Falso positivo:** el barandal del fondo (31%) | No se busca en Mesas |
| Piso (pasto) | 45%, cubierto en parte (lo demás se lo llevaba "pista") | 46%, **27.9%** de la foto: el pasto completo |
| Silla | 11 sillas; las de la derecha sin cojín | 11 sillas, máx. 67%, **con cojín** (12.8% de la foto) |
| Mesa | 49%, toda la mesa como una sola cosa | 77%: patas y estructura (2.5%) |
| Mantel / superficie | No existía | 48%: la cubierta (3.9%) |
| Vajilla y cristalería | No existía | 49 piezas, máx. 65% (4.8%) |
| Fondo (protegido) | No existía | Muro rosa, follaje y barandal: 6 cajas, máx. 52% (42.6%) |

**IoU: pendiente.** No hay máscaras marcadas a mano en `datos/fotos-reales/mesas/etiquetas/`. Si se marcan, el mismo script reporta el IoU por clase.

**Límites que quedan para revisar:**
- **P-34:** la máscara de la mesa se pasa al cojín de la silla de enfrente y, por la prioridad aprobada (mesa > silla), ese pedazo queda como mesa. Propuse resolver esos traslapes con la profundidad.
- Los huecos entre las varillas del respaldo de las sillas quedan dentro de la silla.

### Tiempos en la GTX 1660 (foto de 1536 × 2048)
La GPU se comparte con el escritorio (navegadores, Discord, Steam), así que los tiempos varían de una corrida a otra.

| Qué | Antes | Después |
|---|---|---|
| Profundidad | ~0.9 s | 0.7 – 3.9 s |
| Detección | 1 pasada | 12 – 18 s (una pasada por clase + 4 mosaicos) |
| SAM | 1 pasada | 5 – 13 s (11 recortes de silla + mesa + 49 piezas + superficies) |
| Unión y limpieza | — | ~2 s |
| Total del trabajo (subida → "Lista") | 6 – 7 s | **~25 – 45 s** en caliente; hasta ~2 min en frío |

El pre-proceso corre una sola vez por foto y en segundo plano: la pantalla no se bloquea. **La meta de render < 4 s sigue PENDIENTE** (Sprint 6) y no depende de este tiempo.

### Pruebas
- **core-api: 131/131.** Nuevas:
  - Corrección manual: solo ADMIN, clases fuera de la zona → 422, no se puede mientras se procesa, `masks_version` sube.
  - Fotos con el formato anterior.
- **ai-pipeline: 34 + 1 en GPU.** Vocabulario por zona, NMS y mosaicos, limpieza de huecos y motas, prioridad de traslapes, elección de la máscara más completa.
- **Playwright: 15/15.** El E2E de fotos ahora prueba en la GPU la leyenda con %, el interruptor de una clase y la corrección "apagar Piso → volver a procesar".

### Respaldo en GitHub
- Revisé todo el historial: no hay `.env` (solo los `.env.example`), ni fotos de clientes (solo mockups y fixtures sintéticos), y ninguno de los 6 secretos reales del `.env` y de `mockups-stitch/.env` aparece en ningún commit.
- `gh` no está instalado en esta máquina, así que el repositorio privado espera a que MrM instale y autentique `gh`.

### Para revisar
- Las máscaras nuevas en A09 (Recintos → Jardín Principal → "Prueba mesas" → Máscaras) y el reporte local.
- P-34.
- Marcar a mano algunas clases para tener el IoU.

---

## Sprint 5 · módulos, procesamiento IA y fotos base

### 1. Módulos contratables y dueño de la plataforma (al inicio del sprint, DEC 06/11/2026)
- Rol **PLATFORM_OWNER** sin salón, con su panel en `/plataforma` (separado del portal): crea salones con su primer usuario, asigna módulos y límites (renders/mes, usuarios, recintos, WhatsApp/mes) y ve el consumo del mes. El ADMIN de un salón no puede tocar nada de eso (403).
- Módulos: CORE (siempre), AMBIENTACION_IA, WHATSAPP_COMERCIAL, WHATSAPP_INVITADOS, CROQUIS_2D, CHECKIN_QR. "Funciones en desarrollo" son banderas del entorno (`FEATURES_DISABLED`), aparte de lo contratado.
- **Tres capas:** backend (`require_module` → 403 `MODULE_NOT_ENABLED`), web (el menú y las pantallas salen de `GET /me`; lo no contratado lleva candado "Disponible en tu plan") y microservicios (ai-pipeline y whatsapp-broker rechazan trabajos sin el módulo aunque vengan firmados).
- **Degradación limpia:** sin AMBIENTACION_IA el PDF sale sin renders y la sección de fotos muestra el candado; apagar un módulo no borra datos. A06 todavía no tiene "Adjuntar render" (llega con el render del Sprint 6, ya detrás del módulo).
- Límite mensual de renders con respuesta clara (429 `QUOTA_EXCEEDED`: "Llegaste al límite de N renders de este mes de tu plan."). Los tenants demo tienen todos los módulos y el proveedor LOCAL.

### 2. Procesamiento IA intercambiable (P-22)
- Una sola interfaz de proveedor en `ai-pipeline`: **LOCAL** (la GPU de la máquina) y **CLOUD_RUNPOD** (cliente de RunPod Serverless: `/run`, `/status`, `/health`, cancelación por tiempo). El resto del sistema solo llama a `ai.submit(...)`.
- Configuración en la base y **cambio en caliente**: el proveedor se fija al encolar, así que los trabajos en curso terminan donde empezaron. Se puede forzar un proveedor por salón.
- Credenciales de la nube cifradas en reposo (Fernet, `AI_CREDENTIALS_KEY` del `.env`), cifradas también por la cola y siempre enmascaradas en el panel.
- **Probar conexión** es obligatoria para activar un proveedor (y cambiar las credenciales la invalida). **Respaldo automático** opcional al otro proveedor, si ya pasó su prueba.
- Worker de RunPod: `Dockerfile.runpod` + `runpod_handler.py` con la misma imagen base, versiones y pesos que el local. Probado con simulaciones; la guía paso a paso está en `docs/GUIA_GPU_NUBE.md`.
- Panel **Procesamiento IA** (`/plataforma/ia`): selector global, credenciales, prueba, respaldo, estado en vivo (en línea, GPU, VRAM), tiempos reales por proveedor y tipo (promedio, p50, p95), benchmark e historial.

### 3. Almacenamiento y fotos por zona (Plan Fase 2 · Sprint 5)
- **`POST /api/v1/locations/{id}/photos`** (SRS §5) ya no responde 501. Más `GET` y `DELETE` (archiva si la foto ya se usó en un render). Suben ADMIN y SALES (P-29); quita el ADMIN.
- Acepta JPEG, PNG, WebP y **HEIC** (se convierte al subir), máx. 25 MB, lado corto ≥ 1024 px. Corrige la orientación y guarda un JPEG nuevo **sin metadatos** (sin GPS).
- Zonas: MESAS, ENTRADA, PISTA (SRS §4) + **JARDIN** (P-28). Columnas de P-27 en LOCATION_PHOTOS (migraciones `0015` y `0016`).
- Almacenamiento S3 privado con URLs firmadas; cola en Redis con contraseña. Ver P-33 en DECISIONES: MinIO ya no publica imágenes y en desarrollo se usa SeaweedFS.
- **Pre-proceso** (SRS §2.3 pasos 1 y 2) en el proveedor activo: Depth Anything V2 **Small** → Z-buffer PNG de 16 bits; Grounding DINO tiny busca mesa, piso, silla, pista y arco, y SAM 2.1 tiny recorta las máscaras → mapa de etiquetas y overlay. Los modelos se cargan **de uno en uno** y se libera la VRAM entre pasos.
- **A09:** banco de fotos por zona con subida, estado (Procesando… / Lista / Rehacer foto), "N de M fotos listas" y vistas de foto, profundidad y máscaras. La pantalla consulta cada 3 s sin bloquearse.

### 4. Tiempos reales medidos en la GTX 1660 (6 GB, driver 610.62, en Docker)
Imagen sintética de 4032 × 3024 px (12 MP, como la de un teléfono): en el proyecto no hay fotos reales de salones.

| Qué | Tiempo |
|---|---|
| Pre-proceso completo de una foto de 12 MP, en caliente (4 corridas) | **6.1 – 6.4 s** |
| · Profundidad (Depth Anything V2 Small, con carga del modelo) | 0.88 – 0.95 s |
| · Segmentación (Grounding DINO tiny + SAM 2.1 tiny, con carga de ambos) | 3.4 – 3.8 s |
| · Salidas (PNG 16 bits, mapa, overlay) y subida | 1.7 – 1.9 s |
| De "Subir foto" a "Lista" en la pantalla | 6 – 7 s |
| Primera foto tras reiniciar el contenedor (arranque de CUDA) | 13.3 s |
| Primera foto de todas (baja los pesos de Hugging Face, una sola vez) | 111 s |
| Prueba de conexión LOCAL, en caliente | 0.40 – 0.58 s (33 s la primera vez, con descarga) |
| Benchmark del panel, 10 corridas a 1024 × 768 | p50 **3.41 s** · p95 **3.70 s** |
| VRAM libre en reposo | ~4.9 de 6.1 GB (Windows usa el resto) |

**Meta del render < 4.0 s: PENDIENTE.** El render no existe todavía (Sprint 6), así que el benchmark mide el pre-proceso y lo dice; el panel no marca la meta como cumplida. Con la GTX 1660 no se espera cumplirla (DEC 06/11/2026).

### 5. Pruebas que pasan
- **core-api, pytest: 129/129.** Nuevas: `test_modules.py` (módulos, ADMIN sin permiso, límites, consumo, apagar sin borrar), `test_ai_admin.py` (credenciales nunca completas, no activar sin prueba, cambio en caliente, respaldo simulado, forzado por salón, callback ligado al trabajo y sin repeticiones, métricas), `test_photos.py` (subida y cola, HEIC, validaciones, GPS fuera, READY/FAILED, cola caída, roles, aislamiento, archivar), `test_pdf.py` (PDF sin renders sin el módulo).
- **ai-pipeline: 29 + 1 en GPU.** Firma, vencimiento y capa 3 de módulos; respaldo automático; RunPod simulado con `httpx.MockTransport` (completa, falla, 401, sin red, tiempo agotado, health); credenciales cifradas; pre-proceso con modelos falsos; benchmark que no finge la meta. La prueba marcada `gpu` corre la profundidad real dentro del contenedor.
- **whatsapp-broker: 3.** Rechaza trabajos sin WHATSAPP_COMERCIAL o WHATSAPP_INVITADOS.
- **Playwright: 15/15.** Nuevas: el dueño de la plataforma quita un módulo y el salón lo ve con candado; la llave de RunPod nunca aparece completa y la nube no se activa sin prueba; **una foto sube y queda "Lista" en la GPU de punta a punta**, con su profundidad y sus máscaras.
- `alembic check` sin diferencias, OpenAPI 3.0.3 válida, `tsc --noEmit` y `next build` sin errores.
- Revisiones de seguridad atendidas: callbacks con `job_id` firmado y sin repeticiones, credenciales cifradas en la cola, tope explícito de megapixeles.

### 6. Cómo correrlo con la IA
1. Agrega al `.env` las llaves nuevas de `.env.example` (`INTERNAL_SECRET`, `AI_CREDENTIALS_KEY`, `REDIS_PASSWORD`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`). En esta máquina ya están.
2. Levanta todo (necesita Docker Desktop con GPU):
   ```bash
   docker compose up -d --build
   ```
   ```bash
   docker compose exec core-api alembic upgrade head
   ```
3. Panel de la plataforma: entra con `plataforma@salon-studio.example` (usuarios en `services/core-api/app/seed.py`). Fotos: Recintos → "Fotos base para ambientación con IA".

### 7. Para revisar
- **P-33:** SeaweedFS en lugar de MinIO para desarrollo.
- Las decisiones técnicas del Sprint 5 en DECISIONES (modelos exactos, salidas, normalización, archivado, puertos).
- Probar con **fotos reales** de los salones para revisar la calidad de la detección.
- `CLOUD_RUNPOD` está listo pero sin cuenta: seguir `docs/GUIA_GPU_NUBE.md`. Para fotos en la nube hace falta un S3 alcanzable desde internet (P-24).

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
