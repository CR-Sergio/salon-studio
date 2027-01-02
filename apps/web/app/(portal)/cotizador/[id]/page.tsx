"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { usePortal } from "@/components/PortalContext";
import {
  api, CATEGORY_LABEL, download, EVENT_TYPE_LABEL, leadName, PAYMENT_KIND_LABEL, QUOTATION_STATUS_LABEL,
  type CatalogCategory, type CatalogItem, type ChargeUnit, type Lead, type InstallmentKind, type Quotation, type QuotationItem,
} from "@/lib/api";

type Send = (path: string, method: string, body?: object) => Promise<boolean>;

// Siguiente paso del flujo comercial · Operativo §2.2-§2.3 · DEC "Diseño del Sprint 4"
function NextStep({ q, send }: { q: Quotation; send: Send }) {
  const btn = "mt-3 flex h-12 w-full items-center justify-center gap-2 rounded-control font-semibold";
  const hold = !q.event_id && ["DRAFT", "SENT", "ACCEPTED"].includes(q.status) && (
    q.hold_expires_at ? (
      <p className="mt-3 flex items-center gap-2 rounded-control bg-gold-soft/40 p-3 font-semibold text-gold-ink">
        <span className="material-symbols-outlined" aria-hidden>event_available</span>Fecha apartada hasta el {dateTime(q.hold_expires_at)}
      </p>
    ) : q.date_confirmed_elsewhere ? (
      <p role="alert" className="mt-3 rounded-control bg-surface-low p-3">La fecha ya está confirmada para este cliente con otra cotización.</p>
    ) : q.date_held_by_other ? (
      <p role="alert" className="mt-3 rounded-control bg-error-bg p-3 text-error">La fecha está apartada para otro prospecto.</p>
    ) : (
      <button type="button" onClick={() => send("/hold", "POST")} className={`${btn} border border-gold text-gold hover:bg-gold-soft/30`}>
        <span className="material-symbols-outlined" aria-hidden>lock_clock</span>Apartar fecha sin anticipo
      </button>
    )
  );
  if (q.event_id && q.event_status !== "CONFIRMED") {
    const cancelled = q.event_status === "CANCELLED";
    return (
      <p className={`mt-4 flex items-center gap-2 rounded-control p-3 font-semibold ${cancelled ? "bg-error-bg text-error" : "bg-success-bg text-success"}`}>
        <span className="material-symbols-outlined" aria-hidden>{cancelled ? "event_busy" : "lock"}</span>
        <Link href={`/eventos/${q.event_id}/cierre`} className="hover:underline">{cancelled ? "Evento cancelado: la fecha quedó libre" : "Evento cerrado"}</Link>
      </p>
    );
  }
  if (q.event_id) {
    return (
      <p className="mt-4 flex items-center gap-2 rounded-control bg-success-bg p-3 font-semibold text-success">
        <span className="material-symbols-outlined" aria-hidden>verified</span>Evento confirmado: la fecha quedó bloqueada
      </p>
    );
  }
  return (
    <>
      {q.status === "SENT" && !q.date_confirmed_elsewhere && (
        <button type="button" onClick={() => send("/accept", "POST")} className={`${btn} bg-gold text-white hover:bg-gold-ink`}>
          <span className="material-symbols-outlined" aria-hidden>handshake</span>Registrar aceptación del cliente
        </button>
      )}
      {q.status === "ACCEPTED" && !q.date_confirmed_elsewhere && <p className="mt-3 rounded-control bg-surface-low p-3">Aceptada. Registra el anticipo en «Esquema de pagos» para bloquear la fecha.</p>}
      {q.status === "EXPIRED" && <p role="alert" className="mt-3 rounded-control bg-error-bg p-3 text-error">La propuesta venció. Crea una nueva desde la ficha del lead.</p>}
      {hold}
    </>
  );
}

// Pagos registrados y alta de pago (P-16: lo registra el ejecutivo). Con el evento cancelado solo queda el reembolso (P-42, Q38)
function Payments({ q, send, paying }: { q: Quotation; send: Send; paying: boolean }) {
  const balance = Number(q.total) - Number(q.paid_total);
  // siguiente parcialidad pendiente según el esquema
  let cumulative = 0;
  const nextKind = (q.breakdown.payments.find((p) => (cumulative += Number(p.amount)) > Number(q.paid_total) + 0.004)?.kind ?? "FINAL") as InstallmentKind;
  const cancelled = q.event_status === "CANCELLED";
  const toRefund = Number(q.refund_amount ?? 0) - Number(q.refunded_total);
  const nextAmount = (cancelled ? toRefund : Math.min(cumulative - Number(q.paid_total), balance)).toFixed(2);
  const [kind, setKind] = useState<InstallmentKind>(nextKind);
  const [amount, setAmount] = useState(nextAmount);
  useEffect(() => { setKind(nextKind); setAmount(nextAmount); }, [nextKind, nextAmount]);

  return (
    <div className="mt-5 border-t border-outline/60 pt-4">
      <p className="flex justify-between font-semibold"><span>Pagado</span><span>{cents(q.paid_total)}</span></p>
      {cancelled ? (
        <>
          <p className="flex justify-between text-on-surface-variant"><span>Reembolso por la cancelación</span><span>{cents(q.refund_amount)}</span></p>
          <p className="flex justify-between text-on-surface-variant"><span>Por reembolsar</span><span>{cents(toRefund)}</span></p>
        </>
      ) : (
        <p className="flex justify-between text-on-surface-variant"><span>Saldo</span><span>{cents(balance)}</span></p>
      )}
      <ul className="mt-3 space-y-1">
        {q.payments.map((p) => (
          <li key={p.id} className="flex justify-between text-label">
            <span>{shortDate(p.paid_at)} · {PAYMENT_KIND_LABEL[p.kind]}{p.notes ? ` · ${p.notes}` : ""}</span><span className="font-semibold">{p.kind === "REFUND" ? "−" : ""}{cents(p.amount)}</span>
          </li>
        ))}
      </ul>
      {(cancelled ? toRefund > 0 : q.status === "ACCEPTED" && balance > 0 && !q.date_confirmed_elsewhere) && (
        <form
          className="mt-4 space-y-2 rounded-card bg-surface-low p-3"
          aria-label={cancelled ? "Registrar reembolso" : "Registrar pago"}
          onSubmit={async (e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            await send("/payments", "POST", { kind: cancelled ? "REFUND" : kind, amount, paid_at: String(f.get("paid_at")) || null, notes: String(f.get("notes")).trim() || null });
          }}
        >
          <p className="font-semibold">{cancelled ? "Registrar reembolso" : q.event_id ? "Registrar pago" : "Registrar anticipo"}</p>
          <div className="grid grid-cols-2 gap-2">
            {!cancelled && (
              <label className="space-y-1"><span className="text-label text-on-surface-variant">Tipo</span>
                <select value={kind} onChange={(e) => setKind(e.target.value as InstallmentKind)} className={inputCls}>
                  {Object.entries(PAYMENT_KIND_LABEL).filter(([k]) => k !== "REFUND").map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select></label>
            )}
            <label className="space-y-1"><span className="text-label text-on-surface-variant">Monto (MXN)</span>
              <input type="number" min={0.01} step="0.01" required value={amount} onChange={(e) => setAmount(e.target.value)} className={inputCls} /></label>
            <label className="space-y-1"><span className="text-label text-on-surface-variant">{cancelled ? "Fecha del reembolso" : "Fecha de pago"}</span>
              <input name="paid_at" type="date" defaultValue={localToday()} className={inputCls} /></label>
            <label className="space-y-1"><span className="text-label text-on-surface-variant">Nota</span>
              <input name="notes" maxLength={500} placeholder="Transferencia, efectivo…" className={inputCls} /></label>
          </div>
          <button disabled={paying} className="h-10 w-full rounded-control bg-gold font-semibold text-white hover:bg-gold-ink disabled:cursor-not-allowed disabled:opacity-50">Registrar</button>
        </form>
      )}
    </div>
  );
}
import { cents, dateTime, localToday, shortDate } from "@/lib/format";

// Mockup A06 · Cotizador · SRS §4 QUOTATIONS · Operativo §2.2 · DEC QUOTATION_ITEMS, P-11, P-13, P-21
const SECTIONS: { title: string; categories: CatalogCategory[] }[] = [
  { title: "Renta del recinto", categories: ["RENTA_RECINTO"] },
  { title: "Banquete y bebidas", categories: ["BANQUETE", "BEBIDAS"] },
  {
    title: "Mobiliario y decoración (catálogo)",
    categories: ["MANTELERIA_TEXTILES", "SILLERIA_MOBILIARIO", "VAJILLA_CRISTALERIA", "DISENO_FLORAL", "ILUMINACION", "PISTA_ESCENARIO", "ENTRADA_RECEPCION", "EXTERIORES"],
  },
  { title: "Logística y personal", categories: ["LOGISTICA_PERSONAL"] },
];
const UNIT_SHORT: Record<ChargeUnit, string> = {
  POR_EVENTO: "evento", POR_PERSONA: "pax", POR_PIEZA: "pzas", POR_SERVICIO: "servicio", POR_HORA: "h", POR_MESA: "mesas",
};
const PAYMENT_LABEL = { DEPOSIT: "Anticipo", SECOND: "2.º pago", FINAL: "Liquidación" } as const;

// P-21: sugerencia de cantidad según la unidad (1 mesa por cada 10 invitados, como A06/A09); el ejecutivo la cambia
const suggestedQty = (unit: ChargeUnit, guests: number | null) =>
  unit === "POR_PERSONA" || unit === "POR_PIEZA" ? guests || 1 : unit === "POR_MESA" ? Math.max(1, Math.ceil((guests || 0) / 10)) : 1;

export default function QuotationPage() {
  const { id } = useParams<{ id: string }>();
  const { locations, hasModule } = usePortal();
  const [q, setQ] = useState<Quotation | null>(null);
  const [lead, setLead] = useState<Lead | null>(null);
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const inFlight = useRef(new Set<string>());
  const [paying, setPaying] = useState(false);
  const edits = useRef<Promise<boolean>>(Promise.resolve(true));
  const [rejected, setRejected] = useState(0);

  const load = useCallback(() => {
    api<Quotation>(`/quotations/${id}`)
      .then((data) => {
        setQ(data);
        api<Lead>(`/crm/leads/${data.lead_id}`).then(setLead).catch(() => {});
      })
      .catch((e) => setError(e.message));
  }, [id]);
  useEffect(() => {
    load();
    api<CatalogItem[]>("/catalog/items?available_in_quoter=true").then(setCatalog).catch(() => {});
  }, [load]);

  if (error) return <main className="p-4 md:p-8"><p role="alert" className="rounded-card bg-error-bg p-4 text-error">{error}</p></main>;
  if (!q) return <main className="p-4 md:p-8 text-on-surface-variant">Cargando cotización…</main>;

  const editable = q.status === "DRAFT";
  const b = q.breakdown;

  function edit(body: object, path = "") {
    const all = Promise.all([edits.current, send(path, "PATCH", body)]).then((oks) => oks.every(Boolean));
    edits.current = all;
    all.then((ok) => {
      if (edits.current === all) edits.current = Promise.resolve(true);
      if (!ok) setRejected((n) => n + 1); // el campo vuelve al valor guardado
    });
  }

  // La propuesta congela lo guardado: si la edición que va en camino se rechaza, primero se corrige
  async function sendProposal() {
    if (await edits.current) await send("/send", "POST");
  }

  async function sendByWhatsApp() {
    if (inFlight.current.has("whatsapp")) return;
    inFlight.current.add("whatsapp");
    try {
      await api(`/whatsapp/quotations/${id}/send`, { method: "POST" });
      setNotice("Cotización enviada por WhatsApp.");
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "No se pudo enviar");
    } finally {
      inFlight.current.delete("whatsapp");
    }
  }

  async function send(path: string, method: string, body?: object) {
    // PATCH queda fuera: dos ediciones seguidas llevan datos distintos y ninguna se puede descartar
    const key = `${method} ${path}`;
    if (inFlight.current.has(key)) return false;
    if (method !== "PATCH") inFlight.current.add(key);
    if (path === "/payments") setPaying(true);
    setNotice("");
    try {
      setQ(await api<Quotation>(`/quotations/${id}${path}`, { method, body: body ? JSON.stringify(body) : undefined }));
      return true;
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "No se pudo guardar");
      if (path === "/payments") load(); // otro pudo registrar un pago: la pantalla se pone al día
      return false;
    } finally {
      inFlight.current.delete(key);
      if (path === "/payments") setPaying(false);
    }
  }

  const chip = (icon: string, label: string, value: React.ReactNode) => (
    <div className="flex min-w-0 items-center gap-2 rounded-control border border-outline bg-surface-low px-3 py-2">
      <span className="material-symbols-outlined text-lg text-on-surface-variant" aria-hidden>{icon}</span>
      <span className="text-on-surface-variant">{label}:</span>
      <span className="min-w-0 font-semibold [overflow-wrap:anywhere]">{value}</span>
    </div>
  );

  return (
    <main className="flex-1 overflow-y-auto bg-background px-4 pb-10 pt-6 md:px-8">
      {/* Encabezado */}
      <section className="rounded-card border border-outline bg-surface p-4 shadow-card md:p-6" aria-label="Datos de la cotización">
        <div className="flex flex-wrap items-start justify-between gap-6">
          <div className="min-w-0 space-y-3">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span className="rounded-full bg-gold-soft px-3 py-1 text-label uppercase tracking-wider text-gold-ink">{QUOTATION_STATUS_LABEL[q.status]}</span>
              <span className="text-on-surface-variant">Última actualización: {dateTime(q.updated_at)}</span>
            </div>
            <h1 className="font-display text-[32px] leading-10 md:text-[40px] md:leading-[48px] text-on-surface">Cotización {q.quote_number}</h1>
            <div className="flex flex-wrap gap-2">
              {chip("favorite", "Cliente", lead ? <Link href={`/crm/${lead.id}`} className="hover:text-gold hover:underline">{leadName(lead)}</Link> : "…")}
              {lead?.event_type && chip("celebration", "Tipo", EVENT_TYPE_LABEL[lead.event_type])}
            </div>
            <fieldset disabled={!editable} className="flex min-w-0 flex-wrap gap-3">
              <label className="flex items-center gap-2 rounded-control border border-outline bg-surface-low px-3 py-1">
                <span className="material-symbols-outlined text-lg text-on-surface-variant" aria-hidden>event</span>
                <span className="text-on-surface-variant">Fecha:</span>
                <input type="date" aria-label="Fecha del evento" defaultValue={q.event_date ?? ""} key={`d${q.event_date}-${rejected}`}
                  onBlur={(e) => e.target.value !== (q.event_date ?? "") && edit({ event_date: e.target.value || null })}
                  className="h-8 bg-transparent font-semibold focus:outline-none" />
              </label>
              <label className="flex items-center gap-2 rounded-control border border-outline bg-surface-low px-3 py-1">
                <span className="material-symbols-outlined text-lg text-on-surface-variant" aria-hidden>groups</span>
                <span className="text-on-surface-variant">Aforo:</span>
                <input type="number" min={0} aria-label="Invitados" defaultValue={q.guest_count ?? ""} key={`g${q.guest_count}-${rejected}`}
                  onBlur={(e) => e.target.value !== String(q.guest_count ?? "") && edit({ guest_count: e.target.value === "" ? null : Number(e.target.value) })}
                  className="h-8 w-20 bg-transparent font-semibold focus:outline-none" />
                <span className="text-on-surface-variant">invitados</span>
              </label>
              <label className="flex items-center gap-2 rounded-control border border-outline bg-surface-low px-3 py-1">
                <span className="material-symbols-outlined text-lg text-on-surface-variant" aria-hidden>apartment</span>
                <span className="text-on-surface-variant">Recinto:</span>
                <select aria-label="Recinto" value={q.location_id ?? ""} onChange={(e) => edit({ location_id: e.target.value || null })} className="h-8 bg-transparent font-semibold focus:outline-none">
                  <option value="">Sin definir</option>
                  {locations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
                </select>
              </label>
            </fieldset>
          </div>
          <div className="flex flex-wrap gap-3">
            {editable && <p className="flex items-center gap-1 self-center text-label text-on-surface-variant"><span className="material-symbols-outlined text-base" aria-hidden>save</span>Borrador: se guarda solo</p>}
            <button type="button" disabled={!q.items.length}
              onClick={() => download(`/quotations/${id}/pdf`, `${q.quote_number}.pdf`).catch((e) => setNotice(e.message))}
              className="flex h-12 items-center gap-2 rounded-control border border-outline px-4 font-semibold hover:bg-surface-low disabled:cursor-not-allowed disabled:opacity-50">
              <span className="material-symbols-outlined" aria-hidden>download</span>Descargar PDF
            </button>
            {(q.status === "SENT" || q.status === "ACCEPTED") && (!q.event_status || q.event_status === "CONFIRMED") && (
              <button type="button" title="Manda el PDF como documento con el enlace para aceptarla en línea"
                onClick={sendByWhatsApp}
                className="flex h-12 items-center gap-2 rounded-control bg-whatsapp px-4 font-semibold text-on-whatsapp hover:opacity-90">
                <span className="material-symbols-outlined" aria-hidden>send</span>Enviar por WhatsApp
              </button>
            )}
            {editable && hasModule("AMBIENTACION_IA") && (
              <Link href={`/ambientacion?cotizacion=${id}`} className="flex h-12 items-center gap-2 rounded-control border border-outline px-4 font-semibold hover:bg-surface-low">
                <span className="material-symbols-outlined" aria-hidden>auto_awesome</span>Ambientación IA
              </Link>
            )}
            {editable && (
              <button type="button" onClick={sendProposal} title="Congela los precios y fija la vigencia"
                className="flex h-12 items-center gap-2 rounded-control bg-gold px-5 font-semibold text-white hover:bg-gold-ink">
                <span className="material-symbols-outlined" aria-hidden>send</span>Enviar propuesta al cliente
              </button>
            )}
          </div>
        </div>
      </section>

      <div className="mt-6 grid grid-cols-12 gap-6">
        <div className="col-span-12 space-y-6 xl:col-span-8">
          {/* Desglose de conceptos */}
          <section className="overflow-hidden rounded-card border border-outline bg-surface shadow-card" aria-label="Desglose de conceptos">
            <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-b border-outline/60 bg-surface-low px-6 py-4">
              <h2 className="flex items-center gap-2 text-xl font-bold"><span className="material-symbols-outlined text-gold" aria-hidden>receipt_long</span>Desglose de conceptos</h2>
              <span className="text-on-surface-variant">Precios en pesos mexicanos (MXN)</span>
            </div>
            <div className="overflow-x-auto"><table className="w-full text-left">
              <thead className="bg-surface-low text-label uppercase tracking-wider text-on-surface-variant">
                <tr><th className="px-6 py-3">Concepto</th><th className="px-3 py-3">Cantidad</th><th className="whitespace-nowrap px-3 py-3 text-right">P. unitario</th><th className="px-6 py-3 text-right">Importe</th><th /></tr>
              </thead>
              {SECTIONS.map((s, si) => {
                const rows = q.items.filter((i) => s.categories.includes(i.category));
                if (!rows.length) return null;
                return (
                  <tbody key={s.title}>
                    <tr className="border-t border-outline/60 bg-background"><td colSpan={5} className="px-6 py-2 text-label uppercase tracking-wider text-gold">{si + 1}. {s.title}</td></tr>
                    {rows.map((i) => <ItemRow key={`${i.id}-${rejected}`} item={i} editable={editable} onQty={(v) => edit({ quantity: v }, `/items/${i.id}`)} onDelete={() => send(`/items/${i.id}`, "DELETE")} />)}
                  </tbody>
                );
              })}
              {q.items.length === 0 && <tbody><tr><td colSpan={5} className="px-6 py-8 text-center text-on-surface-variant">Agrega conceptos del catálogo para armar la propuesta.</td></tr></tbody>}
            </table></div>
            {editable && <AddItem catalog={catalog} guests={q.guest_count} onAdd={(catalog_item_id, quantity) => send("/items", "POST", { catalog_item_id, quantity })} />}
            <div className="flex justify-between gap-3 border-t border-outline/60 px-6 py-4 font-semibold">
              <span>Subtotal (suma de conceptos)</span><span className="whitespace-nowrap">{cents(q.subtotal)}</span>
            </div>
          </section>

          {/* Reglas aplicadas automáticamente */}
          <section className="rounded-card border border-outline bg-surface p-6 shadow-card" aria-label="Reglas aplicadas">
            <h2 className="flex items-center gap-2 text-xl font-bold"><span className="material-symbols-outlined text-gold" aria-hidden>tune</span>Reglas aplicadas automáticamente</h2>
            <p className="text-on-surface-variant">Calculadas con las <Link href="/reglas" className="text-gold hover:underline">reglas de negocio</Link> vigentes.</p>
            <ul className="mt-4 space-y-3">
              <Rule active={b.discount_source === "VOLUME"} icon="trending_down" title={`Descuento por volumen (${q.guest_count ?? 0} invitados)`}
                detail={Number(b.volume_discount.percentage) > 0 ? `−${Number(b.volume_discount.percentage)}% sobre ${cents(b.volume_discount.base)} = −${cents(b.volume_discount.amount)}` : "No alcanza ningún tramo"} />
              <Rule active={b.discount_source === "COUPON"} icon="loyalty" title={q.coupon_code ? `Cupón ${q.coupon_code}` : "Cupón"}
                detail={q.coupon_code ? `−${Number(b.coupon_discount.percentage)}% sobre el subtotal = −${cents(b.coupon_discount.amount)}` : "Sin cupón"} />
              {b.discount_source && <li className="text-label text-on-surface-variant">Los descuentos no se acumulan: se aplica el mayor.</li>}
              <Rule active={b.holiday_surcharge.applies} icon="celebration" title="Recargo por fecha festiva"
                detail={b.holiday_surcharge.applies ? `${b.holiday_surcharge.name}: +${Number(b.holiday_surcharge.percentage)}% sobre la renta = +${cents(b.holiday_surcharge.amount)}` : "La fecha no es festiva"} />
              <Rule active icon="info" title="Tolerancia de aforo"
                detail={`+${Number(b.tolerance.percentage)}% (${b.tolerance.guests} invitados) sin costo; excedente: ${cents(b.tolerance.extra_guest_price)} por persona`} />
            </ul>
            <CouponForm current={q.coupon_code} disabled={!editable} onApply={(code) => send("", "PATCH", { coupon_code: code })} />
          </section>
        </div>

        {/* Resumen y pagos */}
        <div className="col-span-12 space-y-6 xl:col-span-4">
          <section className="rounded-card border border-outline bg-surface p-6 shadow-card" aria-label="Resumen de cotización">
            <h2 className="text-xl font-bold">Resumen de cotización</h2>
            <dl className="mt-4 space-y-3">
              <div className="flex justify-between"><dt className="text-on-surface-variant">Suma de conceptos</dt><dd className="font-semibold">{cents(q.subtotal)}</dd></div>
              <div className="flex justify-between text-gold"><dt>Descuento aplicado</dt><dd className="font-semibold">−{cents(q.discount_amount)}</dd></div>
              {Number(q.surcharge_amount) > 0 && <div className="flex justify-between"><dt className="text-on-surface-variant">Recargo festivo</dt><dd className="font-semibold">+{cents(q.surcharge_amount)}</dd></div>}
              <div className="flex justify-between border-t border-outline/60 pt-3"><dt className="font-bold">Subtotal neto</dt><dd className="font-bold">{cents(b.tax.base)}</dd></div>
              <div className="flex justify-between text-on-surface-variant"><dt>IVA ({Number(b.tax.percentage)}%)</dt><dd>{cents(q.tax_amount)}</dd></div>
              <div className="flex flex-wrap items-end justify-between gap-x-3 border-t border-outline/60 pt-4">
                <dt className="text-label uppercase tracking-wider">Total</dt>
                <dd className="whitespace-nowrap font-display text-3xl text-gold xl:text-2xl 2xl:text-3xl" data-testid="quotation-total">{cents(q.total)}</dd>
              </div>
            </dl>
            {q.valid_until && (
              <p className="mt-4 flex items-center gap-2 rounded-control bg-surface-low p-3">
                <span className="material-symbols-outlined text-on-surface-variant" aria-hidden>schedule</span>Vigencia: vence el {shortDate(q.valid_until)}
              </p>
            )}
            <NextStep q={q} send={send} />
          </section>

          <section className="rounded-card border border-outline bg-surface p-6 shadow-card" aria-label="Esquema de pagos">
            <h2 className="text-xl font-bold">Esquema de pagos</h2>
            <ol className="mt-4 space-y-4 border-l-2 border-outline pl-4">
              {b.payments.map((p) => (
                <li key={p.kind}>
                  <p className="flex justify-between font-semibold"><span>{PAYMENT_LABEL[p.kind]} ({Number(p.percentage)}%)</span><span>{cents(p.amount)}</span></p>
                  <p className={`text-label ${p.due_adjusted ? "font-bold text-error" : "text-on-surface-variant"}`}>
                    {p.kind === "DEPOSIT"
                      ? "Al aceptar la propuesta; bloquea la fecha"
                      : !p.due_date
                        ? "Define la fecha del evento"
                        : p.due_adjusted
                          ? `${p.due_label ?? "Vence al aceptar la propuesta"} (${shortDate(p.due_date)}): el plazo ya había pasado`
                          : `Vence el ${shortDate(p.due_date)}`}
                  </p>
                </li>
              ))}
            </ol>
            {(q.payments.length > 0 || q.status === "ACCEPTED") && <Payments q={q} send={send} paying={paying} />}
          </section>
        </div>
      </div>

      {notice && (
        <div role="status" className="fixed bottom-6 right-6 z-40 max-w-sm rounded-card bg-navy px-4 py-3 text-white shadow-card">
          {notice}<button className="ml-3 underline" onClick={() => setNotice("")}>Cerrar</button>
        </div>
      )}
    </main>
  );
}

function ItemRow({ item, editable, onQty, onDelete }: { item: QuotationItem; editable: boolean; onQty: (v: string) => void; onDelete: () => void }) {
  return (
    <tr className="border-t border-outline/60">
      <td className="min-w-52 px-6 py-3"><p className="font-semibold">{item.item_name}</p><p className="text-label text-on-surface-variant">{CATEGORY_LABEL[item.category]}</p></td>
      <td className="px-3 py-3">
        <span className="flex items-center gap-1">
          <input type="number" min={0.01} step="0.01" aria-label={`Cantidad de ${item.item_name}`} disabled={!editable}
            defaultValue={Number(item.quantity)} key={item.quantity}
            onBlur={(e) => Number(e.target.value) > 0 && Number(e.target.value) !== Number(item.quantity) && onQty(e.target.value)}
            className="h-9 w-20 rounded-control border border-outline bg-surface-low px-2 disabled:border-transparent disabled:bg-transparent" />
          <span className="text-on-surface-variant">{UNIT_SHORT[item.charge_unit]}</span>
        </span>
      </td>
      <td className="whitespace-nowrap px-3 py-3 text-right">{cents(item.unit_price)}</td>
      <td className="whitespace-nowrap px-6 py-3 text-right font-bold">{cents(item.line_total)}</td>
      <td className="pr-3">
        {editable && (
          <button type="button" aria-label={`Quitar ${item.item_name}`} onClick={onDelete} className="rounded-control p-1.5 text-on-surface-variant hover:bg-error-bg hover:text-error">
            <span className="material-symbols-outlined" aria-hidden>delete</span>
          </button>
        )}
      </td>
    </tr>
  );
}

function AddItem({ catalog, guests, onAdd }: { catalog: CatalogItem[]; guests: number | null; onAdd: (id: string, qty: string) => Promise<boolean> }) {
  const [open, setOpen] = useState(false);
  const [itemId, setItemId] = useState("");
  const [qty, setQty] = useState("");
  const item = catalog.find((c) => c.id === itemId);

  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)} className="flex w-full items-center gap-2 border-t border-outline/60 px-6 py-3 font-semibold text-gold hover:bg-surface-low">
        <span className="material-symbols-outlined" aria-hidden>add_circle</span>Agregar concepto del catálogo
      </button>
    );
  }
  return (
    <form
      className="flex flex-wrap items-end gap-3 border-t border-outline/60 bg-surface-low px-6 py-4"
      onSubmit={async (e) => {
        e.preventDefault();
        if (await onAdd(itemId, qty)) { setItemId(""); setQty(""); setOpen(false); }
      }}
    >
      <label className="min-w-0 flex-1 basis-60 space-y-1">
        <span className="text-label text-on-surface-variant">Insumo del catálogo</span>
        <select required value={itemId} className={inputCls}
          onChange={(e) => { setItemId(e.target.value); const it = catalog.find((c) => c.id === e.target.value); if (it) setQty(String(suggestedQty(it.charge_unit, guests))); }}>
          <option value="" disabled>Elige un insumo</option>
          {catalog.map((c) => <option key={c.id} value={c.id}>{c.item_name} · {cents(c.unit_price)} {UNIT_SHORT[c.charge_unit]}</option>)}
        </select>
      </label>
      <label className="w-32 space-y-1">
        <span className="text-label text-on-surface-variant">Cantidad{item ? ` (${UNIT_SHORT[item.charge_unit]})` : ""}</span>
        <input required type="number" min={0.01} step="0.01" value={qty} onChange={(e) => setQty(e.target.value)} className={inputCls} />
      </label>
      <button className="h-10 rounded-control bg-gold px-4 font-semibold text-white hover:bg-gold-ink">Agregar</button>
      <button type="button" onClick={() => setOpen(false)} className="h-10 rounded-control border border-outline px-4">Cancelar</button>
    </form>
  );
}

function Rule({ active, icon, title, detail }: { active: boolean; icon: string; title: string; detail: string }) {
  return (
    <li className={`flex items-start gap-3 rounded-control border p-3 ${active ? "border-gold bg-gold-soft/20" : "border-outline/70"}`}>
      <span className={`material-symbols-outlined ${active ? "text-gold" : "text-on-surface-variant"}`} aria-hidden>{active ? "check_circle" : icon}</span>
      <div><p className="font-semibold">{title}</p><p className="text-label font-medium text-on-surface-variant">{detail}</p></div>
    </li>
  );
}

function CouponForm({ current, disabled, onApply }: { current: string | null; disabled: boolean; onApply: (code: string | null) => Promise<boolean> }) {
  const [code, setCode] = useState("");
  return (
    <form className="mt-4 flex flex-wrap items-end gap-2" onSubmit={async (e) => { e.preventDefault(); if (await onApply(code)) setCode(""); }}>
      <label className="flex-1 space-y-1">
        <span className="text-label text-on-surface-variant">Código de cupón</span>
        <input value={code} onChange={(e) => setCode(e.target.value)} disabled={disabled} placeholder={current ?? "BODA-OTONO26"} className={`${inputCls} uppercase`} />
      </label>
      <button disabled={disabled || !code.trim()} className="h-10 rounded-control border border-outline px-4 font-semibold disabled:opacity-50">Aplicar</button>
      {current && <button type="button" disabled={disabled} onClick={() => onApply(null)} className="h-10 rounded-control px-3 font-semibold text-error hover:bg-error-bg">Quitar cupón</button>}
    </form>
  );
}
