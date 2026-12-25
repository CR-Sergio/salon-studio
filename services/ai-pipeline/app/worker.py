"""Worker de la cola de IA (SRS §2.4: "encola la petición en el microservicio GPU").

Toma trabajos de Redis uno a la vez (una sola GPU), los corre en el proveedor que trae el mensaje
(el activo cuando se encoló: cambio en caliente) y, si falla y viene un respaldo, en el respaldo.
Reporta a core-api: RUNNING, y luego DONE o FAILED, con el proveedor usado y el tiempo real.
"""
import json
import logging
import os
import threading
import time
import traceback

import httpx

from app import envelope, providers

log = logging.getLogger("ai-pipeline.worker")
REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")
QUEUE = "ai:jobs"


def report(callback_url: str, job_id: str, **body) -> None:
    raw = json.dumps({"job_id": job_id, **body}).encode()  # job_id dentro de lo firmado: core-api lo compara con la ruta
    try:
        httpx.post(callback_url, content=raw, headers={"X-Signature": envelope.sign(raw)}, timeout=15).raise_for_status()
    except httpx.HTTPError as exc:
        log.error("No se pudo reportar el resultado a core-api: %s", exc)


def log_crash(context: str, exc: Exception) -> None:
    # Sin str(exc): el mensaje puede traer la llave (p. ej. un encabezado HTTP rechazado).
    log.error("%s: %s\n%s", context, type(exc).__name__, "".join(traceback.format_tb(exc.__traceback__)))


def execute(job: dict, progress=None) -> dict:
    """Corre el trabajo y devuelve el cuerpo del reporte (sin enviarlo)."""
    attempts = [job["provider"]] + ([job["fallback"]] if job.get("fallback") else [])
    errors = []
    for i, entry in enumerate(attempts):
        start = time.perf_counter()
        try:
            result = providers.build(entry).run(job["kind"], job["payload"], progress)
            result = {**result, "fallback_used": i > 0}
        except providers.ProviderUnavailable as exc:
            errors.append(f"{entry['name']}: {exc}")
            continue
        except NotImplementedError as exc:
            return {"status": "FAILED", "provider_used": entry["name"], "error": str(exc)}
        except Exception as exc:
            log_crash(f"El proveedor {entry['name']} falló con el trabajo {job['job_id']}", exc)
            errors.append(f"{entry['name']}: falla inesperada ({type(exc).__name__})")
            continue
        duration_ms = round((time.perf_counter() - start) * 1000)
        return {"status": "DONE", "provider_used": entry["name"], "duration_ms": duration_ms,
                "result": result}
    return {"status": "FAILED", "provider_used": attempts[-1]["name"], "error": " · ".join(errors)[:2000]}


def handle(raw: bytes) -> None:
    try:
        job = envelope.open_message(raw)
    except envelope.Rejected as exc:
        log.warning("Trabajo rechazado (%s): %s", exc.code, exc)
        try:  # si al menos se puede leer, se avisa a core-api para que no quede en cola para siempre
            body = json.loads(json.loads(raw)["body"])
            if exc.code not in ("BAD_SIGNATURE", "BAD_MESSAGE"):
                report(body["callback_url"], body["job_id"], status="FAILED", error=f"{exc.code}: {exc}")
        except (ValueError, KeyError, TypeError):
            pass
        return
    report(job["callback_url"], job["job_id"], status="RUNNING")
    last = [0.0]

    def progress(pct: int) -> None:  # avance para la barra de A05 (como mucho uno por segundo)
        if time.monotonic() - last[0] >= 1 or pct >= 100:
            last[0] = time.monotonic()
            report(job["callback_url"], job["job_id"], status="RUNNING", result={"progress": int(pct)})

    report(job["callback_url"], job["job_id"], **execute(job, progress))


def loop(stop: threading.Event) -> None:
    import redis

    conn = redis.Redis.from_url(REDIS_URL, socket_timeout=30)  # mayor que la espera del BLPOP (5 s)
    log.info("Worker de IA escuchando %s", QUEUE)
    while not stop.is_set():
        try:
            item = conn.blpop(QUEUE, timeout=5)
        except redis.RedisError as exc:
            log.error("Redis no responde: %s", exc)
            time.sleep(3)
            continue
        if item:
            try:
                handle(item[1])
            except Exception as exc:  # el hilo ai-worker no se puede morir: atiende a todos los salones
                log_crash("Un trabajo de la cola tronó", exc)
