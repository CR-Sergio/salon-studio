"""Almacenamiento de imágenes en S3 (Plan Fase 2, P-24): privado, solo URLs firmadas con vencimiento.

En la base se guarda `s3://<bucket>/<llave>`; nunca una URL pública. Las URLs firmadas se generan para quien las va a usar,
porque la firma incluye el host:
- "internal": core-api (subir la foto, leer para el PDF) → S3_ENDPOINT.
- "pipeline": ai-pipeline o el worker de RunPod → S3_PIPELINE_ENDPOINT (con RunPod debe ser alcanzable desde internet: R2/S3).
- "public": el navegador → S3_PUBLIC_ENDPOINT.
El bucket lo crea el almacenamiento al arrancar (docker-compose) o el operador en producción.
Las pruebas reemplazan `put`, `presign` y `delete` (tests/conftest.py).
"""
import os
from functools import lru_cache

S3_ENDPOINT = os.environ.get("S3_ENDPOINT", "http://127.0.0.1:8333")
S3_PIPELINE_ENDPOINT = os.environ.get("S3_PIPELINE_ENDPOINT", S3_ENDPOINT)
S3_PUBLIC_ENDPOINT = os.environ.get("S3_PUBLIC_ENDPOINT", S3_ENDPOINT)
S3_BUCKET = os.environ.get("S3_BUCKET", "salon-fotos")
URL_TTL_SECONDS = 6 * 3600  # igual que la vida de un trabajo en la cola (app/ai.py)
VIEW_TTL_SECONDS = 15 * 60

ENDPOINTS = {"internal": S3_ENDPOINT, "pipeline": S3_PIPELINE_ENDPOINT, "public": S3_PUBLIC_ENDPOINT}


@lru_cache
def _client(endpoint: str, read_timeout: int = 30, attempts: int = 3):
    import boto3
    from botocore.config import Config

    return boto3.client("s3", endpoint_url=endpoint, region_name=os.environ.get("S3_REGION", "us-east-1"),
                        aws_access_key_id=os.environ.get("S3_ACCESS_KEY"), aws_secret_access_key=os.environ.get("S3_SECRET_KEY"),
                        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}, connect_timeout=3,
                                      read_timeout=read_timeout, retries={"total_max_attempts": attempts}))


def uri(key: str) -> str:
    return f"s3://{S3_BUCKET}/{key}"


def key_of(value: str) -> str:
    return value.removeprefix(f"s3://{S3_BUCKET}/")


def put(key: str, data: bytes, content_type: str) -> None:
    # El pase se sube con la fila del invitado bloqueada y el broker solo espera 15 s la respuesta (Q25)
    limits = (4, 2) if key.startswith("passes/") else ()
    _client(S3_ENDPOINT, *limits).put_object(Bucket=S3_BUCKET, Key=key, Body=data, ContentType=content_type)


def presign(key: str, audience: str = "public", method: str = "get", expires: int = VIEW_TTL_SECONDS) -> str:
    op = {"get": "get_object", "put": "put_object"}[method]
    return _client(ENDPOINTS[audience]).generate_presigned_url(op, Params={"Bucket": S3_BUCKET, "Key": key}, ExpiresIn=expires)


def delete(keys: list[str]) -> None:
    if keys:
        _client(S3_ENDPOINT).delete_objects(Bucket=S3_BUCKET, Delete={"Objects": [{"Key": k} for k in keys], "Quiet": True})
