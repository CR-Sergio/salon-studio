"""Mide la latencia del LLM local (P-40, docs/PLAN_FASE3.md §5.1) en Ollama: GPU vs CPU, y si llama bien a una herramienta.

    python scripts/medir_llm.py [http://127.0.0.1:11434] [modelo ...]

No usa datos de clientes: preguntas de ejemplo en español con el catálogo demo. No guarda nada; imprime JSON.
"""
import json
import statistics
import sys
import time

import httpx

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:11434"
MODELS = sys.argv[2:] or ["qwen3.5:4b", "qwen3.5:2b"]
RUNS = 5
SYSTEM = ("Eres el asistente comercial de WhatsApp del Salón Gran Imperial. Responde en español, breve y cálido. "
          "Usa solo los datos que te dan. Nunca inventes precios: para cualquier precio llama a la herramienta estimate_quote.")
CONTEXT = ("Catálogo: Mantel Velvet Terracota; Silla Crossback de madera; Copa Filo de Oro; Centro de mesa alto con base de herrería. "
           "Recinto: Salón Gran Imperial, aforo 300, Av. Ricardo Margáin 450.")
QUESTION = "Hola, ¿qué tipos de silla y manteles tienen para una boda?"
TOOL_QUESTION = "¿Cuánto me sale una boda de 250 personas el 20 de marzo de 2027 con sillas crossback?"
TOOLS = [{"type": "function", "function": {
    "name": "estimate_quote", "description": "Calcula el precio con el motor de reglas del salón",
    "parameters": {"type": "object", "required": ["guest_count", "event_date"], "properties": {
        "guest_count": {"type": "integer"}, "event_date": {"type": "string", "description": "AAAA-MM-DD"},
        "items": {"type": "array", "items": {"type": "string"}}}}}}]


def chat(client: httpx.Client, model: str, content: str, num_gpu: int | None, tools=None) -> dict:
    options = {"num_predict": 160, "temperature": 0.2}
    if num_gpu is not None:
        options["num_gpu"] = num_gpu  # 0 = todo en CPU (cuando el render ocupa la GPU)
    body = {"model": model, "stream": False, "think": False, "keep_alive": "60s", "options": options,
            "messages": [{"role": "system", "content": f"{SYSTEM}\n{CONTEXT}"}, {"role": "user", "content": content}]}
    if tools:
        body["tools"] = tools
    t = time.perf_counter()
    r = client.post(f"{URL}/api/chat", json=body, timeout=600)
    r.raise_for_status()
    out = r.json()
    out["_wall_s"] = time.perf_counter() - t
    return out


def measure(client: httpx.Client, model: str, num_gpu: int | None) -> dict:
    chat(client, model, "hola", num_gpu)  # carga el modelo (no se cuenta)
    walls, tps, prompt = [], [], []
    for _ in range(RUNS):
        o = chat(client, model, QUESTION, num_gpu)
        walls.append(o["_wall_s"])
        tps.append(o["eval_count"] / (o["eval_duration"] / 1e9))
        prompt.append(o.get("prompt_eval_duration", 0) / 1e9)
    return {"respuesta_s_mediana": round(statistics.median(walls), 2), "tokens_por_s": round(statistics.median(tps), 1),
            "prompt_s": round(statistics.median(prompt), 2), "tokens_respuesta": o["eval_count"]}


def tool_check(client: httpx.Client, model: str) -> dict:
    o = chat(client, model, TOOL_QUESTION, None, TOOLS)
    calls = o["message"].get("tool_calls") or []
    args = calls[0]["function"]["arguments"] if calls else None
    ok = bool(args) and args.get("guest_count") == 250 and str(args.get("event_date", "")).startswith("2027-03-20")
    return {"llamo_herramienta": bool(calls), "argumentos": args, "correcto": ok, "s": round(o["_wall_s"], 2)}


def embed_check(client: httpx.Client) -> dict:
    t = time.perf_counter()
    r = client.post(f"{URL}/api/embed", json={"model": "bge-m3", "input": [CONTEXT, QUESTION]}, timeout=600)
    r.raise_for_status()
    dims = len(r.json()["embeddings"][0])
    return {"dimensiones": dims, "s_2_textos": round(time.perf_counter() - t, 2)}


def main() -> None:
    res = {}
    with httpx.Client() as client:
        for model in MODELS:
            res[model] = {"gpu": measure(client, model, None), "cpu": measure(client, model, 0), "herramienta": tool_check(client, model)}
            print(model, json.dumps(res[model], ensure_ascii=False), flush=True)
        res["bge-m3"] = embed_check(client)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
