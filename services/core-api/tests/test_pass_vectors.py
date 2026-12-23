"""El escáner (apps/mobile/src/door/pass.ts) valida sin red con las mismas reglas que `passes.validate_at_door` (P-41).

`pass-vectors.json` es el contrato: aquí se comprueba contra Python y en `door.test.mts` contra TypeScript. Para regenerarlo:
`WRITE_PASS_VECTORS=1 services/core-api/.venv/bin/python -m pytest services/core-api/tests/test_pass_vectors.py`."""
import json
import os
import uuid
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app import passes

FILE = Path(__file__).resolve().parents[3] / "apps/mobile/src/door/pass-vectors.json"
EVENT, OTHER_EVENT = uuid.UUID("0b9f7d1e-5a53-4d0c-9a55-0c2f3d6f8a11"), uuid.UUID("7e0f4c55-2a0b-4f4e-8a8f-51f6f8c0a9d2")
GUEST, UNCONFIRMED = uuid.UUID("f3b1c7a2-0d7e-4b8c-a1f9-5e6d7c8b9a00"), uuid.UUID("11111111-2222-4333-8444-555555555555")


def build() -> dict:
    key, forger = Ed25519PrivateKey.from_private_bytes(bytes(range(32))), Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33)))
    good = passes.sign(key, EVENT, GUEST)
    head, event, guest, signature = good.split(".")
    tokens = {
        "good": good, "other_event": passes.sign(key, OTHER_EVENT, GUEST), "unconfirmed": passes.sign(key, EVENT, UNCONFIRMED), "forged": passes.sign(forger, EVENT, GUEST),
        "swapped_guest": ".".join([head, event, passes.sign(key, EVENT, UNCONFIRMED).split(".")[2], signature]),
        "url": "https://example.com/pase", "empty": "", "short_signature": good[:-10], "extra_part": good + ".x", "version": good.replace("v1", "v2", 1),
    }
    confirmed = {passes.qr_hash(good): {"guest_id": str(GUEST), "party_size": 2}}

    def outcome(token: str) -> str:
        try:
            return passes.validate_at_door(passes.public_b64(key), token, EVENT, confirmed)["guest_id"]
        except passes.InvalidPass as e:
            return e.reason

    return {"public_key": passes.public_b64(key), "event_id": str(EVENT), "guest_id": str(GUEST), "qr_code_hash": passes.qr_hash(good),
            "cases": [{"name": n, "token": t, "expected": outcome(t)} for n, t in tokens.items()]}


def test_los_vectores_del_escaner_salen_de_passes():
    if os.environ.get("WRITE_PASS_VECTORS"):
        FILE.write_text(json.dumps(build(), indent=2) + "\n", encoding="utf-8")
    vectors = json.loads(FILE.read_text(encoding="utf-8"))
    assert vectors == build()
    assert {c["expected"] for c in vectors["cases"]} == {str(GUEST), "FORMAT", "SIGNATURE", "OTHER_EVENT", "NOT_CONFIRMED"}
