# Dataset de salones · diagnóstico del pipeline de ambientación

Pedido de MrM (07/11/2026). Base: `docs/INVESTIGACION_DATASET_SALONES.md`. Solo se versionan este `README.md`, `manifest.csv` y `ATRIBUCIONES.md`. **Las fotos nunca se suben a git** (`datos/*` está en `.gitignore`).

## Niveles
| Carpeta | Qué es | Cómo se usa |
|---|---|---|
| `calibracion_masiva/<sección>/` | Todo lo que pasó la limpieza y el filtro de venue (Open Images V7 + Wikimedia Commons) | Métricas automáticas por etapa (detección, profundidad) |
| `eval_curado/<sección>/` | 40-60 por sección, **revisadas a mano**, con casos difíciles y las 3 fotos reales de MrM | Máscaras corregidas a mano, renders y revisión a ojo |
| `_trabajo/` | Candidatos, bitácoras, modelos y detecciones (intermedio) | Reproducir el armado |

Secciones: `mesas_montadas`, `mesas_base`, `entrada`, `pista_escenario`, `mesa_postres`, `jardin`, `photobooth_arco`, `salon_vacio`.

## Fuentes y licencias
- **Open Images V7**: etiquetas humanas (Confidence 1) de Banquet, Ballroom, Function hall, Wedding reception, Wedding, Tablecloth, Centrepiece, Stage, Photo booth, Wedding cake, Dessert, Buffet, Arch y Garden, más Table∩Chair (tope 5,000). Imágenes "listadas como CC BY 2.0" (Google no garantiza cada una: se guarda autor, URL y licencia por foto). Descarga del bucket oficial y, si no está ahí, de su `OriginalURL`.
- **Wikimedia Commons** (API con extmetadata): solo CC0, dominio público y CC BY (sin SA, NC ni ND).
- **Fotos reales de MrM** (`datos/fotos-reales/mesas/`): licencia `client-consent`; no se publican.
- Prohibido: Google Imágenes, scraping, Pexels, Unsplash, Pixabay y sitios de salones.
- Modelos usados para ordenar: Places365 (solo los pesos, CC BY), YuNet (MIT), Grounding DINO y SigLIP del pipeline.

## Privacidad
- Sin EXIF ni GPS: la orientación se aplica a los píxeles y la imagen se guarda sin metadatos.
- Caras (YuNet, umbral 0.6): si cubren más del 1 % de la foto o hay más de 3, la foto se **excluye** (la gente es el tema); si no, se **difuminan**. Campo `pii_faces`: `none | blurred | excluded`.
- Las fotos curadas se revisan a ojo: una cara que el detector no vio se difumina a mano o la foto sale.

## Clases que se etiquetan a mano (solo `eval_curado`, ~30 fotos)
`silla`, `mesa`, `mantel`, `vajilla` (platos, cubiertos, servilletas y copas juntas: "vajilla/copas"), `centro` (centro de mesa) y `piso`.

### Reglas para casos dudosos
1. **Mantel contra mesa:** si el mantel llega al piso, todo lo que se ve de la mesa es `mantel` (cubierta y caída). `mesa` solo es la madera/estructura visible (patas, cubierta sin mantel).
2. **Silla:** incluye patas, respaldo, cojín y funda. Una silla tapada en parte se etiqueta **solo lo visible** (no se inventa lo oculto). Cada silla es una instancia aparte, aunque estén encimadas.
3. **Vajilla/copas:** platos, plato base, cubiertos, servilletas y copas. Lo que se ve **a través** de una copa no es copa (es mantel o plato).
4. **Centro de mesa:** florero, flores, velas y base del arreglo, todo junto. Un camino de mesa no es centro (es `mantel`).
5. **Piso:** incluye los **reflejos** en piso brillante (un reflejo de silla en el mármol es `piso`, no `silla`). Pasto en exteriores es `piso`.
6. Lo que no es ninguna clase (paredes, cortinas, gente, escenario) se deja sin etiquetar (= fondo).
7. Bordes: pegados al objeto, sin margen; las patas delgadas de Chiavari se trazan aunque midan 2-3 px.

## Ejes de variedad (columnas del manifest)
Altura de cámara (ojo, elevada, cenital), luz (día, cálida interior, noche, LED de color), interior/exterior, forma de mesa (redonda, cuadrada, imperial), tipo de silla (Chiavari/Tiffany, crossback, plegable, con funda, otra), piso (brillante, mate, alfombra, pasto, madera), oclusión (baja, media, alta), resolución (<1 MP, 1-4 MP, >4 MP) y origen (celular, profesional). Casos difíciles marcados en `dificil`: piso brillante con reflejos, sillas delgadas, copas transparentes, sillas encimadas, noche/luz de color, exterior, foto de celular.

## Rúbrica a ojo de un render (Fase 2-E)
`bueno` o `malo`, y si es malo, la falla de la lista fija (ver `docs/DIAGNOSTICO_PIPELINE.md`).
