# Guía · Uso del plugin ECC en Salón Studio

> MrM instaló el plugin **ECC** (`ecc@ecc`) y copió sus reglas a `.claude/rules/ecc/`. **La jerarquía no cambia:** `CLAUDE.md` del proyecto, el SRS v5.0, la Definición Operativa v1.0 y `docs/DECISIONES.md` mandan sobre cualquier regla, skill o agente de ECC. Si una regla de ECC contradice algo de esos documentos, gana el documento y se anota en DECISIONES.

## Siempre (todas las fases)

| Cuándo | Qué de ECC | Para qué |
|---|---|---|
| Antes de construir algo nuevo (un modelo, una librería, una integración) | skills **search-first** y **deep-research** | Buscar lo que ya existe (licencia, mantenimiento, costo) antes de escribir código; registrar fuentes |
| Al cerrar cada tarea | skills **security-review** y **verification-loop**; comando **/quality-gate** | Revisión de seguridad, verificación de que lo pedido se cumplió con evidencia (pruebas, renders mirados), formato del código |
| Al final de cada tarea larga | comando **/save-session** | Guardar el estado para retomarlo si la sesión se corta por límite de uso |
| Commits grandes | agente **commit-reviewer** | Mensaje en español, convencional, coherente con el historial |

## Por servicio

| Servicio | Skills, agentes y comandos | Uso concreto |
|---|---|---|
| **ai-pipeline** (Python, PyTorch, difusión) | skills **pytorch-patterns** y **mle-workflow**; agente **mle-reviewer** | Memoria en la GTX 1660, dtypes, offload; reproducibilidad (revisiones fijas en `models.lock.json`, semillas); evaluación antes/después; el reviewer revisa cada cambio del pipeline |
| **core-api** (FastAPI) | skill **fastapi-patterns**; comando **/fastapi-review** (agente fastapi-reviewer) | Dependencias, Pydantic, async, OpenAPI del SRS §5, aislamiento por tenant |
| **web** (Next.js + React) | skills **react-patterns**, **e2e-testing** y **browser-qa** | Componentes fieles a los mockups de Stitch; E2E con Playwright; QA visual en el navegador |

## Calidad de los renders (Fase 2)

| Necesidad | Qué de ECC | Cómo se aplica aquí |
|---|---|---|
| Comparar motores de render | skill **benchmark-methodology** | Misma foto, mismo pedido, mismas protecciones y métricas para todos; tiempos y costos medidos, no estimados; resultados en `docs/BAKEOFF_MOTORES.md` |
| Medir calidad de forma repetible | skill **eval-harness** | `scripts/calibrar.py` + `datos/calidad/` (163 recortes etiquetados): métricas por objeto con umbrales calibrados |
| Que un cambio no empeore lo que ya estaba bien | skill **ai-regression-testing** | Re-correr el set etiquetado y las pruebas con modelos falsos antes de aceptar un cambio del pipeline |
| Iterar generador ↔ evaluador | skill **gan-style-harness** | Generar → medir (métricas por objeto) → MIRAR el render → corregir, con un tope de iteraciones |
| Probar modelos por API sin depender de la GTX 1660 | skill **fal-ai-media** | FLUX.2 [klein], Qwen-Image-Edit, Nano Banana y TRELLIS.2 por fal.ai (llave `FAL_KEY` en `.env`, nunca en git) |

## Por fase del roadmap (SRS §6)

| Fase | Además de lo anterior |
|---|---|
| **Fase 2 · Render IA** (actual) | benchmark-methodology, eval-harness, ai-regression-testing, gan-style-harness, fal-ai-media, pytorch-patterns, mle-workflow, mle-reviewer |
| **Fase 3 · WhatsApp y bot RAG** | search-first antes de elegir la librería del Cloud API; agente **rag-pipeline-reviewer** para el bot; fastapi-patterns en el broker; security-review del webhook (firma de Meta) |
| **Fase 4 · Croquis 2D y check-in QR** | react-patterns, e2e-testing y browser-qa (Konva); search-first para el QR sin internet en la app móvil |

## Reglas de uso
- Un skill o agente de ECC **propone**; el documento **decide**. Lo que no esté en los documentos sigue yendo a `docs/DECISIONES.md` como pendiente para MrM.
- Los subagentes de ECC se lanzan cuando la tarea lo justifica (revisiones de código grandes, investigación amplia); lo demás se hace en la sesión.
- Las llaves de proveedores (fal.ai, Google, RunPod) solo en `.env`.
