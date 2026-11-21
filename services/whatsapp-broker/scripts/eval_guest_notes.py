"""Q8 · suite de 20 frases de guest_notes.classify contra el modelo real (SPRINT11_DISENO §8.6).

Pasa si las 20 salen con la clase esperada y con source = LLM. Corre aparte, como la de calidad del bot del Sprint 9:
    cd services/whatsapp-broker && PYTHONPATH=. python scripts/eval_guest_notes.py   # Ollama en OLLAMA_URL
Usa OLLAMA_URL y LLM_GPU_MODEL del entorno.
"""
import json
import sys
import time

from app import guest_notes, llm


def main() -> int:
    suite = json.loads(guest_notes.SUITE.read_text(encoding="utf-8"))
    model = llm.OllamaLLM()
    model.chat([{"role": "user", "content": "Responde solo: listo"}], False)  # carga el modelo; la primera vez pasa de 5 s
    ok = 0
    for case in suite:
        t0 = time.perf_counter()
        c = guest_notes.classify(case["text"], model, busy=False)  # mide el 4B en la GPU libre
        good = c.kind.value == case["kind"] and c.source == "LLM"
        ok += good
        mark = "OK " if good else "MAL"
        print(f"{mark} {case['kind']:<10} → {c.kind.value:<10} {c.source:<8} {int((time.perf_counter() - t0) * 1000):>5} ms  {case['text']}"
              f"{'  (trampa)' if case.get('trap') else ''}{f'  [{c.detail}]' if c.detail else ''}")
    print(f"\n{ok}/{len(suite)} con la clase esperada y source = LLM")
    return 0 if ok == len(suite) else 1


if __name__ == "__main__":
    sys.exit(main())
