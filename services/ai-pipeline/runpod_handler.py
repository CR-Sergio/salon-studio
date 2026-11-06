"""Handler de RunPod Serverless (proveedor CLOUD_RUNPOD, DEC 06/11/2026).

Corre exactamente el mismo `run_job` que el proveedor LOCAL, con las mismas versiones y revisiones de modelos.
Recibe {"input": {"kind": ..., "payload": {...}}} desde RunPodProvider (app/providers.py). El módulo del tenant
ya lo revisó el worker de ai-pipeline antes de mandar el trabajo (capa 3); aquí la autenticación es la API key de RunPod.
"""
from app.pipeline import run_job


def handler(event: dict) -> dict:
    data = event.get("input") or {}

    def progress(pct: int) -> None:  # /status lo muestra mientras corre; RunPodProvider lo reenvía al worker
        try:
            import runpod

            runpod.serverless.progress_update(event, {"progress": pct})
        except Exception:  # sin el SDK (pruebas) o sin conexión: el avance es opcional
            pass

    try:
        return run_job(data["kind"], data.get("payload") or {}, progress)
    except Exception as exc:  # RunPod entrega {"error": ...} y el cliente lo trata como falla del proveedor
        return {"error": f"{exc.__class__.__name__}: {exc}"[:1000]}


if __name__ == "__main__":
    import runpod

    runpod.serverless.start({"handler": handler})
