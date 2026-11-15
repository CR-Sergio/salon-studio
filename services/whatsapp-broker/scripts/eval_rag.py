"""Suite de regresión del RAG (MrM 14/11/2026): 50 frases (eval/rag_suite.json) sobre los datos del salón demo
(eval/demo_docs.json), con y sin reordenador. Mide "contesta cuando debe" (frases SI) y "no contesta cuando no debe"
(frases NO), primero en la compuerta (sin LLM, barriendo el umbral) y luego de punta a punta con el LLM real.

    PYTHONPATH=. python scripts/eval_rag.py                # Ollama en OLLAMA_URL y llama.cpp en RERANKER_URL
"""
import json
import os
import sys
from pathlib import Path

import httpx

from app import bot, llm, rag

HERE = Path(__file__).resolve().parents[1] / "eval"
TOP_K = 8


def cos(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    return dot / ((sum(x * x for x in a) ** 0.5) * (sum(y * y for y in b) ** 0.5))


def retrieve(docs: list[dict], doc_vecs: list[list[float]], q_vec: list[float]) -> list[rag.Hit]:
    ranked = sorted(((cos(q_vec, v), d) for v, d in zip(doc_vecs, docs)), key=lambda x: -x[0])[:TOP_K]
    return [rag.Hit(d["text"], d["source_type"], s) for s, d in ranked]


def rates(rows: list[dict], answered_key: str) -> dict:
    si = [r for r in rows if r["esperado"] == "SI"]
    no = [r for r in rows if r["esperado"] == "NO"]
    return {"contesta_cuando_debe": f"{sum(r[answered_key] for r in si)}/{len(si)}",
            "no_contesta_cuando_no_debe": f"{sum(not r[answered_key] for r in no)}/{len(no)}",
            "aciertos": sum(r[answered_key] == (r["esperado"] == "SI") for r in rows)}


def best_threshold(rows: list[dict], key: str) -> tuple[float, int]:
    """Umbral que maximiza los aciertos de la compuerta (las de precio ya salen por la ruta de cotización)."""
    best = (None, -1)
    for t in sorted({r[key] for r in rows}):
        ok = sum(((not r["precio"]) and r[key] >= t) == (r["esperado"] == "SI") for r in rows)
        if ok > best[1]:
            best = (t, ok)
    return best


def main() -> None:
    suite = json.loads((HERE / "rag_suite.json").read_text(encoding="utf-8"))["frases"]
    docs = json.loads((HERE / "demo_docs.json").read_text(encoding="utf-8"))
    doc_vecs = llm.embed([d["text"] for d in docs])
    q_vecs = llm.embed([f["texto"] for f in suite])
    reranker = httpx.Client(base_url=os.environ.get("RERANKER_URL", "http://127.0.0.1:8085"), timeout=60)
    rows = []
    for f, qv in zip(suite, q_vecs):
        hits = retrieve(docs, doc_vecs, qv)
        reranked = rag.rerank(f["texto"], hits, client=reranker)
        rows.append({**f, "precio": bool(bot.PRICE.search(f["texto"])), "sim": round(hits[0].similarity, 3),
                     "rerank": reranked[0].score, "hits": hits, "reranked": reranked})
    t_sim, _ = best_threshold(rows, "sim")
    t_rr, _ = best_threshold(rows, "rerank")
    for r in rows:
        r["gate_sin"] = not r["precio"] and r["sim"] >= bot.MIN_SIMILARITY
        r["gate_sin_mejor"] = not r["precio"] and r["sim"] >= t_sim
        r["gate_con"] = not r["precio"] and r["rerank"] >= t_rr
    report = {"compuerta": {
        "sin_reordenador_umbral_actual": {"umbral": bot.MIN_SIMILARITY, **rates(rows, "gate_sin")},
        "sin_reordenador_mejor_umbral": {"umbral": t_sim, **rates(rows, "gate_sin_mejor")},
        "con_reordenador_mejor_umbral": {"umbral": t_rr, **rates(rows, "gate_con")},
    }}
    # punta a punta con el LLM real (GPU libre): el modelo también puede decir "No tengo ese dato"
    model = llm.OllamaLLM(httpx.Client(base_url=llm.config.OLLAMA_URL, timeout=600))  # la primera carga con poca RAM tarda
    for name, gate, thr, use_rr in (("sin_reordenador", "gate_sin_mejor", t_sim, False), ("con_reordenador", "gate_con", t_rr, True)):
        for r in rows:
            if not r[gate]:
                r[f"e2e_{name}"] = False
                continue
            hits = [h for h in (r["reranked"] if use_rr else r["hits"]) if (h.score if use_rr else h.similarity) >= thr][:4]
            msgs = [{"role": "system", "content": bot.SYSTEM},
                    {"role": "user", "content": "<datos>\n" + "\n".join(h.text for h in hits) + f"\n</datos>\n<cliente>{r['texto']}</cliente>"}]
            text = bot.tidy(model.chat(msgs, busy=False).text)
            r[f"e2e_{name}"] = not ("no tengo ese dato" in text.lower() or bot.invented_money(text))
            r[f"respuesta_{name}"] = text
        report[f"punta_a_punta_{name}"] = rates(rows, f"e2e_{name}")
    report["detalle"] = [{k: r.get(k) for k in ("tipo", "texto", "esperado", "precio", "sim", "rerank", "e2e_sin_reordenador",
                                                "e2e_con_reordenador", "respuesta_con_reordenador")} for r in rows]
    (HERE / "resultado_rag.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "detalle"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.exit(main())
