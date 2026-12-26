"""Core API transaccional (SRS §1.1) · OpenAPI 3.0.3 "Event, AI Visual Rendering & CRM API" 5.0.0 (SRS §5)."""
import logging
import re

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.openapi.utils import get_openapi
from sqlalchemy.exc import TimeoutError as PoolTimeout

from app import ratelimit
from app.config import CORS_ORIGINS, JWT_SECRET
from app.routers import (ai_admin, auth, bot_tools, business_rules, calendar, company_config, catalog, closure, dashboard, door, events, future, guest_tools, layout, leads, locations,
                         photos, platform, public, quotations, renders, survey_tools, users, whatsapp, whatsapp_portal)

if len(JWT_SECRET) < 32:
    raise RuntimeError("Falta JWT_SECRET (mínimo 32 caracteres). Ver .env.example")

if not ratelimit.TRUSTED_PROXIES:
    logging.getLogger("salon.auth").warning(
        "TRUSTED_PROXIES vacío: el límite de intentos por IP no ve la IP real detrás del proxy (ver .env.example)")

class MaskSignedLinks(logging.Filter):
    """Todo /api/v1/public/<recurso>/<token> es un enlace firmado (B04, acceso del anfitrión): el access log lo escribe con •••."""
    SIGNED = re.compile(r"(/api/v1/public/[a-z-]+/)[^/?\s\"]+")

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(self.SIGNED.sub(r"\1•••", a) if isinstance(a, str) else a for a in record.args)
        return True


logging.getLogger("uvicorn.access").addFilter(MaskSignedLinks())


class GZipDoor(GZipMiddleware):
    """Solo comprime la puerta: otras respuestas llevan secretos, y comprimirlos junto a texto que manda el cliente los filtra (BREACH)."""

    async def __call__(self, scope, receive, send):
        door = scope["type"] == "http" and scope["path"].endswith(("/door", "/check-ins"))
        await (super().__call__ if door else self.app)(scope, receive, send)


app = FastAPI(title="Event, AI Visual Rendering & CRM API", version="5.0.0")
# La web va por el proxy de Next (mismo origen); CORS queda acotado para clientes de desarrollo (security-review 12/11/2026)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   allow_headers=["Content-Type", "Authorization", "X-CSRF-Token", "X-Client-Type"])
app.add_middleware(GZipDoor, minimum_size=1000, compresslevel=6)


@app.exception_handler(RequestValidationError)
async def validation_without_input(request: Request, exc: RequestValidationError) -> JSONResponse:
    """PLAN_FASE3 §10 Sprint 9: un 422 no repite lo que se mandó (secretos de Meta, contraseñas); solo dónde y por qué."""
    errors = [{k: v for k, v in e.items() if k != "input"} for e in exc.errors()]
    return JSONResponse(jsonable_encoder({"detail": errors}), status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)


@app.exception_handler(PoolTimeout)
async def no_free_connection(request: Request, exc: PoolTimeout) -> JSONResponse:
    logging.getLogger("salon.db").error("sin conexiones libres a la base (DB_POOL_SIZE)")
    return JSONResponse({"detail": {"code": "BUSY", "message": "El sistema está muy ocupado. Inténtalo de nuevo en unos segundos."}},
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE, headers={"Retry-After": "2"})


for r in (auth.router, auth.me_router, platform.router, ai_admin.router, ai_admin.internal, users.router, users.workers, leads.router, catalog.router, locations.router, photos.router, renders.router, renders.quotation_router, business_rules.router, quotations.router, dashboard.router, future.router,
          calendar.router, whatsapp.router, whatsapp.internal, whatsapp.platform, bot_tools.internal, public.router,
          whatsapp_portal.router, whatsapp_portal.internal, whatsapp_portal.host_router, events.router, guest_tools.internal,
          closure.router, layout.router, door.router, survey_tools.internal, company_config.router, company_config.public):
    app.include_router(r)


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}


def _to_openapi_303(node):
    """Pydantic v2 emite JSON Schema de OpenAPI 3.1; se baja a 3.0.3 (anyOf+null → nullable)."""
    if isinstance(node, list):
        return [_to_openapi_303(n) for n in node]
    if not isinstance(node, dict):
        return node
    node = {k: _to_openapi_303(v) for k, v in node.items()}
    if node.pop("contentMediaType", None):  # archivo subido (multipart): en 3.0.3 es string/binary
        node["format"] = "binary"
    node.pop("propertyNames", None)  # llaves con enum (stage_labels): JSON Schema 2020 que 3.0.3 no tiene; Pydantic igual las valida
    any_of = node.get("anyOf")
    if any_of and {"type": "null"} in any_of:
        rest = [s for s in any_of if s != {"type": "null"}]
        node.pop("anyOf")
        if len(rest) == 1 and "$ref" not in rest[0]:
            node = {**rest[0], **node}
        else:
            node["allOf" if len(rest) == 1 else "anyOf"] = rest
        node["nullable"] = True
    return node


def custom_openapi():
    if not app.openapi_schema:
        schema = get_openapi(title=app.title, version=app.version, openapi_version="3.0.3", routes=app.routes)
        app.openapi_schema = _to_openapi_303(schema)
    return app.openapi_schema


app.openapi = custom_openapi
