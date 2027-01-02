"use client";

// B04 · Propuesta en línea (Op §2.3; mockup B04-propuesta-pago). Enlace firmado sin sesión: el cliente revisa el
// desglose congelado, acepta los términos y la fecha queda apartada 48 h. El anticipo es MANUAL (P-16): lo registra
// el ejecutivo en A06; por eso no hay métodos de pago aquí (la pasarela queda pendiente antes de producción).
import { use, useEffect, useLayoutEffect, useState } from "react";
import { CATEGORY_LABEL, PAYMENT_KIND_LABEL, api, type CatalogCategory, type EventType, type PaymentKind } from "@/lib/api";
import { applyBrand, dialable, type Brand } from "@/lib/brand";
import { cents, dateTime, setSalonTimeZone, shortDate } from "@/lib/format";

type Amount = { percentage: string; amount: string };
interface Proposal {
  tenant: string; brand: Brand; event_type_label: string | null; timezone: string; folio: string; status: "SENT" | "ACCEPTED" | "EXPIRED"; valid_until: string | null; client: string;
  event_type: EventType | null; event_date: string | null; location: string | null; guests: number | null; executive: string | null;
  items: { name: string; category: CatalogCategory; quantity: string; unit_price: string; total: string }[];
  breakdown: {
    subtotal: string; discount_amount: string; discount_source: "VOLUME" | "COUPON" | null; volume_discount: Amount; coupon_discount: Amount;
    holiday_surcharge: Amount & { applies: boolean; name: string | null }; tax: Amount; total: string;
    payments: { kind: PaymentKind; percentage: string; amount: string; due_date: string | null; due_label?: string | null }[];
  };
  accepted_at: string | null; hold_expires_at: string | null; hold_hours: number; event_confirmed: boolean; event_cancelled: boolean; date_held_by_other: boolean; date_passed: boolean;
  unavailable: boolean; date_confirmed_elsewhere: boolean; whatsapp: boolean;
  cancellation_policy: { min_days_before: number; refund_percentage: string | number }[];
  renders: string[]; payment: { provider: string; title: string; text: string };
}

const pct = (v: string) => `${Number(v).toLocaleString("es-MX", { maximumFractionDigits: 2 })} %`;
const bare = (v: string | number) => cents(v).replace(" MXN", "");

export default function ProposalPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  const [p, setP] = useState<Proposal | null>(null);
  const [error, setError] = useState("");
  const [terms, setTerms] = useState(false);
  const [sending, setSending] = useState(false);
  const path = `/public/proposals/${encodeURIComponent(token)}`;

  const show = (x: Proposal) => {
    setSalonTimeZone(x.timezone); // las horas de B04 van en la zona del salón
    setP(x);
  };
  useEffect(() => {
    api<Proposal>(path).then(show).catch((e) => setError(e.message));
  }, [path]);

  const brand = p?.brand;
  useLayoutEffect(() => (brand ? applyBrand(brand) : undefined), [brand]);

  async function accept() {
    setSending(true);
    setError("");
    try {
      show(await api<Proposal>(`${path}/accept`, { method: "POST", body: JSON.stringify({ accept_terms: true }) }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo aceptar la propuesta");
    }
    setSending(false);
  }

  if (!p) {
    return (
      <main className="mx-auto min-h-screen max-w-md bg-background px-4 py-10 text-center text-on-surface-variant">
        {error ? <p role="alert" className="rounded-card bg-error-bg p-4 text-error">{error}</p> : "Cargando tu propuesta…"}
      </main>
    );
  }

  const closed = p.unavailable || p.date_confirmed_elsewhere;
  const deposit = p.breakdown.payments.find((x) => x.kind === "DEPOSIT");
  const groups = [...new Set(p.items.map((i) => i.category))].map((c) => [c, p.items.filter((i) => i.category === c)] as const);
  const sum = p.items.reduce((s, i) => s + Number(i.total), 0);
  const { name, tagline, logo_url, contact_phone, contact_email, website, proposal_note } = p.brand;
  const subtitle = `${p.event_type_label ?? "Evento"}: celebración diseñada a medida con banquetería y ambientación.`;
  const facts: [string, string, string][] = [
    ["apartment", "Recinto", p.location ?? "Por definir"], ["calendar_month", "Fecha", p.event_date ? shortDate(p.event_date) : "Por definir"],
    ["groups", "Aforo cotizado", p.guests ? `${p.guests} invitados` : "—"], ["person", "Te atiende", p.executive ?? "Tu asesor"],
  ];

  return (
    <main className="mx-auto min-h-screen max-w-md bg-background pb-28">
      <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-outline/60 bg-surface/95 px-4 py-3 backdrop-blur">
        <div className="flex min-w-0 items-center gap-2">
          {logo_url ? <img src={logo_url} alt="" className="h-9 max-w-24 object-contain" />
            : <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-navy font-display text-white" aria-hidden>{[...name][0]}</span>}
          <div className="min-w-0 break-words leading-tight">
            <p className="text-label uppercase">{name}</p>
            {tagline && <p className="text-label font-normal text-on-surface-variant">{tagline}</p>}
          </div>
        </div>
        <span className="shrink-0 rounded-full bg-gold-soft px-3 py-1 text-label text-gold-ink">{p.folio}</span>
      </header>

      <div className="space-y-4 px-4 pt-4">
        <section className="rounded-card border border-outline bg-gradient-to-br from-surface to-gold-soft/10 p-4 shadow-card">
          <div className="flex flex-wrap items-center gap-3">
            <span className="flex items-center gap-1 rounded-full bg-gold-soft px-2.5 py-1 text-label text-gold-ink">
              <span className="material-symbols-outlined text-sm" aria-hidden>verified</span>Propuesta Oficial
            </span>
            {p.valid_until && (
              <span className="flex items-center gap-1 text-label font-normal text-on-surface-variant">
                <span className="material-symbols-outlined text-sm" aria-hidden>schedule</span>Vigente hasta {shortDate(p.valid_until)}
              </span>
            )}
          </div>
          <h1 className="mt-3 font-display text-[26px] leading-8 [overflow-wrap:anywhere]">Propuesta para {p.client}</h1>
          <p className="mt-2 text-on-surface-variant">{subtitle}</p>
          <dl className="mt-4 grid grid-cols-2 gap-2 border-t border-outline/60 pt-4">
            {facts.map(([icon, label, value]) => (
              <div key={label} className="rounded-control bg-surface-low p-3">
                <dt className="flex items-center gap-1 text-label font-normal text-on-surface-variant">
                  <span className="material-symbols-outlined text-sm text-gold" aria-hidden>{icon}</span>{label}
                </dt>
                <dd className="mt-1 font-semibold">{value}</dd>
              </div>
            ))}
          </dl>
        </section>

        <StatusBanner p={p} />

        {p.renders.length > 0 && (
          <section className="rounded-card border border-outline bg-surface p-4 shadow-card">
            <h2 className="flex items-center gap-2 text-card"><span className="material-symbols-outlined text-gold" aria-hidden>photo_camera</span>Ambientación del Salón</h2>
            <div className="mt-3 flex snap-x gap-3 overflow-x-auto">
              {p.renders.map((src, i) => (
                <img key={src} src={src} alt={`Ambientación propuesta ${i + 1}`} className="aspect-[4/3] w-full shrink-0 snap-center rounded-control object-cover" />
              ))}
            </div>
            <p className="mt-2 flex items-center gap-1 text-label font-normal italic text-on-surface-variant">
              <span className="material-symbols-outlined text-sm" aria-hidden>info</span>Representación ilustrativa generada con IA
            </p>
          </section>
        )}

        <section className="rounded-card border border-outline bg-surface p-4 shadow-card">
          <div className="flex items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-card"><span className="material-symbols-outlined text-gold" aria-hidden>receipt_long</span>Desglose de la Propuesta</h2>
            <span className="whitespace-nowrap text-label font-normal text-on-surface-variant">{groups.length} {groups.length === 1 ? "sección" : "secciones"}</span>
          </div>
          <div className="mt-3 space-y-2">
            {groups.map(([cat, items], n) => (
              <details key={cat} open={n < 2} className="group rounded-control border border-outline">
                <summary className="flex cursor-pointer list-none items-center gap-2 p-3">
                  <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-gold-soft/50 text-label text-gold-ink">{n + 1}</span>
                  <span className="flex-1 font-semibold">{CATEGORY_LABEL[cat]}</span>
                  <span className="font-semibold">{bare(items.reduce((s, i) => s + Number(i.total), 0))}</span>
                  <span className="material-symbols-outlined text-lg transition group-open:rotate-180" aria-hidden>expand_more</span>
                </summary>
                <ul className="divide-y divide-outline/50 border-t border-outline/60 px-3">
                  {items.map((i) => (
                    <li key={i.name} className="flex justify-between gap-3 py-2">
                      <span>
                        <span className="block">{i.name}</span>
                        <span className="text-label font-normal text-on-surface-variant">{Number(i.quantity).toLocaleString("es-MX")} × {cents(i.unit_price)}</span>
                      </span>
                      <span className="whitespace-nowrap">{bare(i.total)}</span>
                    </li>
                  ))}
                </ul>
              </details>
            ))}
          </div>
          <Totals p={p} sum={sum} />
        </section>

        <Payments p={p} />

        <section className="rounded-card border border-outline bg-surface p-4 shadow-card">
          <h2 className="flex items-center gap-2 text-card"><span className="material-symbols-outlined text-gold" aria-hidden>event_busy</span>Política de cancelación</h2>
          <ul className="mt-3 space-y-1">
            {p.cancellation_policy.map((t) => (
              <li key={t.min_days_before} className="flex justify-between gap-3 text-on-surface-variant">
                <span>Desde {t.min_days_before} días antes del evento</span>
                <span className="whitespace-nowrap text-on-surface">{pct(String(t.refund_percentage))} de reembolso</span>
              </li>
            ))}
          </ul>
        </section>

        {p.status === "SENT" && !closed && !p.date_held_by_other && !p.date_passed && (
          <>
            <label className="flex items-start gap-3 rounded-card border border-outline bg-surface p-4 shadow-card">
              <input type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} className="mt-1 h-5 w-5 accent-gold" />
              <span>Acepto los términos del contrato y la política de cancelación de {p.tenant}.</span>
            </label>
            {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
            <button type="button" onClick={accept} disabled={!terms || sending}
              className="flex min-h-touch w-full items-center justify-center gap-2 rounded-card bg-gold px-4 py-3 font-semibold text-white shadow-card hover:bg-gold-ink disabled:cursor-not-allowed disabled:opacity-50">
              <span className="material-symbols-outlined" aria-hidden>lock</span>{sending ? "Aceptando…" : "Aceptar propuesta y apartar la fecha"}
            </button>
            <p className="flex items-center justify-center gap-2 rounded-control bg-gold-soft/30 px-3 py-2 text-center text-label font-normal text-gold-ink">
              <span className="material-symbols-outlined text-sm" aria-hidden>lock_clock</span>Tu fecha queda apartada {p.hold_hours} h y se confirma al registrar tu anticipo.
            </p>
          </>
        )}

        {!p.event_cancelled && !closed && <section className="rounded-card border border-outline bg-surface p-4 shadow-card">
          <h2 className="flex items-center gap-2 text-card"><span className="material-symbols-outlined text-gold" aria-hidden>account_balance</span>{p.payment.title}</h2>
          <p className="mt-2 text-on-surface-variant">{p.payment.text}</p>
        </section>}
        {(proposal_note || contact_phone || contact_email || website) && (
          <section aria-label={`Contacto de ${name}`} className="rounded-card border border-outline bg-surface p-4 text-on-surface-variant shadow-card">
            {proposal_note && <p className="whitespace-pre-line break-words">{proposal_note}</p>}
            <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 font-semibold text-gold-ink">
              {contact_phone && (dialable(contact_phone) ? <a href={`tel:${dialable(contact_phone)}`}>{contact_phone}</a> : <span>{contact_phone}</span>)}
              {contact_email && <a href={`mailto:${contact_email}`} className="break-all">{contact_email}</a>}
              {website && <a href={website} target="_blank" rel="noreferrer" className="break-all">{website.replace(/^https?:\/\//, "")}</a>}
            </p>
          </section>
        )}
      </div>

      {deposit && !closed && !p.event_confirmed && !p.event_cancelled && p.status !== "EXPIRED" && !p.date_held_by_other && !p.date_passed && (
        <footer className="fixed inset-x-0 bottom-0 z-10 mx-auto flex max-w-md items-center justify-between border-t border-outline bg-surface px-4 py-3">
          <div>
            <p className="text-label font-normal text-on-surface-variant">Anticipo para confirmar</p>
            <p className="text-lg font-semibold">{cents(deposit.amount)}</p>
          </div>
          <span className="rounded-control bg-navy px-3 py-2 text-label text-white">{p.status === "ACCEPTED" ? "Propuesta aceptada" : "Por aceptar"}</span>
        </footer>
      )}
    </main>
  );
}

function StatusBanner({ p }: { p: Proposal }) {
  if (p.event_cancelled) return <Banner tone="bad" icon="event_busy" text="Este evento se canceló. Si tienes dudas, escríbele a tu asesor." />;
  if (p.event_confirmed) {
    const access = p.whatsapp ? "El acceso a tu panel de anfitrión te llega por WhatsApp; si no lo recibes, pídeselo a tu asesor."
      : "Tu asesor te entrega el acceso a tu panel de anfitrión.";
    return <Banner tone="ok" icon="celebration" text={`¡Fecha confirmada! ${access}`} />;
  }
  if (p.unavailable) return <Banner tone="bad" icon="event_busy" text="Esta propuesta ya no está disponible. Escribe a tu asesor." />;
  if (p.date_confirmed_elsewhere) return <Banner tone="ok" icon="task_alt" text="Tu fecha ya está confirmada con otra cotización. Si tienes dudas, escribe a tu asesor." />;
  if (p.status === "EXPIRED") return <Banner tone="bad" icon="event_busy" text="Esta propuesta venció. Escríbele a tu asesor para renovarla." />;
  if (p.date_passed) return <Banner tone="bad" icon="event_busy" text="La fecha de esta propuesta ya pasó. Escríbele a tu asesor para elegir otra." />;
  if (p.date_held_by_other) return <Banner tone="bad" icon="event_busy" text="La fecha ya no está disponible: otra persona la apartó antes. Tu asesor te contactará para ofrecerte opciones." />;
  if (p.status !== "ACCEPTED") return null;
  if (!p.hold_expires_at) return <Banner tone="bad" icon="event_busy" text="Aceptaste la propuesta, pero tu fecha no está apartada en este momento. Escribe a tu asesor." />;
  return <Banner tone="ok" icon="task_alt" text={`Aceptaste la propuesta. Tu fecha quedó apartada hasta el ${dateTime(p.hold_expires_at)} y se confirma con tu anticipo.`} />;
}

function Banner({ tone, icon, text }: { tone: "ok" | "bad"; icon: string; text: string }) {
  return (
    <p role="status" className={`flex items-start gap-2 rounded-card p-4 ${tone === "ok" ? "bg-success-bg text-success" : "bg-error-bg text-error"}`}>
      <span className="material-symbols-outlined" aria-hidden>{icon}</span>{text}
    </p>
  );
}

function Totals({ p, sum }: { p: Proposal; sum: number }) {
  const b = p.breakdown;
  const discount = b.discount_source === "COUPON" ? b.coupon_discount : b.volume_discount;
  const rows: [string, string][] = [["Suma de conceptos", cents(sum)]];
  if (Number(b.discount_amount) > 0) rows.push([`Descuento (${pct(discount.percentage)})`, `-${cents(b.discount_amount)}`]);
  if (b.holiday_surcharge.applies) rows.push([`Recargo ${b.holiday_surcharge.name ?? "de temporada"} (${pct(b.holiday_surcharge.percentage)})`, cents(b.holiday_surcharge.amount)]);
  rows.push([`IVA trasladado (${pct(b.tax.percentage)})`, cents(b.tax.amount)]);
  return (
    <div className="mt-4 space-y-1 border-t border-outline/60 pt-3">
      {rows.map(([k, v]) => <p key={k} className="flex justify-between gap-3 text-on-surface-variant"><span>{k}:</span><span className="whitespace-nowrap text-on-surface">{v}</span></p>)}
      <div className="mt-3 flex items-center justify-between gap-3 rounded-control bg-navy p-4 text-white">
        <div><p className="text-label uppercase text-gold-soft">Total inversión</p><p className="text-label font-normal text-white/70">Impuestos incluidos</p></div>
        <p className="text-right font-display text-2xl">{bare(b.total)}<span className="block text-label text-gold-soft">MXN</span></p>
      </div>
    </div>
  );
}

function Payments({ p }: { p: Proposal }) {
  const colors = ["bg-gold", "bg-gold/60", "bg-gold-soft"];
  return (
    <section className="rounded-card border border-outline bg-surface p-4 shadow-card">
      <h2 className="flex items-center gap-2 text-card"><span className="material-symbols-outlined text-gold" aria-hidden>timeline</span>Esquema de Pagos</h2>
      <div className="mt-3 flex h-2 overflow-hidden rounded-full" aria-hidden>
        {p.breakdown.payments.map((x, i) => <span key={x.kind} style={{ width: `${x.percentage}%` }} className={colors[i % 3]} />)}
      </div>
      <ol className="mt-4 space-y-3">
        {p.breakdown.payments.map((x, i) => (
          <li key={x.kind} className={`rounded-control border p-3 ${i === 0 ? "border-gold ring-1 ring-gold" : "border-outline"}`}>
            <div className="flex justify-between gap-2 text-label">
              <span className={i === 0 ? "uppercase text-gold-ink" : ""}>Hito {i + 1} · {PAYMENT_KIND_LABEL[x.kind]} ({pct(x.percentage)})</span>
              <span className="text-right font-normal text-on-surface-variant">{x.due_date ? `${shortDate(x.due_date)}${x.due_label ? ` · ${x.due_label.toLowerCase()}` : ""}` : "Al confirmar"}</span>
            </div>
            <p className="mt-1 text-lg font-semibold">{cents(x.amount)}</p>
            {i === 0 && <p className="mt-1 text-label font-normal text-on-surface-variant">Confirma la fecha en exclusiva al registrarse.</p>}
          </li>
        ))}
      </ol>
    </section>
  );
}
