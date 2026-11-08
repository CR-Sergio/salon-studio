# Diagnóstico del pipeline de ambientación, etapa por etapa

> **Borrador en curso** (encargo de MrM, 07/11/2026). Se completa al terminar la Fase 3. Dataset y método: `datos/dataset-salones/README.md` y `docs/GUIA_ETIQUETADO.md`. **El producto no se ha cambiado**: las fallas de abajo se corrigieron solo en el código de calibración (`services/ai-pipeline/scripts/calibracion.py`) para que el diagnóstico mida lo demás; el producto se corrige después de la revisión de MrM.

## Fallas encontradas en "pedido/lógica del pipeline" (antes de medir los modelos)

| # | Falla | Dónde está en el producto | Qué se ve | Corrección en calibración |
|---|---|---|---|---|
| L1 | **Cubierta, mantel y centro de mesa sobre la unión de TODAS las mesas.** `table_top(m \| vajilla)` hace una sola envolvente convexa con las cubiertas de todas las mesas de la foto; `placement` saca una sola franja central de esa envolvente y `free_spot` se queda con una sola zona libre | `services/ai-pipeline/app/pipeline/render.py:320` (centro de mesa, P-35) y `render.py:322` (mantel, cambio 7) | En fotos con varias mesas (prueba en Kaggle, 07/11/2026): una franja de rosas gigantes cruza el salón en diagonal y el mantel nuevo cubre el piso entre mesas | Cubierta, zona de colocación y espacio libre **por mesa** (cada componente conexo); el pedido solo en la mesa del frente y sus sillas (`calibracion.scope`) |
| L2 | **La vajilla solo apunta a la clase "vajilla".** Desde que el vocabulario separa `copa`, `cubierteria` y `servilleta` (07/11/2026), una foto sin platos detectados no tiene dónde poner copas, cubiertos ni servilletas del catálogo | `services/core-api/app/routers/renders.py:53` (`VAJILLA_CRISTALERIA: ["vajilla"]`) y `services/ai-pipeline/app/pipeline/render.py:151` (el tipo de pieza solo se calcula si el destino es "vajilla") | Reestilizar de una mesa montada sin platos visibles: 4 avisos `NO_TARGET` y la vajilla queda la original (prueba en Kaggle, 07/11/2026) | Cada artículo a su clase propia (plato→vajilla, copa→copa, cubierto→cubierteria, servilleta→servilleta) y tratado como pieza de vajilla de su tipo (`calibracion.plan_own_class`); prueba `tests/test_calibracion.py` reproduce el `NO_TARGET` del producto |

## Estado: calibración de SDXL EN PAUSA (decisión de MrM, 08/11/2026)
MrM revisó las 24 tiras del render D y concluyó que **el camino SDXL + IP-Adapter llegó a su límite** (centros de mesa pegados como textura, sillas que desaparecen, copas opacas). Se pausan B (corrección manual de máscaras), D con máscaras corregidas y E; todo queda guardado tal como está. La validación sigue con FLUX.2 [klein] 4B (`docs/BAKEOFF_MOTORES.md`).

Lo que quedó medido (datos en `datos/reportes/diagnostico/`, fuera de git):

| Etapa | Resultado | Respaldo |
|---|---|---|
| A · Detección (contra las cajas HUMANAS de Open Images, muestra estratificada de 1,769 fotos) | Recall de sillas 82 % (montadas 84 %, base 80 %), de mesas 74 %; 6.9 % de las cajas de silla agrupan 2+ sillas; 1.13 cajas por silla real. "Centro de mesa" aparece en 25 de 25 fotos donde un humano marcó que no había florero; "mesa" en 27 de 30 | 2,956 sillas, 1,265 mesas; los demás "falsos obvios" tienen n < 12 y no se concluyen |
| C · Profundidad (Depth Anything V2, 954 fotos) | Plano del piso incoherente en 25 % (32 % en mesas); tamaño de sillas contra distancia incoherente en 25 % (43 % en jardín). En la foto real de mármol brillante la profundidad es coherente (piso liso, sin huecos por reflejos) | Mide sobre las cajas del detector y la base masiva trae fotos fuera de tema: cota superior; solo 3 fotos de piso brillante en el set evaluado |
| D · Render SDXL, máscaras automáticas + correcciones L1/L2 de calibración (24 fotos, Kaggle T4) | Repintado máximo bajó de 98 % a 51 %; tiempo máximo de 18.2 a 5.2 min. Aún falla: centro como textura plana pegada (~12/24), sillas sin forma Crossback, desaparecidas o fantasma (~10/24), copas opacas o vajilla perdida (3/24), cambios no pedidos fuera de la mesa (3/24). La regla de calibración "mesa del frente" eligió otra mesa en 5/24 | Mirado foto por foto (`D_auto_observaciones.md`, tiras `tiras/D_*.jpg`) |
| B, D con máscaras corregidas, E | En pausa | — |

Conclusión provisional (sin B ni E no se puede separar la máscara del render con números): **la etapa que más daña es el render de SDXL + IP-Adapter**. Las fallas que se ven (textura pegada en vez de objeto, sillas que no cambian de forma) aparecen también en fotos donde la detección y la profundidad están bien, y no las explica la máscara: el inpainting dentro de la silueta vieja conserva la forma vieja y el IP-Adapter copia la textura de la referencia.

## Por completar (si se retoma)
- B (IoU e IoU de borde con máscaras corregidas a mano), D con máscaras corregidas, E (calificación a ciegas de MrM contra las verificaciones automáticas: `E_calificacion.csv`).
- Taxonomía completa por etapa y sección, y las 3 correcciones de mayor impacto con su evidencia.
