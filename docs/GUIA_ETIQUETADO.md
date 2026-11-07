# Guía para corregir las máscaras (Fase 2-B del diagnóstico)

**Para MrM.** Son **32 fotos**: las 24 que entran al render y 8 casos difíciles. Cada una ya trae la preanotación del pipeline (Grounding DINO + SAM 2). Tu trabajo es **corregirla**: borrar lo que sobra, pintar lo que falta y separar las sillas encimadas. Calcula de **5 a 15 minutos por foto** (unas 4-6 horas en total). Todo corre en tu computadora: nada se sube a internet.

Archivos (todos en `datos/dataset-salones/etiquetado/`, fuera de git):
- `imagenes/`: las 32 fotos al tamaño de trabajo del pipeline (1024 px de lado largo).
- `tareas_labelstudio.json`: las tareas con la preanotación.
- `config_labelstudio.xml`: la configuración de etiquetas.

## 1. Instalar Label Studio (una sola vez)
Label Studio es gratis y de código abierto (Apache-2.0). En **PowerShell**:

```
python -m venv $env:USERPROFILE\ls-venv
& $env:USERPROFILE\ls-venv\Scripts\pip install label-studio==1.23.2
```

## 2. Arrancarlo (cada vez que vayas a etiquetar)
En PowerShell (las dos variables le permiten mostrar las fotos de tu disco):

```
$env:LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED = "true"
$env:LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT = "C:\Users\MrM\Pictures\Trabajo\Tio Oby\Salones de Eventos\datos\dataset-salones"
& $env:USERPROFILE\ls-venv\Scripts\label-studio start --port 8080
```

Se abre el navegador en `http://localhost:8080`. La primera vez te pide crear una cuenta: es **local** (vive solo en tu computadora).

## 3. Crear el proyecto (una sola vez)
1. **Create Project** → nombre: `Diagnóstico máscaras`.
2. Pestaña **Labeling Setup** → **Custom template** → borra lo que haya y pega el contenido de `config_labelstudio.xml` → **Save**.
3. Abre el proyecto → **Settings** → **Cloud Storage** → **Add Source Storage** → tipo **Local files**:
   - Absolute local path: `C:\Users\MrM\Pictures\Trabajo\Tio Oby\Salones de Eventos\datos\dataset-salones\etiquetado\imagenes`
   - **Add Storage**. **No le des "Sync"** (las tareas se importan en el paso 4; Sync crearía tareas repetidas sin preanotación).
4. **Import** → sube `tareas_labelstudio.json` → **Import**. Deben aparecer 32 tareas.
5. **Settings** → **Annotation** → activa **"Use predictions to prelabel tasks"** → **Save**.

## 4. Corregir cada foto
1. Abre una tarea. Verás la preanotación pintada por colores: silla (rojo), mesa (verde), mantel (amarillo), vajilla (azul), centro (rosa), piso (cian).
2. Herramientas: **B** pincel, **E** goma, **[ ]** tamaño del pincel, rueda del ratón para acercar. En la lista de **Regions** (derecha) puedes ocultar o borrar regiones.
3. Corrige siguiendo las **reglas** de abajo:
   - **Borra** lo que el pipeline marcó mal (por ejemplo, un reflejo en el piso marcado como silla, o un respaldo marcado como vajilla).
   - **Pinta** lo que falta (patas delgadas, cojines, copas).
   - **Sillas encimadas:** cada silla debe ser **su propia región**. Para empezar una región nueva, deselecciona la actual (**Esc**), elige la etiqueta y pinta.
4. **Submit**. Si una foto es imposible (no se distingue nada), escribe por qué en el comentario y dale **Skip**.

## 5. Reglas para casos dudosos (las mismas de `datos/dataset-salones/README.md`)
1. **Mantel contra mesa:** si el mantel llega al piso, todo lo que se ve de la mesa es `mantel`. `mesa` solo es madera o estructura a la vista.
2. **Silla:** patas, respaldo, cojín y funda. Solo lo **visible** (no inventes lo que tapa otra cosa). **Una región por silla.**
3. **Vajilla:** platos, plato base, cubiertos, servilletas **y copas**. Lo que se ve **a través** de una copa no es copa.
4. **Centro de mesa:** florero, flores, velas y base, todo junto. Un camino de mesa es `mantel`.
5. **Piso:** incluye los **reflejos** en piso brillante (el reflejo de una silla en el mármol es `piso`). El pasto es `piso`.
6. Lo demás (paredes, cortinas, gente, escenario) se queda **sin pintar**.
7. Bordes pegados al objeto; las patas de Chiavari se trazan aunque midan 2-3 px (acerca la imagen).

## 6. Exportar al terminar
**Export** → formato **JSON** (no JSON-MIN) → guarda el archivo como:

`C:\Users\MrM\Pictures\Trabajo\Tio Oby\Salones de Eventos\datos\dataset-salones\etiquetado\correcciones.json`

Avísame cuando esté. Con ese archivo calculo el IoU y el IoU de borde por clase (etapa B) y corro los renders con las máscaras corregidas (etapa D).

Si te cansas a la mitad, puedes exportar lo que lleves: mido con lo que haya y los renders corregidos se hacen solo con las fotos ya corregidas.
