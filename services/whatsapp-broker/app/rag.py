"""RAG del tenant (P-40): fragmentos con embedding bge-m3 en pgvector, siempre filtrados por tenant (guardarrail 1).

shortcut: se sincroniza con el core-api en cada pregunta (solo se embeben los textos que cambiaron); con mucho
tráfico, cambiarlo por un aviso del core-api al editar catálogo, reglas o recintos.
"""
import hashlib
import time
import uuid
from typing import Callable, NamedTuple

import httpx
from sqlalchemy import and_, delete, insert, or_, select

from app import config, core_client, llm
from app.config import KNOWLEDGE_SYNC_SECONDS
from app.db import chunks, engine

Embedder = Callable[[list[str]], list[list[float]]]


class Hit(NamedTuple):
    text: str
    source_type: str
    similarity: float
    score: float | None = None  # puntaje del reordenador (logit del cross-encoder), si se usó


def _hash(doc: dict) -> str:
    return hashlib.sha256(f"{doc['source_type']}|{doc['source_id']}|{doc['text']}".encode()).hexdigest()


_last_sync: dict[str, float] = {}


def sync(tenant_id: str, docs: list[dict] | None = None, embed: Embedder = llm.embed) -> int:
    """Deja en la base exactamente los fragmentos actuales del tenant. Devuelve cuántos embebió.
    Sin `docs`, consulta al core-api a lo mucho cada KNOWLEDGE_SYNC_SECONDS por tenant."""
    if docs is None:
        if time.monotonic() - _last_sync.get(tenant_id, -1e9) < KNOWLEDGE_SYNC_SECONDS:
            return 0
        docs = core_client.knowledge(tenant_id)
        _last_sync[tenant_id] = time.monotonic()
    wanted = {_hash(d): d for d in docs}
    with engine.begin() as conn:
        have = set(conn.scalars(select(chunks.c.content_hash).where(chunks.c.tenant_id == uuid.UUID(tenant_id))))
        stale = have - set(wanted)
        if stale:
            conn.execute(delete(chunks).where(chunks.c.tenant_id == uuid.UUID(tenant_id), chunks.c.content_hash.in_(stale)))
        new = [h for h in wanted if h not in have]
        if new:
            vectors = embed([wanted[h]["text"] for h in new])
            conn.execute(insert(chunks), [{"id": uuid.uuid4(), "tenant_id": uuid.UUID(tenant_id), "source_type": wanted[h]["source_type"],
                                           "source_id": wanted[h]["source_id"], "content_hash": h, "text": wanted[h]["text"],
                                           "embedding": v} for h, v in zip(new, vectors)])
    return len(new)


class Scope(NamedTuple):
    """Sprint 11 · §6.4: el bot de invitados busca solo en su evento y su recinto."""
    event_id: str
    location_id: str


def _filter(scope: Scope | None):
    """Sin `scope` (bot comercial) nunca un fragmento EVENTO: un lead no ve datos del evento de otro cliente (P-44)."""
    if scope is None:
        return chunks.c.source_type != "EVENTO"
    return or_(and_(chunks.c.source_type == "EVENTO", chunks.c.source_id == scope.event_id),
               and_(chunks.c.source_type == "RECINTO", chunks.c.source_id == scope.location_id))


def search(tenant_id: str, question: str, k: int = 4, embed: Embedder = llm.embed, scope: Scope | None = None) -> list[Hit]:
    vector = embed([question])[0]
    distance = chunks.c.embedding.cosine_distance(vector)
    with engine.connect() as conn:
        rows = conn.execute(select(chunks.c.text, chunks.c.source_type, (1 - distance).label("sim"))
                            .where(chunks.c.tenant_id == uuid.UUID(tenant_id), _filter(scope)).order_by(distance).limit(k)).all()
    return [Hit(r.text, r.source_type, float(r.sim)) for r in rows]


def rerank(question: str, hits: list[Hit], client: httpx.Client | None = None) -> list[Hit]:
    """bge-reranker-v2-m3 en llama.cpp (/v1/rerank): reordena lo que trajo pgvector y le pone su puntaje."""
    if not hits:
        return []
    c = client or httpx.Client(base_url=config.RERANKER_URL, timeout=30)
    r = c.post("/v1/rerank", json={"query": question, "documents": [h.text for h in hits]})
    r.raise_for_status()
    scored = [hits[x["index"]]._replace(score=round(float(x["relevance_score"]), 3)) for x in r.json()["results"]]
    return sorted(scored, key=lambda h: h.score, reverse=True)
