"use client";

// B04 · Propuesta en línea (Op §2.3; mockup B04-propuesta-pago). Enlace firmado sin sesión: el cliente revisa el
// desglose congelado, acepta los términos y la fecha queda apartada 48 h. El anticipo es MANUAL (P-16): lo registra
// el ejecutivo en A06; por eso no hay métodos de pago aquí (la pasarela queda pendiente antes de producción).
import { use, useEffect, useLayoutEffect, useState } from "react";
import { CATEGORY_LABEL, PAYMENT_KIND_LABEL, api, type CatalogCategory, type EventType, type PaymentKind } from "@/lib/api";
import { applyBrand, dialable, isFactoryBrand, type Brand } from "@/lib/brand";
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
const COLUMN = "mx-auto w-full max-w-lg px-6";
const H2 = "font-velada text-[28px] leading-9";
const TERMS_ID = "acepto-terminos";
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
      <main className="mx-auto grid min-h-screen max-w-lg place-items-center px-6 text-center text-on-surface-variant">
        {error ? <p role="alert" className="rounded-card bg-error-bg p-5 text-error">{error}</p> : <p className="font-velada text-2xl">Cargando tu propuesta…</p>}
      </main>
    );
  }

  const closed = p.unavailable || p.date_confirmed_elsewhere;
  const deposit = p.breakdown.payments.find((x) => x.kind === "DEPOSIT");
  const groups = [...new Set(p.items.map((i) => i.category))].map((c) => [c, p.items.filter((i) => i.category === c)] as const);
  const sum = p.items.reduce((s, i) => s + Number(i.total), 0);
  const { name, tagline, logo_url, contact_phone, contact_email, website, proposal_note } = p.brand;
  const subtitle = `${p.event_type_label ?? "Evento"}: celebración diseñada a medida con banquetería y ambientación.`;
  const facts: [string, string][] = [
    ["Recinto", p.location ?? "Por definir"], ["Fecha", p.event_date ? shortDate(p.event_date) : "Por definir"],
    ["Aforo cotizado", p.guests ? `${p.guests} invitados` : "—"], ["Te atiende", p.executive ?? "Tu asesor"],
  ];
  const canAccept = p.status === "SENT" && !closed && !p.date_held_by_other && !p.date_passed;

  const [hero] = p.renders;

  return (
    <main className={`min-h-screen pb-32 ${isFactoryBrand(p.brand.palette) ? "velada-champagne" : ""}`}>
      <div className={`relative isolate overflow-hidden ${hero ? "min-h-[min(78svh,720px)]" : "min-h-[420px]"} grid`}>
        {hero ? <img src={hero} alt="" className="absolute inset-0 -z-10 h-full w-full object-cover" />
          : <div className="absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_top,rgb(var(--c-gold-fill)/0.28),transparent_70%)]" aria-hidden />}
        {hero && <div className="absolute inset-0 -z-10 bg-gradient-to-b from-black/55 via-black/50 to-background" aria-hidden />}
        <div className={`${COLUMN} flex flex-col justify-between gap-16 pb-10 pt-6`}>
          <header className="flex items-start justify-between gap-3">
            <div className="flex min-w-0 items-center gap-3">
              {logo_url && <img src={logo_url} alt="" className="h-11 max-w-28 rounded-control bg-white object-contain p-1.5" />}
              <div className="min-w-0 break-words">
                <p className="font-velada text-xl leading-6">{name}</p>
                {tagline && <p className="text-label font-normal text-on-surface/80">{tagline}</p>}
              </div>
            </div>
            <span className="shrink-0 pt-1 text-label font-normal text-on-surface/80">{p.folio}</span>
          </header>
          <div className={hero ? "[text-shadow:0_1px_14px_rgb(0_0_0/0.7)]" : ""}>
            <p className="flex flex-wrap justify-between gap-x-4 text-on-surface/80">
              <span>Propuesta Oficial</span>
              {p.valid_until && <span>Vigente hasta {shortDate(p.valid_until)}</span>}
            </p>
            <h1 className="mt-3 font-velada text-[40px] leading-[1.06] [overflow-wrap:anywhere] sm:text-[56px]">Propuesta para {p.client}</h1>
            <p className="mt-4 text-[17px] leading-7 text-on-surface/80">{subtitle}</p>
          </div>
        </div>
      </div>

      <div className={`${COLUMN} space-y-14`}>
        <div className="space-y-6">
          <dl className="grid grid-cols-2 border-t border-outline">
            {facts.map(([label, value], i) => (
              <div key={label} className={`border-b border-outline py-4 ${i % 2 ? "border-l pl-4" : "pr-4"}`}>
                <dt className="text-label font-normal text-on-surface-variant">{label}</dt>
                <dd className="mt-0.5 text-[17px] leading-6 [overflow-wrap:anywhere]">{value}</dd>
              </div>
            ))}
          </dl>
          <StatusBanner p={p} />
        </div>

        {p.renders.length > 0 && (
          <section>
            <h2 className={H2}>Ambientación del Salón</h2>
            <div className="mt-4 flex snap-x gap-3 overflow-x-auto">
              {p.renders.map((src, i) => (
                <img key={src} src={src} alt={`Ambientación propuesta ${i + 1}`} className="aspect-[4/3] w-full shrink-0 snap-center rounded-md object-cover" />
              ))}
            </div>
            <p className="mt-2 text-label font-normal text-on-surface-variant">Representación ilustrativa generada con IA</p>
          </section>
        )}

        <section>
          <div className="flex items-baseline justify-between gap-2">
            <h2 className={H2}>Desglose de la Propuesta</h2>
            <span className="whitespace-nowrap text-label font-normal text-on-surface-variant">{groups.length} {groups.length === 1 ? "sección" : "secciones"}</span>
          </div>
          <div className="mt-4 divide-y divide-outline border-t border-outline">
            {groups.map(([cat, items], n) => (
              <details key={cat} open={n < 2} className="group">
                <summary className="flex min-h-14 cursor-pointer list-none items-center gap-2 text-[17px]">
                  <span className="flex-1">{CATEGORY_LABEL[cat]}</span>
                  <span className="font-medium">{bare(items.reduce((s, i) => s + Number(i.total), 0))}</span>
                  <span className="material-symbols-outlined text-lg text-on-surface-variant transition group-open:rotate-180" aria-hidden>expand_more</span>
                </summary>
                <ul className="space-y-3 pb-5">
                  {items.map((i) => (
                    <li key={i.name} className="flex justify-between gap-3 text-on-surface-variant">
                      <span>
                        <span className="block text-on-surface/90">{i.name}</span>
                        <span className="text-label font-normal">{Number(i.quantity).toLocaleString("es-MX")} × {cents(i.unit_price)}</span>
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

        <section>
          <h2 className={H2}>Política de cancelación</h2>
          <ul className="mt-4 divide-y divide-outline border-y border-outline">
            {p.cancellation_policy.map((t) => (
              <li key={t.min_days_before} className="flex justify-between gap-3 py-3 text-on-surface-variant">
                <span>Desde {t.min_days_before} días antes del evento</span>
                <span className="whitespace-nowrap text-on-surface">{pct(String(t.refund_percentage))} de reembolso</span>
              </li>
            ))}
          </ul>
        </section>

        {canAccept && (
          <div className="space-y-4">
            <label className="flex items-start gap-3 text-[17px] leading-7">
              <input id={TERMS_ID} type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} className="mt-1 h-5 w-5 shrink-0 accent-gold" />
              <span>Acepto los términos del contrato y la política de cancelación de {p.tenant}.</span>
            </label>
            {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
            <button type="button" onClick={accept} disabled={!terms || sending}
              className="flex min-h-14 w-full items-center justify-center rounded-md bg-gold px-4 py-3 text-[17px] font-medium text-on-gold transition hover:bg-gold-ink disabled:cursor-not-allowed disabled:opacity-50">
              {sending ? "Aceptando…" : "Aceptar propuesta y apartar la fecha"}
            </button>
            <p className="text-label font-normal text-on-surface-variant">Tu fecha queda apartada {p.hold_hours} h y se confirma al registrar tu anticipo.</p>
          </div>
        )}

        {!p.event_cancelled && !closed && <section>
          <h2 className={H2}>{p.payment.title}</h2>
          <p className="mt-3 text-on-surface-variant">{p.payment.text}</p>
        </section>}
        {(proposal_note || contact_phone || contact_email || website) && (
          <section aria-label={`Contacto de ${name}`} className="border-t border-outline pt-8 text-on-surface-variant">
            {proposal_note && <p className="whitespace-pre-line break-words font-velada text-xl leading-8 text-on-surface">{proposal_note}</p>}
            <p className="mt-4 flex flex-wrap gap-x-5 gap-y-2 font-medium text-gold-ink">
              {contact_phone && (dialable(contact_phone) ? <a href={`tel:${dialable(contact_phone)}`}>{contact_phone}</a> : <span>{contact_phone}</span>)}
              {contact_email && <a href={`mailto:${contact_email}`} className="break-all">{contact_email}</a>}
              {website && <a href={website} target="_blank" rel="noreferrer" className="break-all">{website.replace(/^https?:\/\//, "")}</a>}
            </p>
          </section>
        )}
      </div>

      {deposit && !closed && !p.event_confirmed && !p.event_cancelled && p.status !== "EXPIRED" && !p.date_held_by_other && !p.date_passed && (
        <footer className="fixed inset-x-0 bottom-0 z-10 border-t border-outline bg-surface/95 py-3 backdrop-blur">
          <div className={`${COLUMN} flex flex-wrap items-center justify-between gap-x-3 gap-y-2`}>
            <div>
              <p className="text-label font-normal text-on-surface-variant">Anticipo para confirmar</p>
              <p className="whitespace-nowrap font-velada text-xl sm:text-2xl sm:leading-7">{cents(deposit.amount)}</p>
            </div>
            {canAccept ? <button type="button" onClick={showTerms} className="min-h-12 whitespace-nowrap rounded-md border border-on-surface/40 px-3 font-medium sm:px-4 hover:bg-surface-high">Ver cómo aceptarla</button>
              : <span className="text-on-surface-variant">Propuesta aceptada</span>}
          </div>
        </footer>
      )}
    </main>
  );
}

function showTerms() {
  const terms = document.getElementById(TERMS_ID)!;
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  terms.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" });
  terms.focus({ preventScroll: true });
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
    <p role="status" className={`flex items-start gap-2 rounded-md p-4 ${tone === "ok" ? "bg-success-bg text-success" : "bg-error-bg text-error"}`}>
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
    <div className="space-y-2 border-t border-outline pt-4">
      {rows.map(([k, v]) => <p key={k} className="flex justify-between gap-3 text-on-surface-variant"><span>{k}:</span><span className="whitespace-nowrap text-on-surface">{v}</span></p>)}
      <div className="flex items-end justify-between gap-3 border-t border-outline pt-4">
        <div><p className="font-velada text-2xl">Total inversión</p><p className="text-label font-normal text-on-surface-variant">Impuestos incluidos</p></div>
        <p className="whitespace-nowrap text-right font-velada text-[28px] leading-9 text-gold">{bare(b.total)} <span className="text-base">MXN</span></p>
      </div>
    </div>
  );
}

function Payments({ p }: { p: Proposal }) {
  const colors = ["bg-gold", "bg-gold/60", "bg-gold/30"];
  return (
    <section>
      <h2 className={H2}>Esquema de Pagos</h2>
      <div className="mt-4 flex h-1.5 gap-1" aria-hidden>
        {p.breakdown.payments.map((x, i) => <span key={x.kind} style={{ width: `${x.percentage}%` }} className={`rounded-full ${colors[i % 3]}`} />)}
      </div>
      <ol className="mt-2 divide-y divide-outline">
        {p.breakdown.payments.map((x, i) => (
          <li key={x.kind} className="py-5">
            <div className="flex justify-between gap-2 text-label font-normal text-on-surface-variant">
              <span>Hito {i + 1} · {PAYMENT_KIND_LABEL[x.kind]} ({pct(x.percentage)})</span>
              <span className="text-right">{x.due_date ? `${shortDate(x.due_date)}${x.due_label ? ` · ${x.due_label.toLowerCase()}` : ""}` : "Al confirmar"}</span>
            </div>
            <p className="mt-1 font-velada text-[26px] leading-8">{cents(x.amount)}</p>
            {i === 0 && <p className="mt-1 text-label font-normal text-on-surface-variant">Confirma la fecha en exclusiva al registrarse.</p>}
          </li>
        ))}
      </ol>
    </section>
  );
}
