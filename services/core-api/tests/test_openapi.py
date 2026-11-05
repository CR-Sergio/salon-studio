"""SRS §5: OpenAPI 3.0.3, título, versión y los 4 endpoints obligatorios."""
from openapi_spec_validator import validate


def test_info_del_srs(client):
    spec = client.get("/openapi.json").json()
    assert spec["openapi"] == "3.0.3"
    assert spec["info"] == {"title": "Event, AI Visual Rendering & CRM API", "version": "5.0.0"}
    validate(spec)  # válido como OpenAPI 3.0


def test_endpoints_obligatorios_con_su_summary(client):
    paths = client.get("/openapi.json").json()["paths"]
    expected = {
        "/api/v1/locations/{id}/photos": "Sube foto del área del salón y genera mapas de profundidad (Depth-Map)",
        "/api/v1/ai/render-decoration": "Genera render fotorrealista de ambientación combinando foto del salón e insumos decorativos",
        "/api/v1/crm/leads": "Captura nuevo lead vinculando preferencias de ambientación y presupuesto",
        "/api/v1/webhooks/whatsapp": "Receptor unificado WhatsApp (Muestra renders a leads + soporte RSVP invitados)",
    }
    for path, summary in expected.items():
        assert paths[path]["post"]["summary"] == summary
    assert all(p.startswith("/api/v1/") for p in paths)


def test_render_decoration_request_body(client):
    spec = client.get("/openapi.json").json()
    ref = spec["paths"]["/api/v1/ai/render-decoration"]["post"]["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    schema = spec["components"]["schemas"][ref.rsplit("/", 1)[1]]
    props = schema["properties"]
    assert props["location_photo_id"] == {"type": "string", "format": "uuid", "title": "Location Photo Id"}
    assert props["selected_decoration_ids"]["type"] == "array" and props["selected_decoration_ids"]["items"] == {"type": "string"}
    enum_ref = props["lighting_preset"]["$ref"].rsplit("/", 1)[1]
    assert spec["components"]["schemas"][enum_ref]["enum"] == ["WARM", "AMBER", "RGB_PARTY", "NATURAL_DAY"]


def test_endpoints_de_fases_futuras_responden_501(client, make_user):
    _, h = make_user()
    body = {"location_photo_id": "00000000-0000-0000-0000-000000000000", "selected_decoration_ids": [], "lighting_preset": "WARM"}
    assert client.post("/api/v1/ai/render-decoration", json=body, headers=h).status_code == 501
    assert client.post("/api/v1/locations/00000000-0000-0000-0000-000000000000/photos", headers=h).status_code == 501
    assert client.post("/api/v1/webhooks/whatsapp").status_code == 501
