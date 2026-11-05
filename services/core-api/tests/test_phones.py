"""DEC: teléfono del lead en E.164 (+52 por defecto) y aviso de duplicados por (tenant, teléfono)."""
import pytest

from app.phones import to_e164
from tests.test_leads import NEW_LEAD


@pytest.mark.parametrize("raw", ["81 8249 1120", "(81) 8249-1120", "+52 81 8249 1120", "528182491120", "5218182491120", "+52 1 81 8249 1120"])
def test_formatos_de_mexico(raw):
    assert to_e164(raw) == "+528182491120"


def test_otros_paises_y_no_validos():
    assert to_e164("+1 415 555 2671") == "+14155552671"
    for bad in ("12345", "abc", "+52 81 82"):
        with pytest.raises(ValueError):
            to_e164(bad)


def test_api_guarda_en_e164_al_crear_y_editar(client, make_user):
    _, h = make_user()
    lead = client.post("/api/v1/crm/leads", json={**NEW_LEAD, "phone": "(81) 8249-1120"}, headers=h).json()
    assert lead["phone"] == "+528182491120"
    edited = client.patch(f"/api/v1/crm/leads/{lead['id']}", json={"phone": "55 1234 5678"}, headers=h).json()
    assert edited["phone"] == "+525512345678"
    assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "phone": "1234567"}, headers=h).status_code == 422
    assert client.patch(f"/api/v1/crm/leads/{lead['id']}", json={"phone": "1234567"}, headers=h).status_code == 422


def test_aviso_de_duplicados_solo_dentro_del_tenant(client, make_user):
    _, h_a = make_user()
    _, h_b = make_user()
    first = client.post("/api/v1/crm/leads", json={**NEW_LEAD, "phone": "81 8249 1120"}, headers=h_a).json()
    assert first["possible_duplicates"] == []

    # mismo número escrito distinto: se detecta igual y NO se bloquea
    second = client.post("/api/v1/crm/leads", json={**NEW_LEAD, "phone": "+52 1 81 8249 1120"}, headers=h_a)
    assert second.status_code == 201
    assert [d["id"] for d in second.json()["possible_duplicates"]] == [first["id"]]

    # otro tenant con el mismo número: no hay aviso ni se filtra información
    assert client.post("/api/v1/crm/leads", json={**NEW_LEAD, "phone": "8182491120"}, headers=h_b).json()["possible_duplicates"] == []

    # al editar un tercero hacia ese número, también avisa
    third = client.post("/api/v1/crm/leads", json={**NEW_LEAD, "phone": "5512345678"}, headers=h_a).json()
    edited = client.patch(f"/api/v1/crm/leads/{third['id']}", json={"phone": "8182491120"}, headers=h_a).json()
    assert len(edited["possible_duplicates"]) == 2
