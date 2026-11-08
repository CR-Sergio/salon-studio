# Bake-off de motores de render · "Prueba mesas"

> Pedido de MrM (06/11/2026) tras rechazar las sillas por "recorte pegado". **No se integra ningún motor nuevo al producto**: esto es para que MrM decida. Skills de ECC: search-first, benchmark-methodology, eval-harness, fal-ai-media (`docs/GUIA_ECC.md`).
> Script: `services/ai-pipeline/scripts/bakeoff.py` (`preparar`, `sdxl`, `proteger`, `tira`); notebook de Kaggle: `services/ai-pipeline/notebooks/bakeoff_kaggle/`. Resultados e imágenes: `datos/reportes/bakeoff/` (fuera de git: fotos de un cliente). Ronda 2 (07/11/2026): skills benchmark-methodology, eval-harness, pytorch-patterns, mle-workflow; segunda revisión con el agente mle-reviewer.

## Estado (07/11/2026: ronda 2, todo GRATIS)
| Motor | Estado |
|---|---|
| a) SDXL del SRS (sillas Sprint 7 + ControlNet Depth, zoom por objeto, IP-Adapter Plus, color Lab, modo Vestir) | ✅ corrido en la GTX 1660 |
| b) Qwen-Image-Edit-2511 (GGUF Q4_0 + Lightning 8 pasos) | ✅ corrido en Kaggle (T4, gratis) |
| c) FLUX.2 [klein] 4B | ✅ corrido en Kaggle (T4, gratis) |
| d) Nano Banana Pro | ✗ **fuera**: es de pago ($0.15 por imagen) y MrM pidió todo gratis (07/11/2026) |
| Ruta B · TRELLIS.2 (3D) | ⏸ sin correr (necesita ComfyUI ≥ 0.34 en GPU; queda para otra ronda) |

La ronda 1 (06/11/2026, "Prueba mesas", motores por fal.ai) queda abajo como historia; la ronda 2 la reemplaza y la ronda 3 la valida a escala.

## Ronda 3 · FLUX.2 [klein] 4B a escala: las 24 fotos del render de calibración (08/11/2026)
Decisión de MrM tras revisar las tiras de SDXL: **el camino SDXL + IP-Adapter llegó a su límite** y su calibración queda en pausa (`docs/DIAGNOSTICO_PIPELINE.md`). Se valida FLUX en las mismas 24 fotos (12 Vestir, 12 Reestilizar; incluye las 3 fotos de MrM). Skills: eval-harness y benchmark-methodology.

**Método.**
- Mismo pedido estándar y misma instrucción en inglés por modo que la ronda 2.
- Entradas: la foto, la silla del catálogo y la hoja de 6 referencias. Una semilla (1234), 4 pasos, bf16.
- Protecciones: la zona editable del bake-off sobre el alcance de la calibración (mesa del frente y sus sillas; en Reestilizar, más los reflejos del piso). Fuera de ella se restaura la foto con la luz WARM.
- Dónde: Kaggle, 2 T4 sin offload.
- Código: `scripts/diag_flux_lote.py` y el notebook `bakeoff_kaggle` en modo lote. Datos y tiras: `datos/reportes/diagnostico/flux/` (fuera de git). Lo mirado, foto por foto: `F_observaciones.md`.

**Resultado (mirado, versión protegida):**

| | Aceptable para el cliente | Casi | Falla |
|---|---|---|---|
| Vestir (12) | 5 | 1 | 6 |
| Reestilizar (12) | 5 | 5 | 2 |
| **Total (24)** | **10** | **6** | **8** |
| SDXL, mismas fotos (referencia) | 0 a 2 | — | ~20 |

**Lo que se ve, por elemento:**
- **Sillas:** Crossback de roble con asiento de mimbre, mirando a la mesa, en el lugar de las viejas. En 3 fotos quedan sillas de la misma mesa sin cambiar (fundas, plegables, Chiavari del borde).
- **Mantel:** terracota con caída hasta el piso.
- **Lugares puestos:** completos y a escala (plato con filo, servilleta, cubiertos, copa).
- **Centro de mesa:** bajo, de rosas pastel.
- **Fondo:** reflejos del mármol coherentes; personas, globos y lámparas intactos.

**Las 8 fallas son sobre todo del arnés, no de FLUX.**
- 7 de 8 nacen del **alcance y la protección**: mesa equivocada (3), zona editable demasiado chica (3), y costuras (medio mantel blanco y medio terracota; un rectángulo beige en la pared).
- En 6 de esas 7, el FLUX **crudo** vistió bien la mesa.

**Fallas propias de FLUX:**
- (a) **Agrega o inventa objetos:** una mesa redonda convertida en mesa larga con sillas nuevas; una silla Crossback encima de un carrito de servicio.
- (b) **Re-viste TODO el salón**, no solo la mesa pedida. Fuera de lo editable, el crudo cambia mucho: LPIPS 0.03–0.29, SSIM 0.59–0.92.
- (c) A veces **deja lo viejo** en vez de reemplazarlo: copas azules, centro viejo con candelabro.
- (d) En Reestilizar sobre pasto pintó un **reflejo inventado** bajo la mesa (la zona de reflejos se aplicó a un piso mate).

**Cómo controlar (a) y (b), en orden de impacto** (propuestas; no se aplicaron):
1. **Recortar antes de editar.** FLUX recibe solo un recorte alrededor del alcance (la mesa y sus sillas más ~15 % de margen), no la foto entera, y se pega de vuelta con borde suave.
   - No puede re-vestir otras mesas ni inventar objetos lejos: ataca (b) y casi todo (a).
   - Elimina las costuras grandes.
   - Baja el tiempo, porque son menos tokens de imagen.
2. **Zona editable estricta.** La mesa (cubierta y caída), las siluetas originales de sus sillas dilatadas unos píxeles, y la altura del centro y las copas solo sobre la proyección de la cubierta (no una franja de lado a lado).
   - Todo lo de afuera se restaura a la foto original: una silla agregada fuera de las siluetas viejas desaparece sola.
   - Los reflejos se incluyen solo si el piso es brillante (corrige d).
3. **Verificar el conteo de sillas.** Comparar las sillas detectadas en el crudo, dentro de la zona, con las originales.
   - Si hay de más: restaurar esos píxeles, o reintentar con otra semilla (4 pasos: un reintento cuesta poco).
4. **Instrucción más precisa.** Con el número exacto: *"exactly N chairs, in the same positions; do not add chairs, tables or objects; only the table in the center of this crop"*. Ordenar el reemplazo explícito de lo que debe salir: *"remove the existing glasses / centerpiece and replace them with…"* (corrige c).
5. **Elegir bien la mesa y sus sillas** (causa de (b) en la versión protegida). La regla "la mesa que llega más abajo" falló en 5 de 24.
   - Mejor: la mesa más cercana según la profundidad, y las sillas asociadas por contacto con su caída a la misma profundidad.
   - En el producto, lo más robusto es que el usuario toque la mesa a vestir. Eso **no está en los documentos**: queda como pendiente para preguntarle a MrM.

**Tiempo.**

| | Medido | Notas |
|---|---|---|
| Kaggle T4 (2 GPU, sin offload) | Mediana **218 s** por foto (192–282 s) | 1024 px, 4 pasos, 3 imágenes de entrada. La T4 no tiene bf16 nativo ni atención eficiente: el notebook trocea la atención para caber |
| RTX 4090 / L40S | **No medido** (todo gratis) | Ver la estimación abajo |

- **Estimación para RTX 4090 / L40S:**
  - BFL publica "menos de 0.5 s en hardware moderno", medido en GB200 y sin decir el modelo ni la resolución.
  - Fuentes secundarias dan ~1–2 s para el 4B en una 4090 a 1024² con una sola imagen.
  - Nuestro pedido lleva 3 imágenes de entrada (más tokens), así que estimo **~2–5 s en una 4090 y ~1.5–3 s en una L40S**.
  - Contra la meta del Operativo §4 (**< 4 s**): probable en L40S y al límite en una 4090.
  - Recortar al alcance (punto 1) y juntar silla y hoja en una sola referencia bajarían los tokens.
  - Confirmarlo exige una corrida en GPU de nube de pago (minutos, centavos), que necesita el OK de MrM.
- **Kaggle usado esta semana:** ≈ 7.4 h de 20, sumando el bake-off (1.5 h), el render SDXL de calibración (≈ 4.3 h) y esta ronda (1.5 h).

**Conclusión de la ronda 3.**
- FLUX.2 [klein] 4B **sí generaliza**: en 10 de 24 fotos de salones que nunca vio, el resultado protegido ya se puede mostrar, contra prácticamente ninguno de SDXL en las mismas fotos.
- Casi todo lo que falla se controla **fuera del modelo**: recorte, zona estricta, conteo de sillas e instrucción.
- Se recomienda como **motor principal**, con SDXL como **respaldo del SRS** (P-36, abajo). Sin integrar.

## Ronda 2 · Vestir y Reestilizar (07/11/2026)

### Método (igual para los tres)
- **Fotos** (de un cliente: solo en `datos/`, fuera de git, y en Kaggle como dataset **privado** `salon-studio-bakeoff-entradas`): `salon-base-01` → **Vestir** (mesa vacía con distribución base) y `salon-interior-01` → **Reestilizar** (mesa montada), escaladas ×4 con Real-ESRGAN y llevadas a 1024 px de lado largo.
- **Alcance:** solo la mesa del frente y sus sillas (regla `SCOPE` en `scripts/bakeoff.py`, fijada mirando las fotos: Vestir 7 sillas, Reestilizar 14 instancias). Todo lo demás es fondo protegido.
- **Pedido:** silla Crossback roble (en su lugar, mismo número), mantel Velvet Terracota, plato base filo dorado, servilleta de tela con aro, cubertería dorada, copas filo de oro (Vestir: se COLOCA un lugar por silla; Reestilizar: se reemplaza lo que hay), centro bajo con rosas pastel al centro (Reestilizar: reemplaza el existente), luz WARM.
- **Entradas de b y c:** imagen 1 = foto; imagen 2 = la silla del catálogo; imagen 3 = hoja 3×2 con **una referencia por elemento** (mantel, plato, servilleta, cubertería, copa, centro); instrucción en inglés por modo (`datos/kaggle-dataset/instrucciones.json`). Muestras: `docs/CATALOGO_DEMO_FUENTES.md`; servilleta, cubertería y centro con recorte fijo (el recorte automático tomaba un parche de tela, una taza dorada y pétalos sueltos).
- **Mismas protecciones para los tres** (a las trae el pipeline; b y c en `bakeoff.py proteger`): fuera de lo editable, la foto original con la luz WARM; en Reestilizar lo editable incluye los **reflejos en el piso** bajo sillas y mesa; copas no pedidas con matting solo en Reestilizar (en este pedido las copas se cambian, así que no aplica).
- **Medidas:** identidad calibrada de cada silla (SigLIP ≥ 0.743 o DINOv2 ≥ 0.626), platos detectados sobre la mesa, delta Lab del mantel contra la muestra bajo WARM, fondo crudo (LPIPS/SSIM fuera de lo editable, antes de proteger), tiempo, dónde corrió y horas de GPU.
- **Licencias** (tarjetas oficiales de HF, 07/11/2026): Qwen-Image-Edit-2511 Apache-2.0; GGUF de unsloth Apache-2.0; Lightning de lightx2v Apache-2.0; FLUX.2 [klein] 4B Apache-2.0. Revisiones fijadas en el notebook.

### Lo que se ve (mirado antes de las medidas)
| | Vestir (`tira-vestir.jpg`) | Reestilizar (`tira-reestilizar.jpg`) |
|---|---|---|
| **a) SDXL, GTX 1660** | Sillas: **siguen con forma Chiavari** (madera más clara, cojín crema); el respaldo de la del centro salió como un bloque terracota; las laterales casi sin cambio. Mantel: caída terracota tejida, pero la cubierta quedó tapada por **un estampado de rosas**: la zona del centro de mesa (P-35) es toda la franja central y en una mesa cuadrada es casi toda la cubierta. Lugares: 6 platos de filo dorado a escala, pero **corridos hacia el borde de atrás** y 2 sobre la mesa del fondo; las copas salieron como **bloques blancos**. Sin sombras nuevas. | Sillas: **planchas gris-azuladas** sin forma de silla; la central sigue Chiavari. Mantel satinado terracota correcto, pero el centro nuevo cayó como **una tira de orquídeas por la caída del frente** y donde estaba el centro viejo quedó una mancha café. Vajilla: avisos `NO_TARGET` y `TABLEWARE_MISMATCH`. |
| **b) Qwen-Image-Edit-2511** | Las 3 sillas del frente: **Crossback** de madera (conserva el cojín crema); izquierda y derecha siguen Chiavari. Mantel terracota con caída hasta el piso. **7 lugares** completos (plato filo dorado, servilleta, cubiertos dorados, copa) a escala creíble. Centro bajo de rosas pastel en vaso de vidrio, al centro. No pedido: pintó de terracota la mesa rosa del fondo (la protección lo devuelve salvo la franja de encima de la mesa). | Sillas del frente y del lado de atrás: **Crossback de madera oscura** (no roble claro); el lado derecho sigue Chiavari. Mantel satinado terracota. Lugares en el mismo sitio: platos dorados, servilleta oscura, cubiertos dorados, copas. Centro bajo de rosas en jarrón oscuro; queda parte del jarrón alto. Reflejos del piso coherentes. |
| **c) FLUX.2 [klein] 4B** | Las 3 del frente y la izquierda: **Crossback de roble con asiento de mimbre**; a la derecha, 2 Crossback y las del fondo siguen Chiavari. Mantel terracota. **7 lugares** completos a escala. Centro bajo con rosas pastel en cilindro blanco. **No pedido: agregó 2 sillas detrás de la mesa** (quedan dentro de la franja editable). | **Casi todas las sillas de la mesa son Crossback de roble** (frente, lados y fondo): la más fiel al pedido. Mantel terracota con un leve estampado. Lugares completos en su sitio. Centro bajo de rosas pastel. Reflejos más claros, coherentes con la madera. Sin cambios fuera de la mesa (la silla cortada de la izquierda la había cambiado; la protección la devolvió). |

### Medidas, tiempo y dónde
Medidas corregidas tras la revisión del agente mle-reviewer (`bakeoff.py medir`): cada silla de la foto se empareja con la detectada que más se le traslapa (IoU ≥ 0.3); platos y mantel sobre lo esperado; el mantel se mide en su **caída visible**. Entre paréntesis, el resultado crudo de b y c (antes de las protecciones).

| Motor · modo | Sillas emparejadas / esperadas (sobrantes) | Pasan identidad | Platos / esperados | Mantel ΔLab (caída) | Fondo crudo LPIPS / SSIM | Tiempo por imagen | Dónde |
|---|---|---|---|---|---|---|---|
| Foto · Vestir | 7/7 (1) | 1/7 ⚠ | 0/7 | 49.9 (blanco) | — | — | — |
| a · Vestir | 4/7 (4) | 2/7 | 6/7 | **11.1** | idéntico por construcción | 4 061 s | GTX 1660 local |
| b · Vestir | 3/7 (6) (crudo 4/7) | 1/7 | 10/7 | 20.1 | 0.059 / 0.785 | 1 121 s | Kaggle T4 |
| c · Vestir | 1/7 (5) | 0/7 (crudo 1/7) | **7/7** | 17.4 | 0.059 / **0.923** | **280 s** | Kaggle T4 |
| Foto · Reestilizar | 14/14 (1) | 4/14 ⚠ | 5/5 | 28.5 | — | — | — |
| a · Reestilizar | 4/14 (5) | 1/14 | 4/5 | **6.6** | idéntico | 2 991 s | GTX 1660 local |
| b · Reestilizar | 5/14 (4) | 3/14 | 4/5 | 23.8 | 0.086 / 0.643 | 1 082 s | Kaggle T4 |
| c · Reestilizar | 7/14 (3) | 2/14 | 3/5 | 14.4 | 0.067 / **0.838** | **222 s** | Kaggle T4 |

**Las medidas de sillas no sirven todavía en estas fotos** (por eso manda lo mirado):
- La regla de identidad (calibrada con "Prueba mesas") deja pasar Chiavari: la foto original pasa 1/7 y 4/14.
- Emparejar por traslape castiga justo el cambio de forma pedido: la Crossback es más ancha que la Chiavari, así que c, que cambió casi todas, empareja menos.
- El detector de platos ve 5 de los ~12 lugares de la foto de Reestilizar.
- Lo que sí se puede leer:
  - Platos en Vestir (c 7/7 exacto, b pone de más).
  - Color del mantel: a gana porque corrige el Lab hacia la muestra; c, segundo.
  - Fondo crudo: c redibuja menos fuera de la mesa que b (SSIM 0.92 / 0.84 contra 0.79 / 0.64).
- **Tiempo frente al Operativo §4 (render < 4.0 s):** ningún motor se acerca en estas GPU gratuitas (c: 4-5 min en T4; b: ~18 min; a: 50-68 min en la GTX 1660 con el zoom por objeto). Los tiempos de a y de b/c no son comparables entre sí (GPU distinta).
- **Confusores:**
  - b recibió sus imágenes a 768² (para caber en la T4) y c a resolución completa.
  - a usa un parche por elemento en lugar de la hoja 3×2.
  - Una sola semilla (1234) y 2 fotos.
  - Las versiones de transformers, accelerate, gguf, bitsandbytes, peft y torch no quedaron fijadas en el notebook (sí los modelos y diffusers).

- **Horas de GPU de Kaggle:** ≈ 1.5 h de la cuota gratuita (~30 h/semana), en 5 corridas: las 4 primeras fallaron por memoria y API (máscara `None`, sin memoria en la atención de la T4, firma de la atención por bloques) y la última corrió todo (0.87 h). La GTX 1660 local: 1.96 h.
- **Medidas que no sirven tal cual** (para la siguiente ronda): el conteo de sillas "después" incluye sillas del fondo que caen en la franja editable de encima de la mesa (salía 25 en Vestir), y el detector de platos subcuenta los platos dorados en Reestilizar. Las sillas se contaron mirando.
- **Lo que tuvo que ajustarse para caber gratis en la T4:** Qwen a Q4_0 (11 GiB; Q4_K_M + LoRA no cabía), sus imágenes de entrada a 768² (la salida sigue al tamaño de la foto) y la atención por bloques de consultas (mismo resultado, verificado en CPU).

## Ronda 1 · "Prueba mesas" (06/11/2026, historia)

## Método (igual para todos)
- **Misma entrada:** la foto "Prueba mesas" a 768×1024 y las mismas referencias del catálogo, recortadas por el paso 3 (silla Crossback sobre gris neutro, muestra de tela Velvet Terracota). Mismo texto del pedido (en el script): reemplazar las sillas por la de la imagen 2, **mismo número y posición, mirando a la mesa, con sombra**, mantel como la imagen 3, sin tocar paredes, seto, pasto ni encuadre.
- **Mismas protecciones después del motor** (las que MrM dejó): fondo original fuera de las siluetas (objetos de la foto + sillas que dibujó el motor, dilatadas 12 px), platos del catálogo por homografía sobre los platos reales, servilletas y cubiertos originales encima, copas originales con matting.
- **Mismas medidas:**
  - fondo que el motor cambió **por su cuenta** (LPIPS/SSIM del resultado crudo fuera de las siluetas, antes de protegerlo);
  - sillas detectadas e identidad de cada una contra el catálogo con la regla calibrada con las 163 etiquetas (SigLIP ≥ 0.743 o DINOv2 ≥ 0.626);
  - **mirando la imagen**: si las sillas miran a la mesa, cuántas hay (la foto tiene 13) y si tienen sombra;
  - tiempo y costo por imagen.
- **Costos** (páginas oficiales de fal.ai, 06/11/2026): FLUX.2 [klein] 4B edit $0.01 por megapíxel (~$0.01 a 1 MP); Qwen-Image-Edit-2511 $0.03 por megapíxel (~$0.03); Nano Banana Pro edit $0.15 por imagen a 1K/2K y $0.30 a 4K.
- **Licencias:** FLUX.2 [klein] 4B Apache-2.0 (tarjeta de HF, revisión `e7b7dc27…`); Qwen-Image-Edit-2511 Apache-2.0 (tarjeta de HF); Nano Banana Pro por API de Google vía fal, uso comercial permitido según fal, con marca de agua SynthID; TRELLIS.2 MIT (código y pesos) y en ComfyUI ≥ 0.34 sin nvdiffrast ni nvdiffrec (licencias NVIDIA no comerciales).

## Resultados

| Motor | Lo que se ve (mirado) | ¿Miran a la mesa? | Sillas (foto: 13) | Sombra | Identidad (pasan / detectadas) | Fondo crudo | Tiempo | Costo |
|---|---|---|---|---|---|---|---|---|
| Foto real | — | — | 13 | — | 0 / 14 (son Chiavari: la regla las rechaza, como debe) | — | — | — |
| Sprint 7 (referencia, ya revisado) | Madera, respaldo en X, cojín; formas Chiavari a la derecha y algunas fundidas con el seto | Sí (conservan la pose de las viejas) | ~13 | Sí (las del original) | — | — | 231 s | $0 |
| Recorte pegado (rechazado) | Ver veredicto de MrM | No | ~9 | No | 2 medibles pasan | idéntico | 509 s | $0 |
| **a) SDXL, sillas Sprint 7 + protecciones** | Respaldo en X tipo Crossback y la pose de las sillas viejas; **color gris azulado, no roble** (en el Sprint 7 salían de madera: la diferencia es ControlNet Union en lugar de ControlNet Depth desde el cambio 3; con bordes de las sillas viejas incluso conservaba la forma Chiavari, ya corregido); mantel, platos y copas con sus protecciones | **Sí** | ~13 | **Sí** (las del original) | 2 / 7 | idéntico por construcción | 617 s (GTX 1660) | $0 (GPU propia) |
| b) FLUX.2 [klein] 4B | pendiente de `FAL_KEY` | | | | | | | ~$0.01 |
| c) Qwen-Image-Edit-2511 | pendiente de `FAL_KEY` | | | | | | | ~$0.03 |
| d) Nano Banana Pro | pendiente de `FAL_KEY` | | | | | | | $0.15 |
| Ruta B · TRELLIS.2 | pendiente de GPU de nube | | | | | | | |

## Ruta B · TRELLIS.2 (solo investigar y prototipar)
- **Qué:** convertir la foto de la silla Crossback del catálogo en un modelo 3D (TRELLIS.2, MIT) con la integración **nativa de ComfyUI ≥ 0.34** (no usa nvdiffrast/nvdiffrec, cuya licencia NVIDIA es solo para investigación no comercial). Luego renderizar 2-3 sillas **giradas hacia la mesa** en la posición de las originales, con una sombra sobre el plano del piso calculado con la profundidad, y componerlas con las mismas protecciones.
- **Por qué es distinta:** es la única ruta que puede reorientar el mueble (la causa del rechazo: con una sola foto 2D no se puede girar un objeto 3D). El modelo 3D se hace una vez por insumo del catálogo y se reusa en todos los renders.
- **Bloqueo:** necesita una GPU de nube con ComfyUI (TRELLIS.2 pide más VRAM de la que tiene la GTX 1660). No hay llave de RunPod ni de otro proveedor en `.env`.
- **Plan en cuanto haya GPU:** (1) pod de RunPod con ComfyUI ≥ 0.34 y el flujo nativo de TRELLIS.2; (2) GLB de la Crossback desde su foto del catálogo; (3) en local, con la profundidad de la foto: plano del piso, posición y orientación de cada silla vieja (hacia el centro de la mesa), render del GLB con luz del preset y sombra de contacto proyectada al piso; (4) composición con las protecciones; (5) medir igual que los demás.

## Cómo quedaría como "motor de render" en el panel del super admin
Sin integrar todavía; es el diseño para que MrM decida.
- **Dos ejes independientes** en el panel **Procesamiento IA**: el **proveedor** (dónde corre: LOCAL o CLOUD_RUNPOD, P-22, ya existe) y el **motor de render** (qué genera la imagen). Motores: **SDXL (SRS §2.3)** — siempre disponible, opción del SRS y respaldo — y, si MrM lo aprueba, el motor ganador del bake-off.
- Un motor externo se agrega como otra implementación de la misma interfaz que ya usa el worker (`run(kind, payload, progress)`), con su llave cifrada en la base como las de RunPod, "Probar conexión" obligatoria y costo por imagen registrado en cada render.
- **Las protecciones y métricas no cambian de motor:** borrado previo, fondo original fuera de las siluetas, vajilla por homografía, matting de copas y métricas calibradas corren igual sobre la salida de cualquier motor. Si un motor falla o sus métricas marcan el render, se puede reintentar con SDXL (respaldo automático, como P-22).
- Forzado por salón (como el proveedor): un cliente premium puede usar un motor más caro.
- **Llave de caché:** el motor entra en la llave de `AI_RENDER_CACHE` (la misma combinación con otro motor es otro render).

## P-36 · Motor de render elegible (propuesta lista, **sin integrar**; espera el OK de MrM)
**Qué es.** Una extensión del SRS §2.3 que **no lo reemplaza**: el SRS fija SDXL + ControlNet + IP-Adapter para los pasos 3–4.

**En el panel del super admin (Procesamiento IA):**
- Un eje nuevo, **"Motor de render"**, independiente del **proveedor** (LOCAL o CLOUD_RUNPOD, P-22).
- Valores:
  - `FLUX2_KLEIN_4B`: **principal** (Apache-2.0, revisión fijada `e7b7dc27…`).
  - `SDXL_SRS`: **respaldo**, siempre disponible, el del SRS.

**Cómo corre FLUX:**
- Recorte al alcance → FLUX (foto + referencias del catálogo + instrucción generada a partir del pedido) → zona editable estricta → restauración de la foto fuera de ella → verificación de conteo de sillas.
- Las protecciones y métricas actuales corren igual sobre la salida de cualquier motor.

**Respaldo automático (como P-22):** si FLUX falla, tarda más del límite o la verificación marca el render, se reintenta con otra semilla y, si sigue mal, con SDXL. El motor que lo hizo queda registrado en el render.

**Forzado por salón:** igual que el proveedor, un salón puede quedar fijo en un motor.

**Caché:** el motor entra en la llave de `AI_RENDER_CACHE`.

**GPU:** FLUX no corre en la GTX 1660 local (pide ~13 GB), así que el principal en producción necesita el proveedor de nube (P-22). Elegir la GPU (4090 o L40S) depende de medir la meta de < 4 s, y eso requiere una prueba pagada (el OK de MrM).

**Datos y contratos:** las fotos del salón se procesan en la GPU de nube del proveedor ya previsto en P-22; no se suma ningún servicio nuevo de terceros.

**Antes de integrar** (cada uno, con el OK de MrM):
1. Implementar los controles 1–5 de la ronda 3 en el arnés y volver a correr las 24 fotos. Meta: ≥ 18 de 24 aceptables.
2. Medir el tiempo en una GPU de nube.
3. Pruebas de la interfaz del motor y del respaldo.
4. Registrar P-36 en `DECISIONES.md` como propuesta aprobada.

## Qué cambiaría en DECISIONES (si MrM aprueba un motor)
- Nueva propuesta **P-36 · Motor de render elegible**: extensión del SRS §2.3. El SRS fija SDXL + ControlNet + IP-Adapter; un motor de edición por referencias haría los pasos 3-4 de otra forma. Se registraría como extensión con SDXL como opción del SRS y respaldo, nunca como reemplazo.
- Licencia y costo del motor elegido, su endpoint fijo y la política de datos del proveedor (las fotos de los salones salen a un tercero: hay que avisarlo en el contrato del salón).
- Si gana la ruta B: el modelo 3D por insumo del catálogo como dato nuevo (`DECORATION_CATALOG` + archivo GLB), generado una vez al dar de alta la foto.

## Recomendación (ronda 2, 07/11/2026) · **exploratoria**, para que MrM decida; nada se integró
> La revisión independiente (agente mle-reviewer) la marcó como no concluyente: 2 fotos, 1 semilla, medidas de sillas sin calibrar para estas fotos y entradas no idénticas. Se apoya en lo **mirado**. Para decidir en firme hace falta (1) que MrM revise a ciegas los recortes de cada motor y (2) 3 semillas por foto con las versiones fijadas (~1 h de Kaggle).

- **Vestir: c) FLUX.2 [klein] 4B.** Coloca lugares completos a escala y el centro, cambia más sillas a Crossback de roble que b y tarda 4-5 min en una T4 gratis. A vigilar: agrega sillas que no había (la protección no lo evita si caen en la franja de encima de la mesa) y deja Chiavari al fondo.
- **Reestilizar: c) FLUX.2 [klein] 4B**, con b) Qwen-Image-Edit-2511 de segundo: los dos conservan los lugares en su sitio y el número de sillas; c acierta mejor la madera de roble y cambia casi todas las sillas, b deja Chiavari a la derecha y oscurece la madera, y tarda ~4 veces más.
- **a) SDXL** se queda solo como opción del SRS y respaldo: en estas fotos no cambia la forma de las sillas (regenerar dentro de la silueta Chiavari conserva la Chiavari) y el modo Vestir nuevo tiene 3 defectos medidos (zona del centro de mesa = toda la cubierta en mesas cuadradas, copas como bloques, lugares laterales corridos hacia atrás) que se pueden corregir, pero no alcanzan a b ni c en sillas.
- Para integrar un motor hace falta el OK de MrM y lo de las secciones de abajo (P-36, costos de GPU, datos del cliente fuera de su servidor).

## Recomendación de la ronda 1 (06/11/2026, historia)
Con solo el motor a corrido no hay base para elegir entre b, c y d. El motor a confirma por qué la generación "en su lugar" (Sprint 7) gana en pose, número y sombra a cualquier recorte, pero hoy pierde el material (gris azulado): antes de compararlo en serio hay que volver a probarlo con ControlNet Depth, como era en el Sprint 7. Lo que ya se puede decir:
1. **La reorientación es el criterio que decide**: un motor que no gira las sillas hacia la mesa repite el defecto que MrM rechazó, aunque la identidad salga bien.
2. **Fondo:** cualquier motor de edición de imagen completa redibuja todo; con la restauración del fondo fuera de las siluetas el resultado final queda igual de protegido, así que el fondo crudo solo cuenta como señal de cuánto "inventa" el motor.
3. **Costo por render**: a 1 MP, FLUX.2 [klein] ~$0.01 y Qwen ~$0.03 caben en cualquier plan; Nano Banana Pro ($0.15) cuesta 5-15 veces más.
4. Hasta tener las corridas, **SDXL se queda** como motor del producto.
