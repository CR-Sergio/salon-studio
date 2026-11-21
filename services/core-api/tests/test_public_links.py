"""Enlaces públicos (B04, acceso del anfitrión y los futuros de RSVP) · solo salen de WEB_PUBLIC_URL (Sprint 10)."""
import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APPS = [ROOT / "app", ROOT.parent / "whatsapp-broker" / "app"]
HOSTS = ("://localhost", "://127.0.0.1", "://0.0.0.0", "://[::1]")


def _start(**env) -> subprocess.CompletedProcess:
    base = {k: v for k, v in os.environ.items() if k not in {"APP_ENV", "WEB_PUBLIC_URL", "WHATSAPP_SIMULATOR"}}
    return subprocess.run([sys.executable, "-c", "import app.config"], cwd=ROOT, env={**base, **env}, capture_output=True, text=True)


@pytest.mark.parametrize("url", [None, "http://localhost:3000", "https://127.0.0.1", "http://localhost:3011/"])
def test_produccion_no_arranca_sin_url_publica_real(url):
    r = _start(APP_ENV="production", **({"WEB_PUBLIC_URL": url} if url else {}))
    assert r.returncode != 0 and "WEB_PUBLIC_URL" in r.stderr


def test_produccion_arranca_con_url_publica_real():
    assert _start(APP_ENV="production", WEB_PUBLIC_URL="https://app.salon-studio.example").returncode == 0


def _env_default(node: ast.Constant, parents: dict) -> bool:
    """`os.environ.get("X", "<default>")`: el valor por defecto de una variable del entorno sí puede ser local."""
    call = parents.get(node)
    return (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "get"
            and ast.unparse(call.func.value) == "os.environ" and node in call.args[1:])


def test_ningun_host_escrito_a_mano_en_el_codigo():
    """Un enlace que se arma con un host fijo apunta a localhost en producción: el host sale de una variable del entorno."""
    found = []
    for path in [p for d in APPS for p in d.rglob("*.py")]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
        for node in ast.walk(tree):
            if (isinstance(node, ast.Constant) and isinstance(node.value, str) and any(h in node.value for h in HOSTS)
                    and not _env_default(node, parents)):
                found.append(f"{path.relative_to(ROOT.parent)}:{node.lineno}: {node.value!r}")
    assert found == [], "Usa WEB_PUBLIC_URL (app/config.py) u otra variable del entorno:\n" + "\n".join(found)
