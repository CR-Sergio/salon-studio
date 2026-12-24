"""Una ruta `async def` con SQL espera los candados en el hilo que atiende a todos. Si quien tiene el candado respondió un error,
necesita ese mismo hilo para soltarlo: la API entera se queda congelada y PostgreSQL no lo ve como deadlock."""
import inspect

from fastapi.routing import APIRoute

from app.db import get_db
from app.main import app


def _uses_db(dependant) -> bool:
    return dependant.call is get_db or any(_uses_db(d) for d in dependant.dependencies)


def _async_calls(dependant):
    if inspect.iscoroutinefunction(dependant.call) and _uses_db(dependant):
        yield dependant.call
    for d in dependant.dependencies:
        yield from _async_calls(d)


def _routes(router):
    for r in router.routes:
        if isinstance(r, APIRoute):
            yield r
        elif inner := getattr(r, "original_router", None):
            yield from _routes(inner)


def test_ninguna_ruta_async_usa_la_base():
    routes = list(_routes(app))
    assert len(routes) > 100
    assert [f"{r.path}: usa `def` y `body: dict = Depends(signed_body)`" for r in routes if list(_async_calls(r.dependant))] == []
