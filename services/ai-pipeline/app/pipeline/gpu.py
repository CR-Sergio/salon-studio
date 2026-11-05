"""GPU: detección y liberación de VRAM entre pasos (DEC 06/11/2026: en la GTX 1660 los modelos van de uno en uno)."""
import gc
import os


def fake() -> bool:
    """Modelos falsos (sin GPU ni pesos) para la integración continua y las pruebas (Plan Fase 2, Sprint 5)."""
    return os.environ.get("AI_FAKE_MODELS") == "1"


def gpu_info() -> dict:
    if fake():
        return {"gpu": "FAKE", "vram_mb": 0, "vram_free_mb": 0, "cuda": False}
    try:
        import torch
    except ImportError:
        return {"gpu": None, "cuda": False}
    if not torch.cuda.is_available():
        return {"gpu": None, "cuda": False}
    free, total = torch.cuda.mem_get_info()
    return {"gpu": torch.cuda.get_device_name(0), "vram_mb": total // 2**20, "vram_free_mb": free // 2**20, "cuda": True}


def device() -> str:
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


def free_vram() -> None:
    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except ImportError:
        pass
