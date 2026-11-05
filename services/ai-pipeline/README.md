# ai-pipeline

Pipeline de Inferencia IA en GPU (SRS §1.1, §2.3): Depth-Map → Grounding DINO/SAM → Embedding Match → ControlNet Depth + IP-Adapter → Upscaling 2K/4K, con SDXL. Atenderá `POST /api/v1/ai/render-decoration` (SRS §5). Meta: render en menos de 4.0 s (Operativo §4).
**Esqueleto**: se implementa en la Fase 2 (SRS §6, Sprints 5-8).

```bash
pip install -r requirements.txt && uvicorn app.main:app --port 8002
```
