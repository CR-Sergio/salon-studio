"""Broker de WhatsApp (SRS §1.1) · Meta Cloud API y bot RAG dual-role (SRS §3, §6 Fase 3; PLAN_FASE3 Sprint 9).

- `POST/GET /api/v1/webhooks/whatsapp` (SRS §5, P-38): receptor unificado firmado e idempotente.
- `/internal/*`: trabajos firmados por el core-api (capa 3 de módulos) y "Probar conexión" de un canal.
- Worker en segundo plano: cola en Redis con reintentos y cola de fallidos.
"""
import json
import logging
import re
import threading
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select

from app import config, core_client, llm, maintenance, outbound
from app.db import channels, engine
from app import providers
from app.config import WHATSAPP_SIMULATOR
from app.providers import PROVIDERS
from app.queue import RedisQueue
from app.webhook import Rejected, receive, verify_subscription
from app.worker import run_forever

log = logging.getLogger("broker")


class NoQueryString(logging.Filter):
    """PLAN §6.7: el alta del webhook trae `hub.verify_token` en la URL; el access log de uvicorn la escribe sin la query.
    Y los enlaces firmados (B04, acceso del anfitrión, /api/v1/public) con el token como •••, igual que el core-api."""
    SIGNED = re.compile(r"(/(?:propuesta|anfitrion/acceso|api/v1/public/[a-z-]+)/)[^/?\s\"]+")

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and len(record.args) >= 3 and isinstance(record.args[2], str):
            path = self.SIGNED.sub(r"\1•••", record.args[2].split("?", 1)[0])
            record.args = (*record.args[:2], path, *record.args[3:])
        return True


logging.getLogger("uvicorn.access").addFilter(NoQueryString())
# SRS §3 dual-role: leads (comercial) e invitados (RSVP)
MODULE_BY_KIND = {"COMMERCIAL": "WHATSAPP_COMERCIAL", "GUESTS": "WHATSAPP_INVITADOS"}
state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["queue"] = RedisQueue()
    stop = threading.Event()
    threads = [threading.Thread(target=run_forever, args=(state["queue"], stop), daemon=True, name="wa-worker"),
               threading.Thread(target=maintenance.run_forever, args=(stop,), daemon=True, name="wa-maintenance")] if config.WORKER else []
    for t in threads:
        t.start()
    yield
    stop.set()
    for t in threads:
        t.join(timeout=5)


# security-review Sprint 9: el puerto del broker se publica con el túnel para el webhook; la documentación no se sirve y
# /internal/* solo atiende llamadas directas (sin encabezados de proxy o túnel), además de exigir la firma interna.
app = FastAPI(title="Salón Studio · WhatsApp Broker", version="0.9.0", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
PROXY_HEADERS = ("x-forwarded-for", "forwarded", "cf-connecting-ip", "x-real-ip")


@app.middleware("http")
async def internal_only_direct(request: Request, call_next):
    if request.url.path.startswith("/internal") and any(h in request.headers for h in PROXY_HEADERS):
        return Response(status_code=404)
    return await call_next(request)


@app.get("/health")
def health():
    return {"status": "ok"}  # sin detalles de configuración: el puerto puede estar publicado


@app.get("/api/v1/webhooks/whatsapp", summary="Alta del webhook en Meta (hub.challenge)")
def subscribe(mode: str | None = Query(None, alias="hub.mode"), token: str | None = Query(None, alias="hub.verify_token"),
              challenge: str | None = Query(None, alias="hub.challenge")):
    answer = verify_subscription(mode, token, challenge)
    if answer is None:
        raise HTTPException(403, "Verify token inválido")
    return Response(answer, media_type="text/plain")


@app.post("/api/v1/webhooks/whatsapp", summary="Receptor unificado WhatsApp (Muestra renders a leads + soporte RSVP invitados)")
async def webhook(request: Request, x_hub_signature_256: str | None = Header(default=None)):
    if int(request.headers.get("content-length") or 0) > config.MAX_WEBHOOK_BYTES:
        raise HTTPException(413, "Mensaje demasiado grande")
    raw = b""
    async for chunk in request.stream():  # se corta al pasar el límite, sin leer todo a memoria
        raw += chunk
        if len(raw) > config.MAX_WEBHOOK_BYTES:
            raise HTTPException(413, "Mensaje demasiado grande")
    try:
        new_ids = await run_in_threadpool(receive, raw, x_hub_signature_256)
    except Rejected as e:
        raise HTTPException(e.status, e.detail)
    for message_id in new_ids:
        try:
            state["queue"].push(message_id)
        except Exception:  # noqa: BLE001 · Redis caído: ya está guardado y el worker lo recoge (worker.recover)
            log.exception("no se pudo encolar el mensaje %s", message_id)
    return {"ok": True}


def _signed(raw: bytes, signature: str | None) -> dict:
    if not core_client.verify(raw, signature):
        raise HTTPException(401, "Firma inválida")
    job = json.loads(raw)
    if job.get("exp", 0) < time.time():
        raise HTTPException(403, {"code": "EXPIRED", "message": "El trabajo venció"})
    return job


@app.post("/internal/jobs", include_in_schema=False)
async def internal_job(request: Request, background: BackgroundTasks, x_signature: str | None = Header(default=None)):
    job = _signed(await request.body(), x_signature)
    module = MODULE_BY_KIND.get(job.get("kind"))
    if module is None:
        raise HTTPException(422, "Tipo de trabajo desconocido")
    if module not in job.get("modules", []):
        raise HTTPException(403, {"code": "MODULE_NOT_ENABLED", "module": module, "message": f"El tenant no tiene el módulo {module}"})
    if job.get("action") == "SEND_GUEST_INVITATIONS":  # Sprint 11: lote de invitaciones, después de responder
        await run_in_threadpool(outbound.check_invitations, job)
        background.add_task(outbound.send_guest_invitations, job)
        return JSONResponse({"ok": True, "queued": len(job.get("items", []))}, status_code=202)
    if job.get("action") == "SEND_CANCEL_NOTICE":  # P-42: el anfitrión ahora (el portal dice si no salió); los invitados, después
        host_error = await run_in_threadpool(outbound.send_host_cancel_notice, job)
        background.add_task(maintenance.attempt, maintenance.send_cancel_notices)
        return JSONResponse({"ok": True, "host_error": host_error}, status_code=202)
    if job.get("action") == "SEND_GUEST_PASS":  # Q25: el pase de una fila que el salón confirmó a mano
        return await run_in_threadpool(outbound.send_guest_pass, job)
    return await run_in_threadpool(outbound.run, job)  # Sprint 10: A05, A06, A03 y acceso del anfitrión


@app.post("/internal/simulator/raw", include_in_schema=False)
async def simulator_raw(request: Request, x_signature: str | None = Header(default=None)):
    """Sprint 10b: solo con WHATSAPP_SIMULATOR=1, el teléfono simulado ve el enlace del anfitrión completo; la base guarda •••."""
    job = _signed(await request.body(), x_signature)
    if not WHATSAPP_SIMULATOR:
        raise HTTPException(404, "El simulador no está activo")
    ids = job.get("provider_message_ids")
    return await run_in_threadpool(providers.simulator_raw, ids if isinstance(ids, list) else [])


@app.post("/internal/llm/test", include_in_schema=False)
async def test_llm(request: Request, x_signature: str | None = Header(default=None)):
    """P-40 "Probar" en Procesamiento IA: una respuesta corta con el proveedor pedido y la configuración guardada."""
    job = _signed(await request.body(), x_signature)
    try:
        cfg = {**await run_in_threadpool(core_client.llm_config), "provider": job.get("provider", "LOCAL")}
        t0 = time.perf_counter()
        reply = await run_in_threadpool(llm.provider(cfg).chat, [{"role": "user", "content": "Responde solo: listo"}], False)
        return {"ok": True, "detail": f"{reply.model} ({reply.device}) respondió en {int((time.perf_counter() - t0) * 1000)} ms"}
    except Exception as e:  # noqa: BLE001 · sin el cuerpo de la respuesta (podría traer datos de la cuenta)
        log.warning("prueba del modelo fallida: %s", type(e).__name__)
        return {"ok": False, "detail": f"No respondió el modelo ({type(e).__name__})"}


@app.post("/internal/channels/{channel_id}/test", include_in_schema=False)
async def test_channel(channel_id: uuid.UUID, request: Request, x_signature: str | None = Header(default=None)):
    """P-39 "Probar conexión": lo pide el core-api desde /plataforma; el broker es el único que habla con Meta."""
    job = _signed(await request.body(), x_signature)
    if job.get("channel_id") != str(channel_id):  # la firma debe cubrir el canal de la ruta (no reusar una firma ajena)
        raise HTTPException(403, "La firma no corresponde a este canal")
    with engine.connect() as conn:
        channel = conn.execute(select(channels).where(channels.c.id == channel_id)).first()
    if channel is None:
        raise HTTPException(404, "Canal no encontrado")
    try:
        return await run_in_threadpool(PROVIDERS[channel.provider].test, channel)
    except Exception as e:  # noqa: BLE001 · sin detalles de la respuesta de Meta (podrían traer datos de la cuenta)
        log.warning("prueba de canal fallida: %s", type(e).__name__)
        return {"ok": False, "detail": f"No se pudo conectar con Meta ({type(e).__name__})"}
