"""Issue 129: cerrar sesión en el portal con la cuenta de Gerencia no borra la lista del iPad que usa esa misma cuenta."""
from app.models import UserRole


def test_cerrar_sesion_en_el_portal_no_contesta_cuenta_revocada(client, make_user):
    _, admin = make_user(UserRole.ADMIN)
    assert client.post("/api/v1/auth/logout", headers=admin).status_code == 204
    r = client.get("/api/v1/events", headers=admin)
    assert (r.status_code, r.json()["detail"]) == (401, "No autenticado")
