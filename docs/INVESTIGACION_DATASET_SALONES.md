# Arma tu set de salones con licencias limpias

La respuesta corta: **la fuente abierta más grande y segura para un SaaS comercial es Open Images V7**, cuyas anotaciones son CC BY 4.0 y cuyas imágenes figuran como CC BY 2.0. Además tiene etiquetas de eventos como Banquet, Ballroom, Function hall, Tablecloth, Centrepiece, Photo booth, Stage y Wedding cake ([Open Images V7](https://storage.googleapis.com/openimages/web/factsfigures_v7.html)). La segunda fuente es **Wikimedia Commons**, con la licencia de cada archivo disponible por API, y la tercera **Openverse/Flickr**, filtrando solo CC0, PDM y CC BY. Pexels y Unsplash quedan fuera porque sus términos restringen de forma explícita el uso para machine learning y la descarga masiva. ADE20K, SUN y Places365 quedan fuera porque solo permiten investigación o porque las imágenes pertenecen a terceros. Con estas fuentes alcanza para un **set de evaluación de unas 300–400 fotos** (unas 40–60 por sección) pero no para un entrenamiento serio. Hay **cuatro huecos que ninguna fuente abierta llena**: pista de baile, entrada/recepción, salón vacío y estilo de salón mexicano. Esos huecos se cubren con fotos propias o de salones aliados con permiso por escrito. Lo que importa al final no es la cantidad de fotos. Importa que el set esté **estratificado** (silla Chiavari contra Tiffany, piso de mármol brillante contra pasto, luz LED de color contra luz de día) y **etiquetado a mano**, porque eso es lo que muestra en qué parte falla el pipeline (Depth Anything V2 → Grounding DINO + SAM 2 → SDXL/Qwen-Image-Edit/FLUX.2 klein). Aviso: esto no es asesoría legal, y la ley mexicana (LFDA) sobre minería de datos y entrenamiento de IA no se investigó.

## Tres fuentes pasan el filtro legal y cinco no

Ninguna plataforma dice "sí, puedes entrenar IA con esto". Lo que permite usar una foto es **la licencia de cada imagen** más las reglas de la plataforma de donde la descargas. Por eso conviene separar las fuentes según esos dos criterios.

**Open Images V7** es la base. Google declara que "las anotaciones están licenciadas bajo CC BY 4.0" y que "las imágenes están listadas como CC BY 2.0", aunque aclara que no garantiza el estado de la licencia de cada imagen ([Open Images V7](https://storage.googleapis.com/openimages/web/factsfigures_v7.html)). En la práctica tienes que guardar la atribución (autor, URL y licencia) y volver a verificar las imágenes que vayas a usar. El dataset tiene unos 9 millones de imágenes. Sus clases de "caja" (con bounding box) cubren objetos genéricos como Table, Chair, Wine glass, Plate, Candle, Cake, Vase, Balloon, Curtain, Lantern y Tent. **Chandelier, Tablecloth, Centrepiece y Stage existen solo como etiqueta de imagen, sin caja ni máscara** ([clases con caja](https://storage.googleapis.com/openimages/v7/oidv7-class-descriptions-boxable.csv)). No existe una clase "Dance floor", solo "Dance" ([descripciones de clases](https://storage.googleapis.com/openimages/v7/oidv7-class-descriptions.csv)).

**Wikimedia Commons** no pide llave de API y regresa la licencia de cada archivo en `extmetadata` (LicenseShortName, Artist, UsageTerms, AttributionRequired, LicenseUrl) ([API de Commons](https://commons.wikimedia.org/w/api.php?action=query&generator=categorymembers&gcmtitle=Category:Ballrooms&gcmtype=file&prop=imageinfo&iiprop=url|extmetadata&format=json)). También da la imagen original en resolución completa. **Openverse** sirve como buscador: permite filtrar por `license=cc0,pdm,by` y `license_type=commercial`, y regresa un texto de atribución listo para usar. Pero sus términos dicen "no debes hacer scraping del catálogo" y no garantizan las licencias ([Términos de Openverse](https://docs.openverse.org/terms_of_service.html)). Lo correcto es usarlo para descubrir fotos y descargarlas desde la fuente original (Commons o Flickr). **Flickr** no menciona la IA en sus términos de API. Considera "comercial" cualquier app cuyo propósito principal sea generar ingresos (hay que pedir una llave comercial) y exige respetar las restricciones que cada dueño pone a sus fotos ([Términos de API de Flickr](https://www.flickr.com/help/terms/api)).

Dentro de Creative Commons, la licencia más limpia para un pipeline que *edita* fotos es **CC0, PDM o CC BY**. CC BY-SA tiene cláusula "compartir igual", y se puede argumentar que alcanza a las imágenes editadas que produce el pipeline. NC (no comercial) y ND (sin derivados) se excluyen siempre.

Las fuentes descartadas y sus razones:

| Fuente | Por qué no | Evidencia |
|---|---|---|
| Pexels | Prohíbe la recolección automatizada "para fines de machine learning" y la copia masiva o sistemática sin permiso | [Términos de Pexels](https://www.pexels.com/terms-of-service/) |
| Unsplash | El uso "con fines de machine learning y/o inteligencia artificial" está restringido y te manda a su programa de datos; también exige usar los enlaces de imagen de ellos (hotlinking) | [Ayuda de Unsplash](https://help.unsplash.com/en/articles/2612332-what-do-you-mean-by-compiling-images-to-replicate-a-similar-or-competing-service), [Guías de API](https://help.unsplash.com/en/articles/2511245-unsplash-api-guidelines) |
| Pixabay | "No se permiten descargas masivas sistemáticas"; no se pudieron leer los términos completos, así que trátalo como "no" sin permiso escrito | [API de Pixabay](https://pixabay.com/api/docs/) |
| ADE20K | "Solo para investigación no comercial y educación", y la restricción alcanza también al empleador | [Términos de ADE20K](https://ade20k.csail.mit.edu/terms/) |
| SUN397 | "Las imágenes son solo para fines de investigación" | [SUN](https://vision.princeton.edu/projects/2010/SUN/) |
| Places365 | Las imágenes pertenecen a sus dueños; solo los modelos CNN son CC BY; la descarga heredada es "para investigación" | [Places365 GitHub](https://github.com/CSAILVision/places365), [Descarga](http://places2.csail.mit.edu/download.html) |
| COCO/LVIS | Las anotaciones son CC BY 4.0, pero las imágenes se rigen por los términos de Flickr y "el usuario asume toda la responsabilidad" | [Términos de COCO](https://huggingface.co/datasets/shunk031/MSCOCO/raw/main/README.md) |

Un detalle útil sobre Places365: **los pesos del modelo sí son CC BY** ([Places365 GitHub](https://github.com/CSAILVision/places365)). Puedes usar ese clasificador comercialmente para ordenar tus propias fotos en banquet_hall, ballroom, formal_garden o stage, aunque no puedas usar sus imágenes. Hypersim es CC BY-SA 3.0, sintético y sin salones de eventos confirmados ([Hypersim](https://github.com/apple/ml-hypersim)), así que no ayuda aquí. En Hugging Face y Kaggle no apareció ningún dataset de salones con licencia clara ([ejemplo sin licencia](https://huggingface.co/datasets/97XingChen/wedding)).

## Mesas y postres sobran; pista, entrada y salón vacío no

Las cifras de Open Images de la tabla son conteos **de positivos verificados por humanos, solo del split de entrenamiento** ([etiquetas humanas de train](https://storage.googleapis.com/openimages/v7/oidv7-train-annotations-human-imagelabels.csv)). Los splits de validación y prueba agregarían algunas más. Ojo: muchas de esas fotos son instantáneas de Flickr con gente, así que la cantidad útil después de curarlas a mano será mucho menor. Las cifras de Commons son archivos directos en la categoría, sin contar subcategorías ([API de Commons](https://commons.wikimedia.org/w/api.php)). En Openverse, 240 es el tope para usuarios anónimos y significa "al menos 240" ([API de Openverse](https://api.openverse.org/v1/images/?q=banquet%20hall&page_size=1)).

| Sección | Open Images V7 (train, verificados) | Commons (categoría) | Openverse comercial | Cobertura |
|---|---|---|---|---|
| Mesas montadas / base | Tablecloth 1,155; Centrepiece 598; Banquet 400; Wine glass 5,600 | Banquets 173; Wedding receptions 127; Chiavari chairs 12 | "chiavari chairs": **solo 5** | Buena para mesas, pobre para sillas específicas |
| Entrada / recepción | Sin etiqueta directa | Event venues 50; Wedding venues 46 | "event venue entrance" 240+ (resultados ruidosos) | **Corta** |
| Pista y escenario | Stage 2,073; Ballroom 382 (sin "Dance floor") | Dance floors 79; Ballrooms 48 | "dance floor wedding" 240+ | **Corta para pista** |
| Mesa de postres / candy bar | Dessert 15,616; Wedding cake 3,528; Buffet 418 | No existe categoría "Dessert tables" ni "Candy buffets" | "dessert table wedding" 122 | Buena |
| Jardín para eventos | Garden 918 | Wedding venues 46 | "garden wedding venue" 240+ | Media |
| Photo booth / arco floral | Photo booth 171; Arch 1,846; Floral design 816 | Photo booths 44 | "floral arch wedding": **solo 17** | Media para booth, pobre para arco |
| Salón vacío | Function hall 441; Interior design 1,078 (sin etiqueta "vacío") | Function halls 17; Banquet halls 28 | "empty ballroom" 240+ | **Corta**, requiere selección manual |
| Estilo mexicano | Ninguna etiqueta | Event venues in Mexico: **8**; Weddings in Mexico: **0** | — | **Casi nula** |

Fuentes de las cifras de Commons y Openverse: [API de Commons](https://commons.wikimedia.org/w/api.php), [API de Openverse](https://api.openverse.org/v1/images/).

La tabla muestra un patrón claro. Las búsquedas de nicho son las que mejor revelan cuántas fotos realmente sobreviven al filtro comercial: "chiavari chairs" cae de 96 resultados a 5 con licencia comercial, y "floral arch wedding" de 85 a 17 ([API de Openverse](https://api.openverse.org/v1/images/)). En total, después del filtrado manual, espera **del orden de 1,000 a 3,000 fotos usables** sumando Commons, Openverse/Flickr y Open Images. Esta cifra es una estimación de la investigación, no un conteo. Alcanza para evaluar y ajustar parámetros, pero se queda corta para entrenar. Además, las fotos abiertas son mayormente de bodas y hoteles de Estados Unidos y Europa, con pocos salones de fiestas, XV años o jardines mexicanos.

La forma de llenar los huecos es **tomar fotos tú o pedírselas a salones aliados, con permiso por escrito**. Ese permiso debe decir que las fotos se pueden usar para probar, ajustar y entrenar modelos de IA dentro de un producto comercial. En el manifiesto se registran con licencia `own` o `client-consent` y se archiva el documento en `licenses/`. Una sesión de una tarde en cada salón aliado, con el salón vacío, a medio montar y montado, desde altura de ojo, elevada y en gran angular, rinde más para las secciones débiles que semanas de búsqueda en Commons. También te da algo que ninguna fuente abierta tiene: **pares "antes/después" del mismo encuadre**, que son exactamente lo que necesita un LoRA de edición.

## La descarga programática debe guardar la atribución desde el primer byte

Cada fuente necesita una ruta distinta, pero la regla es la misma: **ninguna imagen entra al disco sin su fila en el manifiesto** (URL, autor, licencia y texto de atribución).

**Open Images V7.** Descarga `oidv7-class-descriptions.csv` y el CSV de etiquetas humanas (2.74 GB, unos 58.8 millones de filas) ([etiquetas humanas](https://storage.googleapis.com/openimages/v7/oidv7-train-annotations-human-imagelabels.csv)). Fíltralo por streaming con `Confidence == 1` y los IDs de clase relevantes, por ejemplo Banquet `/m/03ft6m`, Ballroom `/m/04bvzm`, Function hall `/m/08svdv`, Tablecloth `/m/05677z`, Centrepiece `/m/047rwq3`, Photo booth `/m/08gjgc`, Stage `/m/04_5hy`, Wedding cake `/m/022p83`, Garden `/m/0bl0l` y Wedding reception `/m/09qd1` ([descripciones de clases](https://storage.googleapis.com/openimages/v7/oidv7-class-descriptions.csv)). Cruza conjuntos (por ejemplo, Wedding ∩ Table para mesas, o Function hall ∪ Ballroom ∪ Banquet para salón). Luego descarga con el `downloader.py` oficial o con FiftyOne (`load_zoo_dataset("open-images-v7", classes=[...], max_samples=...)`). Según la investigación, el CSV de `image_ids` trae columnas OriginalURL, Author y License por imagen. Úsalas para quedarte solo con CC BY y generar la atribución. Este detalle y los parámetros de FiftyOne vienen de conocimiento previo, no de documentación consultada; verifícalos antes de confiar en ellos.

**Wikimedia Commons.** Recorre categorías con `generator=categorymembers&gcmtype=file&prop=imageinfo&iiprop=url|extmetadata&iiextmetadatafilter=LicenseShortName|License|Artist|UsageTerms|AttributionRequired|LicenseUrl` ([API de Commons](https://commons.wikimedia.org/w/api.php)). Conserva solo `LicenseShortName` que empiece con CC0, "Public domain" o CC BY (sin SA). La API corta rápido con el error "You are making too many requests" si no la usas bien. Manda un User-Agent descriptivo con tu correo, pon pausas entre peticiones y sigue las [buenas prácticas de rate limit](https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits).

**Openverse → Flickr/Commons.** Como anónimo tienes **20 peticiones por minuto, 200 al día y un tope de 240 resultados por búsqueda** ([API de Openverse](https://api.openverse.org/v1/images/?q=ballroom)). Registra una app con los endpoints `register` y `token` (y verifica el correo) para subir los límites ([esquema de Openverse](https://api.openverse.org/v1/schema/)). Busca con `license=cc0,pdm,by`, guarda `foreign_landing_url`, `creator`, `license`, `license_version` y `attribution`, y descarga desde la página de origen. En Flickr pide la llave comercial. Los IDs de licencia del parámetro `license=` (4 = CC BY 2.0, 9 = CC0, 10 = PDM, más los IDs nuevos de CC 4.0) no se verificaron en esta investigación; confírmalos con `flickr.photos.licenses.getInfo`.

Una advertencia práctica: Flickr pide no "almacenar fotos más allá de periodos razonables" ([Términos de API de Flickr](https://www.flickr.com/help/terms/api)). Para un set offline, prefiere descargar desde la página original del autor, donde manda la licencia CC, y guarda una captura de esa licencia en `licenses/`. Openverse no garantiza nada ([Términos de Openverse](https://docs.openverse.org/terms_of_service.html)), así que la licencia que cuenta es la que dice la página de origen el día que descargaste. Por eso el manifiesto lleva `date_acquired` y `license_verified_by`.

## Cuarenta a sesenta fotos por sección bastan para encontrar fallas

No hay un benchmark publicado de "ambientación de salones", así que el tamaño sale de la estadística. En segmentación, una métrica promedio con intervalo de confianza de ±0.5% necesita **unas 100–200 imágenes si los resultados son consistentes, y más de 1,000 si varían mucho** ([Jurdi et al.](https://arxiv.org/abs/2307.10926v1)). PIE-Bench, una referencia común para edición guiada por texto, usa **700 imágenes repartidas en 10 tipos de edición**, unas 70 por tipo ([PIE-Bench](https://arxiv.org/pdf/2310.01506)). Tu objetivo es *encontrar dónde falla* el pipeline, no publicar una cifra exacta. Por eso la recomendación es **40–60 fotos por sección, con 60 para mesas montadas y 60 para mesas base, unas 300–400 en total**. Piensa en un caso concreto: con 30 fotos en una rebanada (por ejemplo, Chiavari sobre mármol) y una tasa de falla del 20%, el intervalo de confianza al 95% es de más o menos ±14 puntos. Alcanza para detectar que esa rebanada es mala, pero no para decidir entre dos modelos parecidos. Cuando una rebanada salga mala, agrégale fotos.

| Sección | Fotos de evaluación | Fuente principal |
|---|---|---|
| Mesas montadas | 60 | Open Images + Commons + fotos propias (sillas específicas) |
| Mesas base (mantel liso + sillas) | 60 | Fotos propias/aliados + Open Images |
| Entrada / recepción | 40 | Fotos propias/aliados + Commons |
| Pista y escenario | 40 | Commons (Dance floors) + Open Images (Stage) + fotos propias |
| Mesa de postres / candy bar | 40 | Open Images + Openverse |
| Jardín | 40 | Open Images (Garden) + fotos propias |
| Photo booth / arco floral | 40 | Open Images + Commons + fotos propias (arco) |
| Salón vacío | 40 | Fotos propias/aliados (casi nada abierto) |

**Para un LoRA** las cifras son otras. Una guía práctica (no revisada por pares) sugiere 20–50 imágenes para un estilo y **50–200 pares antes/después para un modelo de edición**, y dice que "la variedad importa más que la cantidad". Recomienda entrenar a 1024 px (resolución nativa de SDXL, FLUX y Qwen-Image), con *bucketing* por relación de aspecto en lugar de recortes cuadrados, y revisar siempre los captions automáticos ([guía de LoRA](https://andrewaltimit.github.io/Documentation/docs/ai-ml/lora-training.html)). La regla más importante: **separa entrenamiento y evaluación por salón, no por foto**. Si dos fotos del mismo salón quedan una en cada lado, el modelo "se sabe" el salón y la evaluación te miente. FiftyOne tiene `compute_leaky_splits` justo para detectar esto ([FiftyOne Brain](https://beta-docs.voxel51.com/fiftyone_concepts/brain)).

Cada foto se etiqueta en el manifiesto con estos **ejes de variedad**, y cada valor debería tener al menos unas 10 fotos: altura de cámara (ojo, elevada, cenital), ángulo (frontal, 3/4, gran angular), luz (día, cálida interior, noche, LED de color), interior o exterior, forma de mesa (redonda, cuadrada, imperial), tipo de silla (Chiavari, Tiffany transparente, crossback, plegable, con funda), piso (mármol brillante, mate, alfombra, pasto, pista de madera), oclusión (baja, media, alta), resolución (<1 MP, 1–4 MP, >4 MP) y origen (celular, cámara profesional, render). Aparte, arma **subsets "difíciles"** dirigidos a las fallas que ya se esperan: patas delgadas de Chiavari, copas transparentes sobre mármol brillante, filas de sillas encimadas, paredes de espejo, escenas con LED de color y tomas abiertas donde la escala es ambigua.

## Etiqueta con pre-anotación y mide cada etapa por separado

**El pre-etiquetado ahorra horas, pero sesga si no lo corriges todo.** Label Studio tiene un backend listo de Grounding DINO + SAM. Le das prompts de texto (también en lote desde Data Manager), con la sintaxis `prompt_label` asocias la frase del prompt a una clase, y `USE_SAM=true` genera máscaras tipo BrushLabels. Se recomienda GPU ([tutorial de Label Studio](https://docs.humansignal.com/tutorials/grounding_sam)). CVAT trae SAM y SAM 2 como interactores (puntos y cajas) y anotación automática en lote, pero su documentación no menciona Grounding DINO ([CVAT](https://docs.cvat.ai/docs/annotation/auto-annotation/_print/)). El flujo es este. Corre *tu mismo* Grounding DINO + SAM 2 sobre todo el set, guarda esas predicciones aparte y cárgalas como pre-anotación. Corrige **el 100% de las fotos de evaluación** y pide a una segunda persona que revise entre 10% y 20%. Al final exporta a COCO (RLE o polígonos). Si evalúas el pipeline contra etiquetas que salieron de él mismo sin corregirlas a fondo, las métricas salen infladas. PIE-Bench insiste en que la máscara anotada a mano es "crucial" para que las métricas sean correctas ([PIE-Bench](https://arxiv.org/pdf/2310.01506)).

Antes de etiquetar, escribe **reglas para los casos dudosos** en `README.md`. Mantel contra mesa cuando el mantel llega al piso. Copa contra vajilla. Si el centro de mesa incluye las velas. Si los reflejos en el mármol cuentan como piso (sí, con un atributo `reflection`). Las sillas incluyen patas y respaldo, y las tapadas llevan el atributo `occluded`.

**Las métricas van por etapa**, para saber cuál de los modelos falló:

| Etapa | Métrica | Qué revela |
|---|---|---|
| Profundidad (Depth Anything V2) | Coherencia del plano del piso con las bases de mesas y sillas; orden correcto en las oclusiones | Errores de escala más adelante |
| Detección (Grounding DINO) | Precisión y recall por clase con IoU 0.5; falsos positivos por imagen | Clases inventadas u objetos que no detecta |
| Máscaras (SAM 2) | IoU por clase + una métrica de borde (Boundary IoU) | Patas de Chiavari perdidas que el IoU de área no ve |
| Edición (SDXL/Qwen/FLUX) | LPIPS/SSIM/PSNR **fuera de la máscara**; distancia de estructura DINO; CLIP global y de la región editada | Si cambió lo que no debía, si respetó la estructura |
| Inserción | Similitud DINOv2/CLIP-I contra la referencia; altura de la caja contra la altura esperada por profundidad (marcar fuera de 0.8–1.25) | Deriva de identidad, escala incorrecta |
| Humano | Rúbrica 1–5: realismo, posición y escala, física (sombras y reflejos), fondo intacto, estilo pedido; 2 evaluadores con acuerdo | Lo que las métricas no captan |

Las métricas de edición siguen la propuesta de PIE-Bench: preservación del fondo calculada fuera de la máscara anotada y distancia de estructura con autosimilitud de DINO-ViT ([PIE-Bench](https://arxiv.org/pdf/2310.01506)). PixLens propone una idea parecida: usar detección + SAM para comprobar que la edición cayó en el objeto correcto y dejó intacto lo demás ([PixLens](https://arxiv.org/pdf/2410.05710)). Las métricas DINOv2/CLIP-I y Boundary IoU son estándar, pero no se respaldaron con fuentes en esta investigación, y no existen umbrales "aceptables" de LPIPS o SSIM para este dominio. Esos umbrales los vas a tener que fijar tú con la rúbrica humana.

Cada falla se etiqueta con una **taxonomía fija**: clase falsa positiva, objeto omitido, máscara parcial (partes delgadas), instancias fusionadas (sillas encimadas), reflejo etiquetado como objeto, objeto transparente omitido, máscara que se sale al fondo, escala incorrecta, perspectiva incorrecta, iluminación que no cuadra, sombra o reflejo faltante, objetos alucinados, deriva de textura o identidad, y artefactos en la costura de la máscara. Luego cargas imágenes, ground truth, predicciones y etiquetas del manifiesto en **FiftyOne**, y calculas métricas por rebanada (por ejemplo `chair_type=chiavari AND floor=glossy`). `compute_hardness` marca dónde duda el modelo sin necesitar ground truth, y `compute_mistakenness` encuentra objetos omitidos y anotaciones mal hechas ([FiftyOne Brain](https://beta-docs.voxel51.com/fiftyone_concepts/brain)). **Cleanlab** `find_label_issues` ordena las imágenes por calidad de etiqueta y detecta cajas faltantes, de clase equivocada o mal colocadas ([Cleanlab](https://docs.cleanlab.ai/stable/cleanlab/object_detection/filter.html)).

### Duplicados, caras y metadatos se limpian antes de etiquetar

Para **duplicados exactos**, dHash con distancia 0 tiene recall de 1.0 y es el método más rápido. Para **casi-duplicados** (la misma toma recortada o recomprimida) el hashing funciona mal, y conviene usar embeddings CNN con umbral entre 0.5 y 0.9 ([benchmarks de imagededup](https://idealo.github.io/imagededup/user_guide/benchmarks)). Borra los duplicados exactos. Los casi-duplicados (mismo salón, otra toma) se quedan, pero agrupados con `near_dup_group` y siempre en el mismo split. Para **metadatos**, primero copia al manifiesto lo útil (marca y modelo de cámara, fecha, resolución original) y nunca el GPS. Después limpia con `exiftool -all= --Orientation -overwrite_original -r ./carpeta` y verifica con `exiftool -gps:all -make -model`. Conserva la orientación: si la borras, las fotos que dependían de esa bandera salen giradas ([guía de exiftool](https://dev.to/orthogonalinfo/strip-gps-and-exif-from-a-whole-folder-of-photos-before-you-publish-local-no-upload-246n)). Para **caras**, pasa un detector (RetinaFace o YuNet de OpenCV; ninguno se verificó con fuente aquí). Descarta las fotos donde la gente es el tema principal, difumina las caras incidentales sobre una copia y registra `pii_faces: none|blurred|excluded`. Mide la preservación del fondo sobre la misma imagen difuminada que entra al pipeline. Una licencia CC cubre los derechos de autor del fotógrafo, pero no la imagen de las personas que aparecen. Por eso conviene preferir tomas sin gente. La LFPDPPP mexicana no se investigó.

### Manifiesto y carpetas

El manifiesto (CSV o JSONL, una fila por foto) es la fuente de verdad:

```
image_id, file_path, sha256, phash, section, split (eval|lora_train|holdout), venue_id,
source_url, author, license, attribution_text, license_verified_by, date_acquired,
camera_type, camera_make_model, width, height, cam_height, view_angle, lighting, indoor_outdoor,
table_shape, chair_type, floor_type, floor_gloss (0-2), occlusion, people_present,
pii_faces, exif_stripped, near_dup_group, annotation_status (auto|corrected|reviewed), annotator, notes
```

Valores de `section`: `banquet_set | banquet_bare | entrance | dancefloor_stage | dessert_table | garden | photobooth_arch | empty_hall`. Valores de `license`: `CC0 | PDM | CC-BY-2.0 | CC-BY-4.0 | own | client-consent`.

```
venue_staging_eval/
  README.md                 # definiciones de clases, reglas de casos dudosos, rúbrica
  manifest.csv              # fuente de verdad
  licenses/                 # capturas de licencia por foto y permisos firmados de salones
  images/
    raw/                    # originales privados (opcional, no se comparten)
    clean/                  # sin EXIF, caras difuminadas; lo que usa el pipeline
      banquet_set/ banquet_bare/ entrance/ dancefloor_stage/
      dessert_table/ garden/ photobooth_arch/ empty_hall/
  annotations/
    gt_coco.json            # máscaras corregidas por humanos (COCO RLE)
    auto_coco.json          # predicciones crudas de Grounding DINO + SAM 2
  edits/
    requests.jsonl          # por foto: instrucción, referencia IP-Adapter, id de máscara objetivo
    outputs/<version_modelo>/<image_id>.png
  eval/
    metrics_<version_modelo>.csv
    human_ratings.csv
    failures.csv            # image_id, etapa, etiqueta_de_falla
  lora_train/               # SOLO salones distintos a los de eval; imagen + caption .txt
```

## Plan paso a paso

1. **Semana 1: reglas y esqueleto.** Crea la estructura de carpetas, el `manifest.csv` vacío con el esquema y el `README.md` con las clases, las reglas de casos dudosos y la lista de licencias permitidas (CC0, PDM, CC BY, own, client-consent). Redacta la carta de permiso para salones aliados y pásala por revisión legal.
2. **Semana 1: Open Images.** Descarga los dos CSV de clases y el de etiquetas humanas. Filtra por streaming con `Confidence==1` y los IDs de la tabla, cruza conjuntos por sección y descarga unas 3–5 veces la meta de cada sección (unas 200 por sección). Por cada imagen escribe su fila con autor, URL, licencia y atribución.
3. **Semana 1–2: Commons y Openverse.** Recorre por API las categorías Banquets, Wedding receptions, Dance floors, Ballrooms, Photo booths, Wedding venues, Function halls, Banquet halls, Chiavari chairs y Event venues in Mexico, más sus subcategorías. Usa User-Agent con correo y pausas. Registra la llave de Openverse, busca con `license=cc0,pdm,by` y descarga desde la página de origen. Guarda captura de cada licencia.
4. **Semana 2: limpieza.** Corre dHash (exactos, se borran) y embeddings CNN (casi-duplicados, se agrupan). Clasifica con el CNN de Places365 (pesos CC BY) para pre-ordenar por sección. Pasa el detector de caras, copia el EXIF útil al manifiesto y limpia con exiftool conservando la orientación.
5. **Semana 2: curaduría.** Revisa a mano y elige 40–60 fotos por sección, cubriendo los ejes de variedad (mínimo 10 por valor) y los subsets difíciles. Lleva la cuenta de qué secciones y valores quedan cortos.
6. **Semana 2–3: sesiones en salones aliados.** Con el permiso firmado, fotografía salón vacío, entrada, pista, mesas base y mesas montadas, idealmente las mismas tomas antes y después del montaje. Prioriza sillas Chiavari, Tiffany y crossback, pisos de mármol brillante, luces LED y jardines mexicanos. Asigna `venue_id` y decide desde ya qué salones van a `eval` y cuáles a `lora_train`.
7. **Semana 3: pre-etiquetado y corrección.** Corre tu Grounding DINO + SAM 2, guarda `auto_coco.json` e impórtalo en Label Studio (backend Grounded SAM) o CVAT (SAM 2). Corrige el 100% de las fotos de evaluación, pide una segunda revisión del 10–20% y exporta `gt_coco.json`.
8. **Semana 3: peticiones de edición.** Escribe en `requests.jsonl` una o varias instrucciones por foto (vestir mesa base, cambiar silla, agregar arco floral) con su referencia y su máscara objetivo.
9. **Semana 4: primera corrida.** Corre el pipeline completo, calcula las métricas por etapa y guárdalas en `metrics_<version>.csv`. Haz la rúbrica humana con 2 evaluadores sobre un subset y etiqueta cada falla con la taxonomía en `failures.csv`.
10. **Semana 4: análisis por rebanadas.** Carga todo en FiftyOne, calcula métricas por combinación de ejes, ordena por hardness y mistakenness, y corre Cleanlab para encontrar errores de etiqueta. Corrige el ground truth y repite.
11. **Después: iteración.** Agrega fotos a las rebanadas malas hasta tener unas 30 por rebanada problemática. Ajusta los umbrales de Grounding DINO y la dilatación de máscaras, y compara versiones del pipeline contra el mismo set congelado.
12. **Si haces LoRA:** usa solo salones de `lora_train` (50–200 pares antes/después a 1024 px con bucketing y captions revisados) y corre `compute_leaky_splits` antes de entrenar. Evalúa siempre contra el set congelado de `eval`.

## Conclusión

La parte difícil no es conseguir fotos con licencia, sino que las fotos con licencia **no se parecen a tu cliente**. Lo abierto está sesgado hacia bodas anglosajonas fotografiadas con gente, y tu producto va a recibir fotos de celular de salones mexicanos vacíos o a medio montar. Por eso las fotos de salones aliados no son un parche para las secciones cortas: son **la parte más valiosa del set**. Además te dan los pares antes/después y los `venue_id` que hacen honesta la separación entre entrenamiento y evaluación. Vale la pena tratar la relación con los salones aliados como un activo del producto: un salón que firma el permiso a cambio de ambientaciones gratis es, a la vez, fuente de datos y primer cliente.

La segunda idea es que este set de evaluación sirve más como **instrumento de diagnóstico** que como marcador. Con 300–400 fotos no vas a demostrar que FLUX.2 klein le gana a Qwen-Image-Edit por dos puntos. Sí vas a ver que, por ejemplo, SAM 2 pierde patas de Chiavari sobre mármol brillante o que la escala se rompe en tomas abiertas, y esa es la información que decide qué parámetro ajustar. Queda pendiente confirmar con un abogado cómo trata la ley mexicana el entrenamiento con obras CC y la imagen de terceros, y verificar los IDs de licencia de Flickr y los detalles del CSV de `image_ids` de Open Images antes de automatizar la descarga.
