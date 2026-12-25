"""Proveedores de inferencia intercambiables (DEC 06/11/2026, P-22).

Interfaz única: `run(kind, payload, progress=None) -> dict` y `health() -> dict` (`progress(pct)` avisa el avance). El worker no sabe qué hay detrás.
- LOCAL: corre el pipeline en este contenedor, en la GPU de la máquina (GTX 1660 de MrM por ahora).
- CLOUD_RUNPOD: manda el mismo trabajo a un endpoint de RunPod Serverless, cuya imagen corre el mismo pipeline.
Para agregar otro (p. ej. Modal) basta con una clase más y su entrada en PROVIDERS.
"""
import json
import os
import time

import httpx


class ProviderUnavailable(Exception):
    """El proveedor no respondió o falló: el worker puede usar el respaldo."""


class LocalProvider:
    name = "LOCAL"

    def __init__(self, config: dict | None = None):
        self.config = config or {}

    def run(self, kind: str, payload: dict, progress=None) -> dict:
        from app.pipeline import run_job  # import tardío: torch solo se carga donde hay pipeline

        try:
            return run_job(kind, payload, progress)
        except NotImplementedError:
            raise
        except Exception as exc:  # p. ej. CUDA sin memoria o sin GPU
            raise ProviderUnavailable(f"Falla local: {exc}") from exc

    def health(self) -> dict:
        from app.pipeline.gpu import gpu_info

        return {"online": True, **gpu_info()}


class RunPodProvider:
    """Cliente de RunPod Serverless: /run para encolar, /status para esperar, /health para el panel."""

    name = "CLOUD_RUNPOD"
    base_url = os.environ.get("RUNPOD_API_URL", "https://api.runpod.ai/v2")

    def __init__(self, config: dict, transport: httpx.BaseTransport | None = None, poll_seconds: float = 1.0, timeout_seconds: float = 900):
        if not config.get("api_key") or not config.get("endpoint_id"):
            raise ProviderUnavailable("Faltan las credenciales de RunPod (API key y endpoint id)")
        try:
            self.client = httpx.Client(base_url=f"{self.base_url}/{config['endpoint_id']}", transport=transport, timeout=30,
                                       headers={"Authorization": f"Bearer {config['api_key']}"})
        except (ValueError, httpx.InvalidURL):
            raise ProviderUnavailable("La API key o el endpoint id de RunPod tienen caracteres no válidos") from None
        self.poll_seconds, self.timeout_seconds = poll_seconds, timeout_seconds

    def _call(self, method: str, path: str, **kw) -> dict:
        try:
            r = self.client.request(method, path, **kw)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError as exc:
            raise ProviderUnavailable(f"RunPod respondió {exc.response.status_code}") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(f"RunPod no responde: {exc.__class__.__name__}") from exc
        except ValueError as exc:
            raise ProviderUnavailable("RunPod contestó algo que no se puede leer") from exc

    def run(self, kind: str, payload: dict, progress=None) -> dict:
        job_id = self._call("POST", "/run", json={"input": {"kind": kind, "payload": payload}})["id"]
        deadline = time.monotonic() + self.timeout_seconds
        while time.monotonic() < deadline:
            status = self._call("GET", f"/status/{job_id}")
            state = status.get("status")
            if state == "COMPLETED":
                output = status.get("output") or {}
                if output.get("error"):
                    raise ProviderUnavailable(f"El worker de RunPod falló: {output['error']}")
                return output
            # shortcut: el handler publica {"progress": n} con progress_update; falta confirmarlo con una cuenta real de RunPod
            if state == "IN_PROGRESS" and progress and isinstance(status.get("output"), dict) and "progress" in status["output"]:
                progress(int(status["output"]["progress"]))
            if state in ("FAILED", "CANCELLED", "TIMED_OUT"):
                raise ProviderUnavailable(f"RunPod terminó en {state}: {status.get('error', '')}".strip())
            time.sleep(self.poll_seconds)
        self._call("POST", f"/cancel/{job_id}")
        raise ProviderUnavailable("RunPod no terminó a tiempo")

    def health(self) -> dict:
        h = self._call("GET", "/health")
        workers = h.get("workers", {})
        return {"online": True, "workers": workers, "jobs": h.get("jobs", {}),
                "gpu": "RunPod Serverless", "warm_workers": workers.get("idle", 0) + workers.get("running", 0)}


PROVIDERS = {"LOCAL": LocalProvider, "CLOUD_RUNPOD": RunPodProvider}


def decrypt(token: str | None) -> dict:
    """Las credenciales llegan cifradas con AI_CREDENTIALS_KEY (la misma de core-api): nunca en claro por Redis."""
    if not token:
        return {}
    from cryptography.fernet import Fernet, InvalidToken

    key = os.environ.get("AI_CREDENTIALS_KEY", "")
    if not key:
        raise ProviderUnavailable("Falta AI_CREDENTIALS_KEY en ai-pipeline")
    try:
        return json.loads(Fernet(key.encode()).decrypt(token.encode()))
    except InvalidToken:
        raise ProviderUnavailable("No se pudieron descifrar las credenciales (¿AI_CREDENTIALS_KEY distinta a la de core-api?)")


def build(entry: dict):
    """`entry` = {"name": ..., "credentials": <token cifrado o None>} tal como viene en el mensaje firmado."""
    cls = PROVIDERS.get(entry.get("name"))
    if cls is None:
        raise ProviderUnavailable(f"Proveedor desconocido: {entry.get('name')}")
    return cls(decrypt(entry.get("credentials")))
