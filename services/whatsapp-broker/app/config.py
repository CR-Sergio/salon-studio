"""Configuración del broker (P-38, P-39, P-40). Sin secretos en código: todo sale del entorno."""
import os

APP_ENV = os.environ.get("APP_ENV", "development")
# MrM 14/11/2026: el simulador nunca en producción; el broker no arranca si alguien lo deja encendido
WHATSAPP_SIMULATOR = os.environ.get("WHATSAPP_SIMULATOR", "0") == "1"
if WHATSAPP_SIMULATOR and APP_ENV == "production":
    raise RuntimeError("WHATSAPP_SIMULATOR=1 no se permite con APP_ENV=production")
# Pruebas de interfaz (Playwright): LLM y embeddings deterministas sin Ollama, como E2E_FAKE_RENDER en ai-pipeline
E2E_FAKE_LLM = os.environ.get("E2E_FAKE_LLM", "0") == "1"
if E2E_FAKE_LLM and APP_ENV == "production":
    raise RuntimeError("E2E_FAKE_LLM=1 no se permite con APP_ENV=production")

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://salon:salon@127.0.0.1:5433/salon")
REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")
INTERNAL_SECRET = os.environ.get("INTERNAL_SECRET", "")  # firma core-api ↔ broker (32+)
AI_CREDENTIALS_KEY = os.environ.get("AI_CREDENTIALS_KEY", "")  # Fernet: credenciales de Meta guardadas por el core-api
CORE_API_INTERNAL_URL = os.environ.get("CORE_API_INTERNAL_URL", "http://127.0.0.1:8000")
META_GRAPH_URL = os.environ.get("META_GRAPH_URL", "https://graph.facebook.com/v23.0")  # versión fija de la Graph API
WORKER = os.environ.get("WA_WORKER", "1") == "1"  # las pruebas lo apagan y procesan a mano

# P-40: modelo de lenguaje intercambiable
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "LOCAL")  # LOCAL (Ollama) | CLOUD (solo la interfaz)
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
LLM_GPU_MODEL = os.environ.get("LLM_GPU_MODEL", "qwen3.5:4b")  # GPU libre: 1.7 s (PLAN_FASE3 §5.1)
LLM_CPU_MODEL = os.environ.get("LLM_CPU_MODEL", "qwen3.5:2b")  # render en curso: CPU, 4.5 s
EMBED_MODEL = os.environ.get("EMBED_MODEL", "bge-m3")
CLOUD_LLM_URL = os.environ.get("CLOUD_LLM_URL", "")
CLOUD_LLM_MODEL = os.environ.get("CLOUD_LLM_MODEL", "")
CLOUD_LLM_KEY = os.environ.get("CLOUD_LLM_KEY", "")

MAX_WEBHOOK_BYTES = 256 * 1024
MAX_ATTEMPTS = 5  # luego, cola de fallidos (Sprint 9: aceptación)
WINDOW_HOURS = 24  # ventana de servicio de WhatsApp
