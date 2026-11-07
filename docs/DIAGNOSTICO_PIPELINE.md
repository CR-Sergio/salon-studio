# Diagnóstico del pipeline de ambientación, etapa por etapa

> **Borrador en curso** (encargo de MrM, 07/11/2026). Se completa al terminar la Fase 3. Dataset y método: `datos/dataset-salones/README.md` y `docs/GUIA_ETIQUETADO.md`. **El producto no se ha cambiado**: las fallas de abajo se corrigieron solo en el código de calibración (`services/ai-pipeline/scripts/calibracion.py`) para que el diagnóstico mida lo demás; el producto se corrige después de la revisión de MrM.

## Fallas encontradas en "pedido/lógica del pipeline" (antes de medir los modelos)

| # | Falla | Dónde está en el producto | Qué se ve | Corrección en calibración |
|---|---|---|---|---|
| L1 | **Cubierta, mantel y centro de mesa sobre la unión de TODAS las mesas.** `table_top(m \| vajilla)` hace una sola envolvente convexa con las cubiertas de todas las mesas de la foto; `placement` saca una sola franja central de esa envolvente y `free_spot` se queda con una sola zona libre | `services/ai-pipeline/app/pipeline/render.py:320` (centro de mesa, P-35) y `render.py:322` (mantel, cambio 7) | En fotos con varias mesas (prueba en Kaggle, 07/11/2026): una franja de rosas gigantes cruza el salón en diagonal y el mantel nuevo cubre el piso entre mesas | Cubierta, zona de colocación y espacio libre **por mesa** (cada componente conexo); el pedido solo en la mesa del frente y sus sillas (`calibracion.scope`) |
| L2 | **La vajilla solo apunta a la clase "vajilla".** Desde que el vocabulario separa `copa`, `cubierteria` y `servilleta` (07/11/2026), una foto sin platos detectados no tiene dónde poner copas, cubiertos ni servilletas del catálogo | `services/core-api/app/routers/renders.py:53` (`VAJILLA_CRISTALERIA: ["vajilla"]`) y `services/ai-pipeline/app/pipeline/render.py:151` (el tipo de pieza solo se calcula si el destino es "vajilla") | Reestilizar de una mesa montada sin platos visibles: 4 avisos `NO_TARGET` y la vajilla queda la original (prueba en Kaggle, 07/11/2026) | Cada artículo a su clase propia (plato→vajilla, copa→copa, cubierto→cubierteria, servilleta→servilleta) y tratado como pieza de vajilla de su tipo (`calibracion.plan_own_class`); prueba `tests/test_calibracion.py` reproduce el `NO_TARGET` del producto |

## Por completar
- Etapa A (detección), B (máscaras), C (profundidad), D (render, máscaras automáticas contra corregidas), E (verificaciones contra el ojo).
- Taxonomía de fallas por etapa y sección, tiras de ejemplo, etapa que más daña y las 3 correcciones de mayor impacto.
