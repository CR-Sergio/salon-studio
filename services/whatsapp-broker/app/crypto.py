"""Credenciales de los canales: cifradas con Fernet por el core-api (P-39); aquí solo se descifran en memoria."""
import json

from cryptography.fernet import Fernet

from app.config import AI_CREDENTIALS_KEY


def decrypt(token: str | None) -> dict:
    if not token:
        return {}
    if not AI_CREDENTIALS_KEY:
        raise RuntimeError("Falta AI_CREDENTIALS_KEY")
    return json.loads(Fernet(AI_CREDENTIALS_KEY.encode()).decrypt(token.encode()))
