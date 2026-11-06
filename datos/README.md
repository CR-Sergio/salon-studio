# datos/ · fotos reales y reportes (NO se suben a git)

Fotos reales de clientes para medir el pre-proceso de IA (DEC 06/11/2026). Todo lo de esta carpeta, salvo este archivo, está en `.gitignore`.

```
datos/
  fotos-reales/
    mesas/      pista/      entrada/      jardin/        ← una carpeta por zona (area_type)
      <foto>.jpg                                          JPEG, PNG o WebP
      etiquetas/<foto>/<clase>.png                        opcional: máscara hecha a mano, blanco = la clase
  reportes/<nombre>/index.html                            foto + profundidad + máscaras + IoU por clase
```

- Clases por zona: `services/ai-pipeline/app/pipeline/vocabulary.json` (por ejemplo, en mesas: mesa, mantel, silla, vajilla, piso, fondo).
- Las máscaras a mano pueden tener cualquier tamaño (se escalan a la foto). Se puede marcar solo algunas clases: el IoU se calcula para las que existan.
- Correr el reporte (necesita el stack con GPU):

```bash
docker compose run --rm --no-deps -v ./datos:/datos -v ./services/ai-pipeline:/app -e AI_WORKER=0 ai-pipeline python -m scripts.fotos_reales --nombre despues
```

Luego abre `datos/reportes/despues/index.html`.
