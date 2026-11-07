# Bake-off de motores de render · "Prueba mesas"

> Pedido de MrM (06/11/2026) tras rechazar las sillas por "recorte pegado". **No se integra ningún motor nuevo al producto**: esto es para que MrM decida. Skills de ECC: search-first, benchmark-methodology, eval-harness, fal-ai-media (`docs/GUIA_ECC.md`).
> Script: `services/ai-pipeline/scripts/bakeoff.py`. Resultados e imágenes: `datos/reportes/bakeoff/` (fuera de git: foto de un cliente).

## Estado
| Motor | Estado |
|---|---|
| a) SDXL del SRS, sillas del Sprint 7 + protecciones | ✅ corrido en la GTX 1660 |
| b) FLUX.2 [klein] 4B | ⏸ **falta `FAL_KEY` en `.env`** (el script está listo; se salta solo) |
| c) Qwen-Image-Edit-2511 | ⏸ **falta `FAL_KEY` en `.env`** |
| d) Nano Banana Pro | ⏸ **falta `FAL_KEY` en `.env`** |
| Ruta B · TRELLIS.2 (3D) | ⏸ **falta una GPU de nube** (llave de RunPod u otro proveedor con ComfyUI ≥ 0.34) |

Cuando MrM ponga `FAL_KEY` (y la llave de la GPU de nube), se corre el mismo comando y se completan las tablas de abajo; el método no cambia.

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

## Qué cambiaría en DECISIONES (si MrM aprueba un motor)
- Nueva propuesta **P-36 · Motor de render elegible**: extensión del SRS §2.3. El SRS fija SDXL + ControlNet + IP-Adapter; un motor de edición por referencias haría los pasos 3-4 de otra forma. Se registraría como extensión con SDXL como opción del SRS y respaldo, nunca como reemplazo.
- Licencia y costo del motor elegido, su endpoint fijo y la política de datos del proveedor (las fotos de los salones salen a un tercero: hay que avisarlo en el contrato del salón).
- Si gana la ruta B: el modelo 3D por insumo del catálogo como dato nuevo (`DECORATION_CATALOG` + archivo GLB), generado una vez al dar de alta la foto.

## Recomendación (provisional)
Con solo el motor a corrido no hay base para elegir entre b, c y d. El motor a confirma por qué la generación "en su lugar" (Sprint 7) gana en pose, número y sombra a cualquier recorte, pero hoy pierde el material (gris azulado): antes de compararlo en serio hay que volver a probarlo con ControlNet Depth, como era en el Sprint 7. Lo que ya se puede decir:
1. **La reorientación es el criterio que decide**: un motor que no gira las sillas hacia la mesa repite el defecto que MrM rechazó, aunque la identidad salga bien.
2. **Fondo:** cualquier motor de edición de imagen completa redibuja todo; con la restauración del fondo fuera de las siluetas el resultado final queda igual de protegido, así que el fondo crudo solo cuenta como señal de cuánto "inventa" el motor.
3. **Costo por render**: a 1 MP, FLUX.2 [klein] ~$0.01 y Qwen ~$0.03 caben en cualquier plan; Nano Banana Pro ($0.15) cuesta 5-15 veces más.
4. Hasta tener las corridas, **SDXL se queda** como motor del producto.
