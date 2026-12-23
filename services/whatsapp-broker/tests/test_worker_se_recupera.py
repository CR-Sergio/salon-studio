"""El worker sigue vivo y ningún mensaje se queda sin contestar si la base o Redis fallan un momento."""
import threading
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app import worker
from app.db import engine, messages
from tests.conftest import payload, sign


def _post(client, channel):
    raw = payload(channel)
    return client.post("/api/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": sign(channel, raw)})


def _run(queue, until):
    stop = threading.Event()
    t = threading.Thread(target=worker.run_forever, args=(queue, stop), daemon=True)
    t.start()
    ok = until.wait(5)
    stop.set()
    t.join(5)
    return ok


def test_una_falla_al_guardar_el_error_no_mata_el_hilo(queue, monkeypatch):
    second = threading.Event()

    def process(queue, message_id):
        if message_id == "a":
            raise RuntimeError("la base no responde")
        second.set()

    monkeypatch.setattr(worker, "process", process)
    monkeypatch.setattr(worker, "recover", lambda queue: None)
    queue.push("a")
    queue.push("b", delay=0.1)
    assert _run(queue, second)


def test_si_la_cola_falla_al_recibir_se_acepta_y_se_recoge_despues(client, queue, channel, core, monkeypatch):
    push = queue.push
    monkeypatch.setattr(queue, "push", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("redis")))
    assert _post(client, channel).status_code == 200
    monkeypatch.setattr(queue, "push", push)
    worker.recover(queue)
    assert queue.items == {}  # recién llegado: puede estar en proceso
    with engine.begin() as conn:
        conn.execute(update(messages).values(created_at=func.now() - timedelta(minutes=5)))
    worker.recover(queue)
    [mid] = queue.pop_due()
    worker.process(queue, mid)
    with engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(messages).where(messages.c.direction == "OUT")) == 1
    worker.recover(queue)
    assert queue.items == {}


@pytest.mark.parametrize("delay", [30])
def test_recoger_no_adelanta_un_reintento_que_ya_espera(client, queue, channel, core, delay):
    _post(client, channel)
    with engine.begin() as conn:
        conn.execute(update(messages).values(created_at=func.now() - timedelta(minutes=5)))
    [mid] = queue.pop_due()
    queue.push(mid, delay=delay)
    at = queue.items[mid]
    worker.recover(queue)
    assert queue.items == {mid: at} and uuid.UUID(mid)
