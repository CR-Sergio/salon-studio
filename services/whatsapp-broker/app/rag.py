"""RAG del tenant (P-40): fragmentos con embedding bge-m3 en pgvector, siempre filtrados por tenant (guardarrail 1).

shortcut: se sincroniza con el core-api en cada pregunta (solo se embeben los textos que cambiaron); con mucho
tráfico, cambiarlo por un aviso del core-api al editar catálogo, reglas o recintos.
"""
import hashlib
import uuid
from typing import Callable, NamedTuple

from sqlalchemy import delete, insert, select

from app import core_client, llm
from app.db import chunks, engine

Embedder = Callable[[list[str]], list[list[float]]]


class Hit(NamedTuple):
    text: str
    source_type: str
    similarity: float


def _hash(doc: dict) -> str:
    return hashlib.sha256(f"{doc['source_type']}|{doc['source_id']}|{doc['text']}".encode()).hexdigest()


def sync(tenant_id: str, docs: list[dict] | None = None, embed: Embedder = llm.embed) -> int:
    """Deja en la base exactamente los fragmentos actuales del tenant. Devuelve cuántos embebió."""
    docs = core_client.knowledge(tenant_id) if docs is None else docs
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


def search(tenant_id: str, question: str, k: int = 4, embed: Embedder = llm.embed) -> list[Hit]:
    vector = embed([question])[0]
    distance = chunks.c.embedding.cosine_distance(vector)
    with engine.connect() as conn:
        rows = conn.execute(select(chunks.c.text, chunks.c.source_type, (1 - distance).label("sim"))
                            .where(chunks.c.tenant_id == uuid.UUID(tenant_id)).order_by(distance).limit(k)).all()
    return [Hit(r.text, r.source_type, float(r.sim)) for r in rows]
