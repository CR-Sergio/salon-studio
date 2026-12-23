"""Cotización en PDF · SRS §6 Fase 1 · Operativo §2.2.

El HTML se prueba en cualquier equipo. La conversión a PDF necesita Pango (imagen Docker): donde no está,
el endpoint debe responder 503 con un mensaje claro. Para probar el PDF real:
    docker compose run --rm -v ./services/core-api:/app -e TEST_DATABASE_URL=postgresql+psycopg://salon:salon@db:5432/salon_test \
        core-api sh -c "pip install -q -r requirements-dev.txt && pytest tests/test_pdf.py"
"""
import pytest

from app.pdf import quotation_html
from tests.test_quotations import Q, _add, setup  # noqa: F401  (fixture)


def _weasyprint_ok() -> bool:
    try:
        from weasyprint import HTML

        HTML(string="<p>x</p>").write_pdf()
        return True
    except OSError:
        return False


def test_html_de_la_cotizacion(client, setup):  # noqa: F811
    h, items = setup["h"], setup["items"]
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    _add(client, h, qid, items["REN"], "1")
    _add(client, h, qid, items["BAN"], "220")
    from app.schemas import QuotationOut

    q = QuotationOut(**client.get(f"{Q}/{qid}", headers=h).json())
    html = quotation_html(q, "Salón <Studio>", "Camila & Andrés", "BODA", "Salón Gran Imperial",
                          [{"min_days_before": 0, "refund_percentage": 0}, {"min_days_before": 91, "refund_percentage": 80}])
    assert "Cotización COT-0001" in html and "Salón &lt;Studio&gt;" in html and "Camila &amp; Andrés" in html  # escapado
    assert "Renta exclusiva" in html and "Menú Gala 4 tiempos" in html and "220 pax" in html
    assert "$263,000.00 MXN" in html  # suma de conceptos
    assert "Descuento por volumen</td><td class='n'>−$11,440.00 MXN" in html  # 8% de 143,000 (no hay bebidas)
    assert "Anticipo (30%)" in html and "desde 91 días antes: 80% de reembolso" in html


def test_endpoint_pdf(client, setup):  # noqa: F811
    h, items = setup["h"], setup["items"]
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    _add(client, h, qid, items["REN"], "1")
    r = client.get(f"{Q}/{qid}/pdf", headers=h)
    if _weasyprint_ok():
        assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
        assert r.content.startswith(b"%PDF") and 'filename="COT-0001.pdf"' in r.headers["content-disposition"]
    else:
        assert r.status_code == 503 and "motor de PDF" in r.json()["detail"]
    assert client.get(f"{Q}/{qid}/pdf").status_code == 401


def test_pdf_sin_modulo_de_ia_sale_sin_renders(client, setup, db, monkeypatch):  # noqa: F811
    """DEC 06/11/2026, degradación limpia: sin AMBIENTACION_IA no hay renders en el PDF, y apagarlo no los borra."""
    import uuid

    from sqlalchemy import select

    from app.models import AIRenderCache, Tenant, User
    from app.routers import quotations

    h = setup["h"]
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    tenant_id = db.scalar(select(User.tenant_id).limit(1))
    db.add(AIRenderCache(quotation_id=uuid.UUID(qid), selected_items_json={}, rendered_image_url="s3://salon-fotos/r/1.jpg",
                         tenant_id=tenant_id, cache_key="k", lighting_preset="WARM", status="DONE"))
    db.commit()
    seen = []
    monkeypatch.setattr(quotations, "to_pdf", lambda html: b"%PDF-falso")
    monkeypatch.setattr(quotations, "quotation_html", lambda *a, renders=(), **kw: seen.append(list(renders)) or "<p></p>")
    assert client.get(f"{Q}/{qid}/pdf", headers=h).status_code == 200
    db.get(Tenant, tenant_id).modules = []
    db.commit()
    assert client.get(f"{Q}/{qid}/pdf", headers=h).status_code == 200
    assert seen == [["https://internal.s3/get/r/1.jpg"], []]
    assert db.query(AIRenderCache).count() == 1  # el render sigue guardado


def test_html_con_renders_lleva_la_leyenda(client, setup):  # noqa: F811
    from app.schemas import QuotationOut

    h = setup["h"]
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    q = QuotationOut(**client.get(f"{Q}/{qid}", headers=h).json())
    html = quotation_html(q, "S", "C", None, None, [], renders=["https://x/a.jpg?firma=1&b=2"])
    assert 'src="https://x/a.jpg?firma=1&amp;b=2"' in html and "Representación ilustrativa generada con IA" in html
    assert "Ambientación propuesta" not in quotation_html(q, "S", "C", None, None, [])


def test_con_logo_y_sin_datos_de_contacto_el_pdf_dice_quien_cotiza(client, setup):  # noqa: F811
    from app.schemas import QuotationOut
    from app.tenant_settings import Brand
    from app.branding import DEFAULT_PALETTE

    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=setup["h"]).json()["id"]
    brand = Brand(name="Los Olivos", tagline=None, palette=DEFAULT_PALETTE, logo_url="/x", contact_phone=None, contact_email=None, website=None, proposal_note=None)
    html = quotation_html(QuotationOut(**client.get(f"{Q}/{qid}", headers=setup["h"]).json()), "Los Olivos", "C", None, None, [], brand=brand, logo=b"png")
    assert "<b>Los Olivos</b></p>" in html
