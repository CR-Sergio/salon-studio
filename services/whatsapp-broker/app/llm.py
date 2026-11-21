"""Modelo de lenguaje intercambiable (P-40): LOCAL = Ollama en la GTX 1660; NUBE = solo la interfaz (compatible OpenAI).

Prioridad de la GPU: si hay un render en curso, el bot contesta con el modelo chico en CPU (`num_gpu: 0`) y nunca
le quita VRAM al render (PLAN_FASE3 §5). Los embeddings (bge-m3) siempre en CPU por la misma razón.
"""
import hashlib
import json
import logging
import re
import time
from typing import NamedTuple, Protocol

import httpx

from app import config, core_client
from app.crypto import decrypt

log = logging.getLogger("broker.llm")


class Reply(NamedTuple):
    text: str
    model: str
    device: str  # GPU | CPU | CLOUD


class LLM(Protocol):
    def chat(self, messages: list[dict], busy: bool, schema: dict | None = None) -> Reply: ...


class OllamaLLM:
    def __init__(self, client: httpx.Client | None = None):
        self.client = client or httpx.Client(base_url=config.OLLAMA_URL, timeout=120)

    def chat(self, messages: list[dict], busy: bool, schema: dict | None = None) -> Reply:
        model = config.LLM_CPU_MODEL if busy else config.LLM_GPU_MODEL
        options = {"temperature": 0.2, "num_predict": 300} | ({"num_gpu": 0} if busy else {})
        # GPU: se suelta a los 60 s para devolverle la VRAM al render (PLAN_FASE3 §5); CPU: se queda en RAM 10 min
        body = {"model": model, "messages": messages, "stream": False, "think": False,
                "keep_alive": "10m" if busy else "60s", "options": options}
        if schema:  # Q8: salida estructurada (Ollama `format` con el JSON Schema)
            body["format"] = schema
        r = self.client.post("/api/chat", json=body)
        r.raise_for_status()
        return Reply(r.json()["message"]["content"].strip(), model, "CPU" if busy else "GPU")


class CloudLLM:
    """Solo la interfaz (MrM: no se contrata nada). Cualquier servicio compatible con /chat/completions."""

    def __init__(self, client: httpx.Client, model: str):
        self.client, self.model = client, model

    @classmethod
    def from_settings(cls, cfg: dict) -> "CloudLLM":
        key = decrypt(cfg.get("credentials_encrypted")).get("api_key", "")
        return cls(httpx.Client(base_url=cfg["url"], timeout=60, headers={"Authorization": f"Bearer {key}"}), cfg["model"])

    def chat(self, messages: list[dict], busy: bool, schema: dict | None = None) -> Reply:
        body = {"model": self.model, "messages": messages, "temperature": 0.2}
        if schema:  # Q8: salida estructurada (compatible OpenAI)
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "respuesta", "schema": schema, "strict": True}}
        r = self.client.post("/chat/completions", json=body)
        r.raise_for_status()
        return Reply(r.json()["choices"][0]["message"]["content"].strip(), self.model, "CLOUD")


class FakeLLM:
    """Solo E2E_FAKE_LLM (Playwright): contesta con la primera línea de los datos que recibió. Con esquema (Q8) contesta
    la clase de la frase con las mismas palabras clave del respaldo, en JSON válido."""

    def chat(self, messages: list[dict], busy: bool, schema: dict | None = None) -> Reply:
        if schema:
            from app import guest_notes  # diferido: guest_notes importa este módulo
            text = messages[-1]["content"].split("<texto>", 1)[-1].split("</texto>", 1)[0]
            c = guest_notes.keywords(text)
            return Reply(json.dumps({"kind": c.kind.value, "detail": c.detail}), "falso-e2e", "CPU" if busy else "GPU")
        datos = messages[-1]["content"].split("<datos>\n", 1)[-1].split("\n", 1)[0]
        return Reply(f"Con gusto. {datos}", "falso-e2e", "CPU" if busy else "GPU")


# Tabla fija del embedding falso: así las preguntas de aforo encuentran el dato aunque no repitan "aforo"
FAKE_SYNONYMS = {w: "aforo" for w in ("cuántas", "cuantas", "personas", "caben", "capacidad", "invitados", "cupo")}


def fake_embed(texts: list[str]) -> list[list[float]]:
    """Bolsa de palabras con hash (determinista): textos con palabras en común quedan cerca."""
    out = []
    for t in texts:
        v = [0.0] * 1024
        for w in (FAKE_SYNONYMS.get(w, w) for w in re.findall(r"\w{4,}", t.lower())):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 1024] += 1.0
        out.append(v if any(v) else [1.0] + [0.0] * 1023)
    return out


def embed(texts: list[str], client: httpx.Client | None = None) -> list[list[float]]:
    if config.E2E_FAKE_LLM:
        return fake_embed(texts)
    c = client or httpx.Client(base_url=config.OLLAMA_URL, timeout=120)
    r = c.post("/api/embed", json={"model": config.EMBED_MODEL, "input": texts, "keep_alive": "10m", "options": {"num_gpu": 0}})
    r.raise_for_status()
    return r.json()["embeddings"]


_settings: dict = {"at": float("-inf"), "cfg": {}}


def settings() -> dict:
    """La elección de "Procesamiento IA" (core-api), releída cada 30 s. Si el core-api no responde, la última conocida."""
    if time.monotonic() - _settings["at"] > config.LLM_CONFIG_TTL_S:
        try:
            _settings["cfg"] = core_client.llm_config()
        except httpx.HTTPError as e:
            log.warning("no se pudo leer la configuración del modelo: %s", type(e).__name__)
        _settings["at"] = time.monotonic()
    return _settings["cfg"]


def provider(cfg: dict | None = None) -> LLM:
    if config.E2E_FAKE_LLM:
        return FakeLLM()
    cfg = settings() if cfg is None else cfg
    return CloudLLM.from_settings(cfg) if cfg.get("provider") == "CLOUD" else OllamaLLM()
