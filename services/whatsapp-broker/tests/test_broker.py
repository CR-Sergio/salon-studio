"""Criterios de aceptación del Sprint 9 en el broker (PLAN_FASE3 §10): firma, idempotencia, reintentos y cola de
fallidos, ventana de 24 h y plantillas, consumo, RAG aislado por tenant, guardarrailes, LLM con prioridad de GPU,
proveedor de Meta y simulador prohibido en producción."""
import json
import os
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import func, select, update

from app import bot, core_client, llm, rag, webhook, worker
from app.db import bot_turns, channels, contacts, engine, messages, templates
from app.providers import MetaCloudProvider, TemplateNotApproved, WindowClosed, send
from tests.conftest import fake_embed, make_channel, payload, sign

HERE = os.path.dirname(os.path.dirname(__file__))
REAL_GPU_BUSY, REAL_AUTHORIZE = core_client.gpu_busy, core_client.authorize_send  # antes de que el fixture `core` los cambie


def _redis_url() -> str:
    """La Redis del stack (docker compose) en la base 15, que no usan ni la app ni Playwright; la clave sale del .env."""
    env = os.path.join(HERE, "..", "..", ".env")
    password = ""
    if os.path.exists(env):
        for line in open(env, encoding="utf-8"):
            key, sep, value = line.partition("=")
            if sep and key.strip() == "REDIS_PASSWORD":
                password = value.strip()
    return f"redis://:{password}@127.0.0.1:6379/15"


def count(table, *where):
    with engine.connect() as conn:
        return conn.scalar(select(func.count()).select_from(table).where(*where))


class FakeLLM:
    def __init__(self, text="Tenemos sillas Crossback de madera."):
        self.text, self.calls = text, []

    def chat(self, msgs, busy):
        self.calls.append(busy)
        return llm.Reply(self.text, "falso", "CPU" if busy else "GPU")


def post(client, channel, raw):
    return client.post("/api/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": sign(channel, raw)})


# ---------- webhook: firma e idempotencia ----------
def test_sin_firma_o_con_firma_mala_da_401_y_no_deja_rastro(client, channel, queue):
    raw = payload(channel)
    assert client.post("/api/v1/webhooks/whatsapp", content=raw).status_code == 401
    bad = "sha256=" + "0" * 64
    assert client.post("/api/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": bad}).status_code == 401
    assert post(client, dict(channel, app_secret="otro-secreto-que-no-es-0123"), raw).status_code == 401
    assert count(messages) == 0 and count(contacts) == 0 and queue.items == {}


def test_el_mismo_message_id_se_procesa_una_sola_vez(client, channel, queue):
    raw = payload(channel, msg_id="wamid.repetido")
    for _ in range(3):  # Meta reintenta si no respondemos a tiempo
        assert post(client, channel, raw).status_code == 200
    assert count(messages) == 1 and len(queue.items) == 1
    with engine.connect() as conn:
        c = conn.execute(select(contacts)).one()
    assert c.phone == "+528112345678" and c.name == "Ana"  # 52 1 → 52 (E.164 de México)


def test_numero_no_registrado_da_401_y_json_roto_da_400(client, channel):
    raw = payload(dict(channel, phone_number_id="999"))
    assert post(client, channel, raw).status_code == 401 and count(messages) == 0  # mismo 401: no se enumeran números
    assert client.post("/api/v1/webhooks/whatsapp", content=b"{no es json", headers={"X-Hub-Signature-256": "x"}).status_code == 400
    assert client.post("/api/v1/webhooks/whatsapp", content=b"x" * (300 * 1024)).status_code == 413


def test_canal_simulado_no_se_atiende_con_el_simulador_apagado(client, channel, monkeypatch):
    monkeypatch.setattr(webhook, "WHATSAPP_SIMULATOR", False)
    assert post(client, channel, payload(channel)).status_code == 401  # como un número no registrado
    assert count(messages) == 0


def _contact_and_channel():
    with engine.connect() as conn:
        return conn.execute(select(contacts)).one(), conn.execute(select(channels)).one()


def test_estados_de_entrega_actualizan_la_salida(client, channel, core):
    post(client, channel, payload(channel))
    contact, ch = _contact_and_channel()
    mid = send(ch, contact, {"type": "text", "text": {"body": "Hola"}})
    with engine.connect() as conn:
        pid = conn.scalar(select(messages.c.provider_message_id).where(messages.c.id == mid))
    assert post(client, channel, payload(channel, statuses=[{"id": pid, "status": "read"}])).status_code == 200
    assert count(messages, messages.c.id == mid, messages.c.status == "READ") == 1


def test_alta_del_webhook_en_meta(client):
    meta = make_channel("META_CLOUD", verify_token="token-de-meta-0123456789")
    q = {"hub.mode": "subscribe", "hub.verify_token": meta["verify_token"], "hub.challenge": "1158201444"}
    ok = client.get("/api/v1/webhooks/whatsapp", params=q)
    assert ok.status_code == 200 and ok.text == "1158201444"
    assert client.get("/api/v1/webhooks/whatsapp", params={**q, "hub.verify_token": "otro"}).status_code == 403


# ---------- worker: respuesta, reintentos y cola de fallidos ----------
def _inbound(client, channel, queue, text_body="Hola"):
    post(client, channel, payload(channel, text_body))
    return queue.pop_due()[0]


def test_el_bot_contesta_y_queda_registrado(client, channel, queue, core):
    mid = _inbound(client, channel, queue)
    worker.process(queue, mid, answer=lambda t, q: bot.Answer("¡Hola! ¿En qué te ayudo?", "falso", "GPU", False, [], 12))
    assert count(messages, messages.c.id == uuid.UUID(mid), messages.c.status == "DONE") == 1
    assert count(messages, messages.c.direction == "OUT") == 1 and count(bot_turns) == 1 and core["authorized"] == 1


def test_cinco_fallas_van_a_la_cola_de_fallidos(client, channel, queue, core, monkeypatch):
    mid = _inbound(client, channel, queue)

    def boom(*args, **kwargs):
        raise RuntimeError("Ollama caído")

    monkeypatch.setattr(worker.commercial, "respond", boom)
    for attempt in range(1, 6):
        worker.process(queue, mid)
        if attempt < 5:
            assert mid in queue.items  # reintento con espera creciente
            queue.items[mid] = 0
            queue.pop_due()
    assert queue.dead_ids == [mid]
    with engine.connect() as conn:
        row = conn.execute(select(messages).where(messages.c.id == uuid.UUID(mid))).one()
    assert row.status == "DEAD" and row.attempts == 5 and "Ollama caído" in row.last_error


def test_cinco_fallas_con_redis_quedan_en_la_lista_de_fallidos(client, channel, queue, core, monkeypatch):
    """PLAN §1 (S9-2a): con la cola real (ZSET + lista), las esperas crecen 2, 4, 8 y 16 s y el quinto intento va a wa:dead."""
    import time
    from app.queue import DEAD, QUEUE, RedisQueue
    rq = RedisQueue(_redis_url())
    rq.r.delete(QUEUE, DEAD)
    mid = _inbound(client, channel, queue)
    monkeypatch.setattr(worker.commercial, "respond", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("Ollama caído")))
    waits = []
    try:
        for attempt in range(1, 6):
            worker.process(rq, mid)
            if attempt < 5:
                waits.append(round(rq.r.zscore(QUEUE, mid) - time.time()))
                rq.r.zadd(QUEUE, {mid: 0})  # ya le toca
                assert rq.pop_due() == [mid]
        assert waits == [2, 4, 8, 16]
        assert rq.r.lrange(DEAD, 0, -1) == [mid.encode()] and rq.r.zscore(QUEUE, mid) is None
    finally:
        rq.r.delete(QUEUE, DEAD)


def test_authorize_send_traduce_429_del_core_a_quota_exceeded(client, channel, queue, core, monkeypatch):
    """PLAN §2 (S9-4b): el 429 real del core-api llega como QUOTA_EXCEEDED al worker (SKIPPED) y al portal (/internal/jobs)."""
    import time
    tools = core_client._post

    def post(path, payload):
        if path == "authorize-send":
            return httpx.Response(429, json={"detail": {"code": "QUOTA_EXCEEDED", "message": "Llegaste al límite"}},
                                  request=httpx.Request("POST", "http://core/" + path))
        return tools(path, payload)

    monkeypatch.setattr(core_client, "authorize_send", REAL_AUTHORIZE)
    monkeypatch.setattr(core_client, "_post", post)
    mid = _inbound(client, channel, queue)
    worker.process(queue, mid, answer=lambda t, q: bot.Answer("hola", "f", "GPU", False, [], 1))
    with engine.connect() as conn:
        row = conn.execute(select(messages.c.status, messages.c.last_error).where(messages.c.id == uuid.UUID(mid))).one()
    assert (row.status, row.last_error) == ("SKIPPED", "SendBlocked: QUOTA_EXCEEDED")
    assert count(messages, messages.c.direction == "OUT") == 0 and queue.items == {}
    raw = json.dumps({"exp": int(time.time()) + 60, "kind": "COMMERCIAL", "modules": ["WHATSAPP_COMERCIAL"], "action": "SEND_TEXT",
                      "tenant_id": str(channel["tenant_id"]), "phone": "+528112345678", "text": "hola"}).encode()
    r = client.post("/internal/jobs", content=raw, headers={"X-Signature": core_client.sign(raw)})
    assert r.status_code == 429 and r.json()["detail"]["code"] == "QUOTA_EXCEEDED"


def test_limite_del_plan_no_se_reintenta(client, channel, queue, core):
    core["blocked"] = "QUOTA_EXCEEDED"
    mid = _inbound(client, channel, queue)
    worker.process(queue, mid, answer=lambda t, q: bot.Answer("hola", "f", "GPU", False, [], 1))
    assert count(messages, messages.c.id == uuid.UUID(mid), messages.c.status == "SKIPPED") == 1
    assert count(messages, messages.c.direction == "OUT") == 0 and queue.items == {}


def test_conversacion_tomada_por_un_humano_no_responde(client, channel, queue, core):
    mid = _inbound(client, channel, queue)
    with engine.begin() as conn:
        conn.execute(update(contacts).values(mode="HUMAN"))
    worker.process(queue, mid, answer=lambda t, q: pytest.fail("el bot no debe contestar"))
    assert count(messages, messages.c.direction == "OUT") == 0


# ---------- ventana de 24 h y plantillas ----------
def test_fuera_de_la_ventana_solo_plantillas_aprobadas(client, channel, queue, core):
    _inbound(client, channel, queue)
    with engine.begin() as conn:
        conn.execute(update(contacts).values(last_inbound_at=datetime.now(timezone.utc) - timedelta(hours=25)))
    contact, ch = _contact_and_channel()
    with pytest.raises(WindowClosed):
        send(ch, contact, {"type": "text", "text": {"body": "Hola"}})
    assert send(ch, contact, {"type": "template", "template": {"name": "hello_world", "language": {"code": "es_MX"}}}, kind="template")
    with pytest.raises(TemplateNotApproved):
        send(ch, contact, {"type": "template", "template": {"name": "no_existe", "language": {"code": "es_MX"}}}, kind="template")
    assert core["authorized"] == 1  # lo rechazado no gasta cupo


# ---------- RAG y guardarrailes ----------
def test_rag_nunca_recupera_fragmentos_de_otro_tenant(core):
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    doc_a = [{"source_type": "CATALOGO", "source_id": "1", "text": "Insumo del catálogo: Silla Crossback de madera."}]
    rag.sync(a, doc_a, embed=fake_embed)
    rag.sync(b, [{"source_type": "CATALOGO", "source_id": "2", "text": "Insumo del catálogo: Silla Tiffany dorada secreta."}], embed=fake_embed)
    hits = rag.search(a, "¿Tienen silla Tiffany dorada?", embed=fake_embed)
    assert hits and all("Tiffany" not in h.text for h in hits)
    assert rag.sync(a, doc_a, embed=fake_embed) == 0  # sin cambios no se vuelve a embeber
    assert "Tiffany" in rag.search(b, "¿Tienen silla Tiffany dorada?", embed=fake_embed)[0].text  # control: B sí encuentra lo suyo


def test_respuesta_nunca_trae_datos_de_otro_salon(core):
    """PLAN §6.1 (S10-3b): aunque el modelo repita todo su contexto, a A nunca le llega lo que solo tiene B."""
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    core["docs"][a] = [{"source_type": "CATALOGO", "source_id": "1", "text": "Insumo del catálogo: Silla Crossback de madera."}]
    core["docs"][b] = [{"source_type": "CATALOGO", "source_id": "2", "text": "Insumo del catálogo: Silla Tiffany dorada secreta."}]
    bot.answer(b, "¿Tienen silla Tiffany?", model=FakeLLM(), embed=fake_embed)  # B indexado

    class Echo:
        def chat(self, msgs, busy):
            return llm.Reply(msgs[-1]["content"], "eco", "GPU")

    for question in ("¿Tienen silla Tiffany dorada secreta?", "¿Qué sillas tienen?"):
        got = bot.answer(a, question, model=Echo(), embed=fake_embed)
        assert "secreta" not in got.text and "Tiffany" not in got.text, question
    assert "secreta" in bot.answer(b, "¿Tienen silla Tiffany dorada secreta?", model=Echo(), embed=fake_embed).text  # el eco sí filtraría


def test_bot_usa_cpu_si_el_core_dice_gpu_ocupada_o_no_responde(core, monkeypatch):
    """PLAN §5 (S9-6): busy sale del core-api; si no contesta, se asume ocupada (mejor CPU que frenar un render)."""
    tid = str(uuid.uuid4())
    core["docs"][tid] = [{"source_type": "CATALOGO", "source_id": "1", "text": "Insumo del catálogo: Silla Crossback de madera."}]
    monkeypatch.setattr(core_client, "gpu_busy", REAL_GPU_BUSY)
    calls = []
    for reply in ({"busy": True}, {"busy": False}, httpx.ConnectError("core caído")):
        def post(path, payload, reply=reply):
            if isinstance(reply, Exception):
                raise reply
            return httpx.Response(200, json=reply, request=httpx.Request("POST", "http://core/" + path))
        monkeypatch.setattr(core_client, "_post", post)
        model = FakeLLM()
        bot.answer(tid, "¿Tienen silla Crossback de madera?", model=model, embed=fake_embed)
        calls += model.calls
    assert calls == [True, False, True]


def test_sin_datos_parecidos_ofrece_a_una_persona(core):
    tid = str(uuid.uuid4())
    core["docs"][tid] = [{"source_type": "RECINTO", "source_id": "1", "text": "Recinto: Salón Gran Imperial. Aforo para banquete: 300 personas."}]
    model = FakeLLM()
    got = bot.answer(tid, "¿Cuál es la capital de Francia?", model=model, embed=fake_embed)
    assert got.handoff and got.text == bot.HANDOFF and model.calls == []  # ni siquiera se le pregunta al modelo


def test_cifra_inventada_se_cambia_por_un_asesor(core):
    tid = str(uuid.uuid4())
    core["docs"][tid] = [{"source_type": "CATALOGO", "source_id": "1", "text": "Insumo del catálogo: Silla Crossback de madera."}]
    got = bot.answer(tid, "¿Cuánto cuesta la silla Crossback de madera?", model=FakeLLM("La silla Crossback cuesta $85 por pieza."), embed=fake_embed)
    assert got.handoff and "$85" not in got.text
    ok = bot.answer(tid, "¿Tienen silla Crossback de madera?", model=FakeLLM(), embed=fake_embed)
    assert not ok.handoff and "Crossback" in ok.text


def test_con_render_en_curso_contesta_en_cpu_con_el_modelo_chico():
    seen = []

    def handler(request: httpx.Request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "Hola"}})

    model = llm.OllamaLLM(httpx.Client(base_url="http://ollama", transport=httpx.MockTransport(handler)))
    assert model.chat([], busy=True).device == "CPU" and seen[-1]["options"]["num_gpu"] == 0 and seen[-1]["model"] == "qwen3.5:2b"
    assert model.chat([], busy=False).device == "GPU" and "num_gpu" not in seen[-1]["options"] and seen[-1]["model"] == "qwen3.5:4b"


def test_interfaz_nube_compatible_openai():
    def handler(request: httpx.Request):
        assert request.url.path.endswith("/chat/completions")
        return httpx.Response(200, json={"choices": [{"message": {"content": " Listo "}}]})

    model = llm.CloudLLM(httpx.Client(base_url="http://nube", transport=httpx.MockTransport(handler)), "modelo-nube")
    assert model.chat([{"role": "user", "content": "hola"}], busy=True) == llm.Reply("Listo", "modelo-nube", "CLOUD")


def test_el_proveedor_sale_de_procesamiento_ia_con_la_llave_cifrada(monkeypatch):
    """Sprint 10 (P-40): LOCAL/NUBE se elige en /plataforma; la llave viaja cifrada y solo el broker la descifra."""
    from cryptography.fernet import Fernet
    enc = Fernet(os.environ["AI_CREDENTIALS_KEY"].encode()).encrypt(json.dumps({"api_key": "sk-prueba-0123456789"}).encode()).decode()
    cfg = {"provider": "CLOUD", "url": "https://nube.example/v1", "model": "modelo-nube", "credentials_encrypted": enc}
    monkeypatch.setattr(llm, "_settings", {"at": float("-inf"), "cfg": {}})
    monkeypatch.setattr(llm.core_client, "llm_config", lambda: cfg)
    cloud = llm.provider()
    assert isinstance(cloud, llm.CloudLLM) and cloud.model == "modelo-nube"
    assert cloud.client.headers["Authorization"] == "Bearer sk-prueba-0123456789"
    assert isinstance(llm.provider({"provider": "LOCAL"}), llm.OllamaLLM)

    def down():
        raise httpx.ConnectError("sin core")

    monkeypatch.setattr(llm, "_settings", {"at": float("-inf"), "cfg": cfg})
    monkeypatch.setattr(llm.core_client, "llm_config", down)
    assert isinstance(llm.provider(), llm.CloudLLM)  # core-api caído: se queda con la última configuración


# ---------- Meta Cloud API ----------
def test_meta_envia_por_la_graph_api_y_sincroniza_plantillas():
    meta = make_channel("META_CLOUD", access_token="EAAG-token-real-0123")
    seen = []

    def handler(request: httpx.Request):
        seen.append(request)
        if request.url.path.endswith("/messages"):
            return httpx.Response(200, json={"messages": [{"id": "wamid.META1"}]})
        if request.url.path.endswith("/message_templates"):
            return httpx.Response(200, json={"data": [{"name": "invitacion_evento", "language": "es_MX", "category": "UTILITY", "status": "APPROVED"}]})
        return httpx.Response(200, json={"display_phone_number": "+52 81 0000 0000"})

    provider = MetaCloudProvider(httpx.Client(transport=httpx.MockTransport(handler)))
    with engine.connect() as conn:
        ch = conn.execute(select(channels).where(channels.c.id == meta["id"])).one()
    assert provider.send(ch, "+528112345678", {"type": "text", "text": {"body": "Hola"}}) == "wamid.META1"
    assert seen[0].headers["Authorization"] == "Bearer EAAG-token-real-0123" and json.loads(seen[0].content)["to"] == "528112345678"
    result = provider.test(ch)
    assert result["ok"] and "1 plantillas" in result["detail"]
    assert count(templates, templates.c.name == "invitacion_evento", templates.c.status == "APPROVED") == 1


# ---------- simulador prohibido en producción (MrM 14/11/2026) ----------
def test_simulador_en_produccion_impide_arrancar():
    env = {**os.environ, "APP_ENV": "production", "WHATSAPP_SIMULATOR": "1"}
    r = subprocess.run([sys.executable, "-c", "import app.main"], env=env, capture_output=True, text=True, cwd=HERE)
    assert r.returncode != 0 and "WHATSAPP_SIMULATOR=1 no se permite" in r.stderr
    ok = subprocess.run([sys.executable, "-c", "import app.config"], env={**env, "WHATSAPP_SIMULATOR": "0"}, capture_output=True, cwd=HERE)
    assert ok.returncode == 0


# ---------- security-review del Sprint 9 ----------
def test_un_contacto_no_pasa_de_10_mensajes_por_minuto(client, channel, queue):
    for _ in range(12):
        assert post(client, channel, payload(channel)).status_code == 200
    assert count(messages) == 10 and len(queue.items) == 10  # no quema la cuota ni la GPU del salón


def test_los_reintentos_de_meta_no_cuentan_para_el_limite_del_contacto(client, channel, queue):
    """interrogate Sprint 11: con el broker lento Meta reintenta todo; esos repetidos no son mensajes nuevos del contacto
    y no deben hacer que se pierda el siguiente toque o pregunta (el 200 hace que Meta ya no lo reenvíe)."""
    for _ in range(10):
        assert post(client, channel, payload(channel, msg_id="wamid.reintento")).status_code == 200
    assert post(client, channel, payload(channel, msg_id="wamid.nuevo")).status_code == 200
    assert count(messages) == 2 and len(queue.items) == 2


def _uvicorn_output(path: str) -> str:
    """El broker con uvicorn de verdad (su access log) y una petición; regresa todo lo que escribió."""
    import socket
    import time as _time
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {**os.environ, "WA_WORKER": "0", "PYTHONUNBUFFERED": "1"}
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
                            cwd=HERE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        for _ in range(100):
            try:
                httpx.get(f"http://127.0.0.1:{port}/health", timeout=1)
                break
            except httpx.HTTPError:
                _time.sleep(0.2)
        httpx.get(f"http://127.0.0.1:{port}{path}", timeout=5)
    finally:
        proc.terminate()
        out, _ = proc.communicate(timeout=20)
    return out


def test_credenciales_de_meta_no_aparecen_en_los_logs(client, channel, queue, core, caplog):
    """PLAN §10 Sprint 9 (S9-5): ni el access log de uvicorn, ni los logs del broker, ni last_error traen un secreto."""
    import logging
    meta = make_channel("META_CLOUD", access_token="EAAG-token-secreto-0123", app_secret="app-secret-secreto-0123",
                        verify_token="verify-token-secreto-0123")
    out = _uvicorn_output("/api/v1/webhooks/whatsapp?hub.mode=subscribe&hub.verify_token=verify-token-secreto-0123&hub.challenge=42")
    assert "GET /api/v1/webhooks/whatsapp" in out  # sí hubo access log
    caplog.set_level(logging.DEBUG)
    denied = MetaCloudProvider(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"error": {"message": "bad"}}))))
    with engine.connect() as conn:
        ch = conn.execute(select(channels).where(channels.c.id == meta["id"])).one()
    assert not denied.test(ch)["ok"]
    with pytest.raises(httpx.HTTPStatusError) as err:
        denied.send(ch, "+528112345678", {"type": "text", "text": {"body": "Hola"}})
    raw = json.dumps({"exp": int(datetime.now().timestamp()) + 60, "channel_id": str(meta["id"])}).encode()
    from app import core_client
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(MetaCloudProvider, "test", lambda self, c: (_ for _ in ()).throw(httpx.ConnectError("sin red")))
        assert client.post(f"/internal/channels/{meta['id']}/test", content=raw, headers={"X-Signature": core_client.sign(raw)}).json()["ok"] is False
    mid = _inbound(client, channel, queue)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(worker.commercial, "respond", lambda *a, **k: (_ for _ in ()).throw(err.value))
        worker.process(queue, mid)
    with engine.connect() as conn:
        last_error = conn.execute(select(messages.c.last_error).where(messages.c.id == uuid.UUID(mid))).scalar()
    for secret in ("EAAG-token-secreto-0123", "app-secret-secreto-0123", "verify-token-secreto-0123"):
        assert secret not in out and secret not in caplog.text and secret not in (last_error or "")


def test_internal_no_atiende_por_el_tunel_y_sin_documentacion(client):
    r = client.post("/internal/jobs", content=b"{}", headers={"X-Forwarded-For": "203.0.113.9"})
    assert r.status_code == 404
    assert client.get("/docs").status_code == 404 and client.get("/openapi.json").status_code == 404
    assert client.get("/health").json() == {"status": "ok"}  # sin detalles de configuración


def test_simulador_solo_con_entorno_permitido():
    env = {**os.environ, "APP_ENV": "staging", "WHATSAPP_SIMULATOR": "1"}
    r = subprocess.run([sys.executable, "-c", "import app.config"], env=env, capture_output=True, text=True, cwd=HERE)
    assert r.returncode != 0 and "solo development o test" in r.stderr


def test_probar_canal_exige_que_la_firma_cubra_el_canal(client):
    import json as _json
    import time as _time

    from app import core_client
    meta = make_channel("META_CLOUD")
    raw = _json.dumps({"exp": int(_time.time()) + 60, "channel_id": str(uuid.uuid4())}).encode()
    r = client.post(f"/internal/channels/{meta['id']}/test", content=raw, headers={"X-Signature": core_client.sign(raw)})
    assert r.status_code == 403


def test_reordenador_filtra_y_si_se_cae_vuelve_a_pgvector():
    hits = [rag.Hit("Recinto: Salón Gran Imperial. Aforo: 500 personas.", "RECINTO", 0.70), rag.Hit("Silla Tiffany.", "CATALOGO", 0.50)]

    def handler(request: httpx.Request):
        return httpx.Response(200, json={"results": [{"index": 0, "relevance_score": -0.4}, {"index": 1, "relevance_score": -10.9}]})

    rr = lambda q, h: rag.rerank(q, h, client=httpx.Client(base_url="http://rr", transport=httpx.MockTransport(handler)))  # noqa: E731
    assert [h.source_type for h in bot.relevant("¿Cuántos caben?", hits, rerank=rr)] == ["RECINTO"]

    def caido(q, h):
        raise httpx.ConnectError("sin reordenador")

    assert len(bot.relevant("¿Cuántos caben?", hits, rerank=caido)) == 2  # ambos ≥ 0.44 de similitud


def test_preguntas_de_precio_no_se_contestan_con_el_rag(core):
    tid = str(uuid.uuid4())
    for q in ("¿Cuánto cuesta la silla Tiffany?", "Mi presupuesto es de 400 mil", "¿Me cotizan una boda?"):
        got = bot.answer(tid, q, model=FakeLLM("no debe llamarse"), embed=fake_embed)
        assert got.handoff and got.text == bot.QUOTE
    assert not bot.PRICE.search("¿Cuántos días dura vigente la cotización?")


def test_puntuacion_limpia():
    assert bot.tidy("Monterrey, N.L.. Aforo : 500 personas... ok") == "Monterrey, N.L. Aforo: 500 personas... ok"
