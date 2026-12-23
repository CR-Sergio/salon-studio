"""Cotización en PDF · SRS §6 Fase 1 ("cotizador PDF") · Operativo §2.2 ("versión PDF profesional") · DEC: WeasyPrint.

El HTML se arma aquí (función pura, con todo el texto escapado) y WeasyPrint lo convierte.
WeasyPrint necesita Pango (lo trae la imagen Docker de la API); sin él, el endpoint responde 503.
Renders de ambientación IA: solo si el tenant tiene AMBIENTACION_IA (DEC 06/11/2026, degradación limpia), con la leyenda
"Representación ilustrativa generada con IA" (DEC).
"""
from base64 import b64encode
from datetime import date
from decimal import Decimal
from html import escape

from app.branding import DEFAULT_PALETTE

SECTIONS = [
    ("Renta del recinto", {"RENTA_RECINTO"}),
    ("Banquete y bebidas", {"BANQUETE", "BEBIDAS"}),
    ("Mobiliario y decoración", {"MANTELERIA_TEXTILES", "SILLERIA_MOBILIARIO", "VAJILLA_CRISTALERIA", "DISENO_FLORAL",
                                 "ILUMINACION", "PISTA_ESCENARIO", "ENTRADA_RECEPCION", "EXTERIORES"}),
    ("Logística y personal", {"LOGISTICA_PERSONAL"}),
]
UNIT = {"POR_EVENTO": "evento", "POR_PERSONA": "pax", "POR_PIEZA": "pzas", "POR_SERVICIO": "servicio", "POR_HORA": "h", "POR_MESA": "mesas"}
PAYMENT = {"DEPOSIT": "Anticipo", "SECOND": "2.º pago", "FINAL": "Liquidación"}
EVENT_TYPE = {"BODA": "Boda", "XV_ANOS": "XV Años", "CORPORATIVO": "Corporativo", "ANIVERSARIO": "Aniversario", "OTRO": "Otro"}


def mxn(value) -> str:
    return f"${Decimal(str(value)):,.2f} MXN"


def fmt_date(value) -> str:
    return date.fromisoformat(str(value)[:10]).strftime("%d/%m/%Y") if value else "Por definir"


def quotation_html(q, tenant_name: str, client: str, event_type: str | None, location: str | None, cancellation: list[dict],
                   renders: list[str] = (), brand=None, logo: bytes | None = None) -> str:
    """`q` es un QuotationOut (con items y breakdown). `event_type`: el nombre que usa la empresa.
    `renders`: URLs firmadas de las imágenes (vacío sin el módulo de IA). `brand`: tenant_settings.Brand; None = Salón Studio."""
    colors = brand.palette if brand else DEFAULT_PALETTE
    contact = " · ".join(filter(None, [brand.contact_phone, brand.contact_email, brand.website])) if brand else ""
    mark = (f'<img class="logo" src="data:image/png;base64,{b64encode(logo).decode()}">' if logo
            else f'<div class="brand">{escape(tenant_name)}</div>')
    b = q.breakdown
    rows = []
    for title, cats in SECTIONS:
        items = [i for i in q.items if i.category.value in cats]
        if not items:
            continue
        rows.append(f'<tr class="sec"><td colspan="4">{escape(title)}</td></tr>')
        rows += [
            f"<tr><td>{escape(i.item_name)}</td><td class='n'>{Decimal(i.quantity).normalize():f} {UNIT[i.charge_unit.value]}</td>"
            f"<td class='n'>{mxn(i.unit_price)}</td><td class='n'>{mxn(i.line_total)}</td></tr>"
            for i in items
        ]
    discount = ""
    if Decimal(str(b["discount_amount"])) > 0:
        label = "Descuento por volumen" if b["discount_source"] == "VOLUME" else f"Cupón {escape(q.coupon_code or '')}"
        discount = f"<tr><td>{label}</td><td class='n'>−{mxn(b['discount_amount'])}</td></tr>"
    surcharge = (f"<tr><td>Recargo por fecha festiva ({escape(str(b['holiday_surcharge'].get('name') or ''))})</td>"
                 f"<td class='n'>+{mxn(b['holiday_surcharge']['amount'])}</td></tr>") if b["holiday_surcharge"]["applies"] else ""
    payments = "".join(
        f"<tr><td>{PAYMENT[p['kind']]} ({Decimal(str(p['percentage'])).normalize():f}%)</td>"
        f"<td>{'Al aceptar la propuesta' if p['kind'] == 'DEPOSIT' else fmt_date(p['due_date'])}{(' (' + (p.get('due_label') or 'vence al aceptar la propuesta').lower() + ')') if p.get('due_adjusted') else ''}</td>"
        f"<td class='n'>{mxn(p['amount'])}</td></tr>"
        for p in b["payments"]
    )
    tiers = sorted(cancellation, key=lambda t: t["min_days_before"], reverse=True)
    policy = "; ".join(f"desde {t['min_days_before']} días antes: {Decimal(str(t['refund_percentage'])).normalize():f}% de reembolso" for t in tiers)
    tol = b["tolerance"]
    ambience = ('<h2>Ambientación propuesta</h2>' + "".join(f'<img class="render" src="{escape(u)}">' for u in renders)
                + '<p class="note">Representación ilustrativa generada con IA.</p>') if renders else ""

    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>Cotización {escape(q.quote_number)}</title>
<style>
@page {{ size: Letter; margin: 18mm 16mm; @bottom-right {{ content: "Página " counter(page) " de " counter(pages); font-size: 8pt; color: #44474C; }} }}
body {{ font-family: "DejaVu Sans", sans-serif; font-size: 9.5pt; color: #1A1C1B; }}
header {{ background: {colors["dark"]}; color: #fff; padding: 14px 18px; border-radius: 8px; }}
header .brand {{ font-family: "DejaVu Serif", serif; font-size: 16pt; letter-spacing: .5px; }}
header .sub {{ color: {colors["soft"]}; font-size: 8pt; letter-spacing: 2px; }}
header .logo {{ max-height: 44px; max-width: 200px; background: #fff; padding: 4px 8px; border-radius: 6px; margin-bottom: 6px; }}
h1 {{ font-family: "DejaVu Serif", serif; font-size: 18pt; margin: 16px 0 4px; }}
.meta td {{ padding: 2px 12px 2px 0; }} .meta .k {{ color: #44474C; }}
table {{ width: 100%; border-collapse: collapse; }}
.items th {{ text-align: left; font-size: 8pt; color: #44474C; border-bottom: 1px solid #C5C6CC; padding: 6px 4px; }}
.items td {{ padding: 5px 4px; border-bottom: 1px solid #E8E8E5; }}
.sec td {{ color: {colors["primary"]}; font-weight: bold; font-size: 8pt; text-transform: uppercase; padding-top: 10px; }}
.n {{ text-align: right; white-space: nowrap; }}
.summary {{ width: 55%; margin-left: 45%; margin-top: 10px; }} .summary td {{ padding: 3px 4px; }}
.total td {{ border-top: 2px solid {colors["dark"]}; font-size: 12pt; font-weight: bold; color: {colors["primary"]}; padding-top: 6px; }}
h2 {{ font-size: 11pt; margin: 18px 0 6px; }}
.note {{ color: #44474C; font-size: 8.5pt; }} .own {{ white-space: pre-line; overflow-wrap: anywhere; }}
.render {{ width: 100%; border-radius: 6px; margin: 4px 0; }}
</style></head><body>
<header>{mark}<div class="sub">PROPUESTA DE EVENTO</div></header>
<h1>Cotización {escape(q.quote_number)}</h1>
<table class="meta">
<tr><td class="k">Cliente</td><td>{escape(client)}</td><td class="k">Tipo</td><td>{escape(EVENT_TYPE.get(event_type or '', event_type or 'Por definir'))}</td></tr>
<tr><td class="k">Fecha del evento</td><td>{fmt_date(q.event_date)}</td><td class="k">Invitados</td><td>{q.guest_count or 'Por definir'}</td></tr>
<tr><td class="k">Recinto</td><td>{escape(location or 'Por definir')}</td><td class="k">Vigencia</td><td>hasta el {fmt_date(q.valid_until)}</td></tr>
</table>
<table class="items"><thead><tr><th>Concepto</th><th class="n">Cantidad</th><th class="n">P. unitario</th><th class="n">Importe</th></tr></thead>
<tbody>{''.join(rows) or '<tr><td colspan="4">Sin conceptos</td></tr>'}</tbody></table>
<table class="summary">
<tr><td>Suma de conceptos</td><td class="n">{mxn(b['subtotal'])}</td></tr>{discount}{surcharge}
<tr><td>Subtotal neto</td><td class="n">{mxn(b['tax']['base'])}</td></tr>
<tr><td>IVA ({Decimal(str(b['tax']['percentage'])).normalize():f}%)</td><td class="n">{mxn(b['tax']['amount'])}</td></tr>
<tr class="total"><td>Total</td><td class="n">{mxn(b['total'])}</td></tr>
</table>
{ambience}
<h2>Esquema de pagos</h2>
<table class="items"><tbody>{payments}</tbody></table>
<p class="note">El anticipo bloquea la fecha de forma definitiva. Tolerancia de aforo: +{Decimal(str(tol['percentage'])).normalize():f}%
({tol['guests']} invitados) sin costo; cada persona excedente: {mxn(tol['extra_guest_price'])}.</p>
<p class="note">Política de cancelación: {escape(policy)}.</p>
<p class="note">Precios en pesos mexicanos. Propuesta válida hasta el {fmt_date(q.valid_until)}.</p>
{f'<p class="note own">{escape(brand.proposal_note)}</p>' if brand and brand.proposal_note else ''}
{f'<p class="note">{" · ".join(filter(None, [f"<b>{escape(tenant_name)}</b>", escape(contact)]))}</p>' if contact or logo else ''}
</body></html>"""


def to_pdf(html: str) -> bytes:
    from weasyprint import HTML  # import tardío: en Windows sin GTK la API sigue funcionando

    return HTML(string=html).write_pdf()
