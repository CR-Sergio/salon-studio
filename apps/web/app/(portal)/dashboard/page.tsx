"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { usePortal } from "@/components/PortalContext";
import { api, EVENT_TYPE_LABEL, type Dashboard, type EventType } from "@/lib/api";
import { EVENT_TONE } from "@/lib/event-tone";
import { cents, localToday, money, salonHour, shortDate } from "@/lib/format";

// Mockup A01 · Dashboard · definiciones en DEC "Diseño del Sprint 4"
const MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
const STATUS_STYLE: Record<string, string> = {
  "Anticipo recibido": "bg-ambar-bg text-ambar",
  "2.º pago recibido": "bg-gold-soft text-gold-ink",
  Liquidado: "bg-success-bg text-success",
};

type Tone = "marca" | "violeta" | "rosa" | "success";
const TONE: Record<Tone, { card: string; icon: string; text: string }> = {
  marca: { card: "bg-gold-soft/40 dark:bg-gold-soft", icon: "bg-gold text-white", text: "text-gold-ink" },
  violeta: { card: "bg-violeta-bg", icon: "bg-violeta text-surface", text: "text-violeta" },
  rosa: { card: "bg-rosa-bg", icon: "bg-rosa text-surface", text: "text-rosa" },
  success: { card: "bg-success-bg", icon: "bg-success text-white", text: "text-success" },
};

const shiftMonth = (month: string, delta: number) => {
  const [y, m] = month.split("-").map(Number);
  const d = new Date(Date.UTC(y, m - 1 + delta, 1));
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
};

export default function DashboardPage() {
  const { user, locations, activeLocationId } = usePortal();
  const [month, setMonth] = useState(() => localToday().slice(0, 7));
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const at = activeLocationId ? `&location_id=${activeLocationId}` : ""; // "Recinto activo" de la barra superior
    api<Dashboard>(`/dashboard/summary?month=${month}${at}`).then(setData).catch((e) => setError(e.message));
  }, [month, activeLocationId]);
  const venue = locations.find((l) => l.id === activeLocationId)?.name;

  const hour = salonHour();
  const greeting = hour < 12 ? "Buenos días" : hour < 19 ? "Buenas tardes" : "Buenas noches";
  const [y, m] = month.split("-").map(Number);
  const monthLabel = `${MONTHS[m - 1][0].toUpperCase()}${MONTHS[m - 1].slice(1)} ${y}`;

  const kpi = (label: string, icon: string, tone: Tone, value: React.ReactNode, sub: React.ReactNode, href?: string) => (
    <section className={`flex flex-col rounded-card p-6 ${TONE[tone].card}`} aria-label={label}>
      <div className="flex items-start justify-between">
        <h2 className="text-base text-on-surface/75">{label}</h2>
        <span className={`flex h-10 w-10 items-center justify-center rounded-control ${TONE[tone].icon}`}><span className="material-symbols-outlined" aria-hidden>{icon}</span></span>
      </div>
      <p className="mt-4 font-display text-3xl text-on-surface md:text-2xl 2xl:text-4xl">{value}</p>
      <div className="mt-2 flex-1 text-label">{sub}</div>
      {href && <Link href={href} className={`mt-4 self-start font-medium hover:underline ${TONE[tone].text}`}>Ver desglose →</Link>}
    </section>
  );

  const deltaPct = data && Number(data.deposits_prev_month) > 0
    ? Math.round(((Number(data.deposits_month) - Number(data.deposits_prev_month)) / Number(data.deposits_prev_month)) * 100)
    : null;

  return (
    <main className="flex-1 overflow-y-auto bg-background px-4 pb-10 pt-6 md:px-8">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-outline pb-5">
        <div>
          <h1 className="font-display text-[32px] leading-10 md:text-[40px] md:leading-[48px] text-on-surface">{greeting}, {user.full_name.split(" ")[0]}.</h1>
          <p className="mt-1 text-on-surface-variant">{venue ? `Resumen comercial y de eventos de ${venue}.` : "Resumen comercial y de eventos de tu salón."}</p>
        </div>
        <div className="flex items-center gap-1" role="group" aria-label="Mes">
          <button type="button" aria-label="Mes anterior" onClick={() => setMonth(shiftMonth(month, -1))} className="grid h-touch w-touch place-items-center rounded-full hover:bg-surface-high">
            <span className="material-symbols-outlined" aria-hidden>chevron_left</span>
          </button>
          <span className="w-36 text-center text-base font-medium" aria-live="polite">
            {monthLabel}
          </span>
          <button type="button" aria-label="Mes siguiente" onClick={() => setMonth(shiftMonth(month, 1))} className="grid h-touch w-touch place-items-center rounded-full hover:bg-surface-high">
            <span className="material-symbols-outlined" aria-hidden>chevron_right</span>
          </button>
        </div>
      </div>

      {error && <p role="alert" className="mt-4 rounded-card bg-error-bg p-4 text-error">{error}</p>}
      {!data && !error && <p className="mt-6 text-on-surface-variant">Cargando resumen…</p>}
      {data && (
        <>
          <div className="mt-6 grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-4">
            {kpi("Leads activos", "group", "marca", data.leads_active,
              <span className="text-on-surface/75">+{data.leads_new_7d} en los últimos 7 días</span>, "/crm")}
            {kpi("Tasa de conversión", "monitoring", "violeta", data.conversion_rate === null ? "—" : `${Number(data.conversion_rate)}%`,
              <>
                <div className="h-2 overflow-hidden rounded-full bg-violeta/20" aria-hidden>
                  <div className="h-full bg-violeta" style={{ width: `${Math.min(Number(data.conversion_rate ?? 0), 100)}%` }} />
                </div>
                <p className="mt-1 text-on-surface/75">{data.won} ganados · {data.lost} perdidos · meta 30%</p>
              </>, "/crm")}
            {kpi("Eventos del mes", "celebration", "rosa", data.events_month,
              <span className="text-on-surface/75">
                {Object.entries(data.events_month_by_type).map(([t, n]) => `${n} ${EVENT_TYPE_LABEL[t as EventType]?.toLowerCase() ?? "sin tipo"}`).join(" · ") || "Sin eventos este mes"}
              </span>)}
            {kpi("Ingresos por anticipos", "payments", "success", money(data.deposits_month),
              deltaPct === null
                ? <span className="text-on-surface/75">Sin anticipos el mes anterior</span>
                : <span className={deltaPct >= 0 ? "text-success" : "text-error"}>{deltaPct >= 0 ? "+" : ""}{deltaPct}% vs mes anterior</span>,
              "/cotizador")}
          </div>

          {data.waiting_advisor.length > 0 && (
            <section aria-label="Clientes que esperan asesor" className="mt-6 rounded-card bg-error-bg p-5">
              <h2 className="flex items-center gap-2 text-lg font-medium text-error"><span className="material-symbols-outlined text-error" aria-hidden>support_agent</span>Clientes que esperan asesor</h2>
              <p className="text-on-surface/75">Te escribieron por WhatsApp y el asistente ya no les contesta. Entra a la ficha y respóndeles.</p>
              <ul className="mt-3 flex flex-wrap gap-3">
                {data.waiting_advisor.map((l) => (
                  <li key={l.lead_id}>
                    <Link href={`/crm/${l.lead_id}`} className="flex min-h-touch items-center rounded-full border border-outline bg-surface px-4 font-medium transition hover:border-on-surface-variant">
                      {l.name}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {data.events_to_close.length > 0 && (
            <section aria-label="Eventos por cerrar" className="mt-6 rounded-card bg-ambar-bg p-5">
              <h2 className="flex items-center gap-2 text-lg font-medium text-ambar"><span className="material-symbols-outlined" aria-hidden>lock_clock</span>Eventos por cerrar</h2>
              <p className="text-on-surface/75">Ya pasó su fecha. Captura la asistencia y los consumos extra para cerrarlos.</p>
              <ul className="mt-3 flex flex-wrap gap-3">
                {data.events_to_close.map((e) => (
                  <li key={e.id}>
                    <Link href={`/eventos/${e.id}/cierre`} className="flex min-h-touch items-center rounded-full border border-outline bg-surface px-4 font-medium transition hover:border-on-surface-variant">
                      {e.title} · {shortDate(e.event_date)}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <div className="mt-6 grid grid-cols-12 gap-6">
            <section className="col-span-12 overflow-hidden rounded-card border border-outline bg-surface shadow-card xl:col-span-8" aria-label="Próximos eventos">
              <div className="border-b border-outline/60 px-6 py-4">
                <h2 className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xl font-medium">Próximos eventos <span className="whitespace-nowrap rounded-full bg-surface-high px-2.5 py-0.5 text-label font-semibold">{data.upcoming_total} confirmados</span></h2>
                <p className="text-on-surface-variant">
                  Eventos con anticipo cubierto.{data.upcoming_total > data.upcoming_events.length && ` Se muestran los siguientes ${data.upcoming_events.length}.`}
                </p>
              </div>
              <ul className="divide-y divide-outline/60">
                {data.upcoming_events.map((e) => {
                  const [ey, em, ed] = e.event_date.split("-");
                  return (
                    <li key={e.id} className="flex flex-wrap items-center gap-x-5 gap-y-3 px-6 py-4">
                      <div className={`w-16 shrink-0 rounded-control py-1.5 text-center ${e.event_type ? EVENT_TONE[e.event_type] : "bg-surface-high"}`}>
                        <p className="text-label">{MONTHS[Number(em) - 1].slice(0, 3)}</p>
                        <p className="text-2xl font-medium leading-tight tracking-tight">{Number(ed)}</p>
                        <p className="text-label">{ey}</p>
                      </div>
                      <div className="min-w-0 flex-1 basis-44">
                        <Link href={`/cotizador/${e.quotation_id}`} className="text-card hover:text-gold hover:underline">{e.title}</Link>
                        <p className="flex flex-wrap gap-x-4 text-on-surface-variant">
                          <span className="flex items-center gap-1"><span className="material-symbols-outlined text-base" aria-hidden>apartment</span>{e.location}</span>
                          {e.guests !== null && <span className="flex items-center gap-1"><span className="material-symbols-outlined text-base" aria-hidden>group</span>{e.guests} invitados</span>}
                          {e.event_type && <span>{EVENT_TYPE_LABEL[e.event_type]}</span>}
                        </p>
                      </div>
                      <span className={`whitespace-nowrap rounded-full px-3 py-1 text-label ${STATUS_STYLE[e.payment_status] ?? "bg-surface-high"}`}>{e.payment_status}</span>
                    </li>
                  );
                })}
                {data.upcoming_events.length === 0 && <li className="px-6 py-8 text-center text-on-surface-variant">Aún no hay eventos confirmados.</li>}
              </ul>
            </section>

            <section className="col-span-12 rounded-card border border-outline bg-surface p-6 shadow-card xl:col-span-4" aria-label="Pagos vencidos o próximos">
              <div className="flex items-start justify-between gap-2">
                <h2 className="text-xl font-medium">Pagos vencidos o próximos</h2>
                <span className="whitespace-nowrap rounded-full bg-error-bg px-3 py-0.5 text-label text-error">{data.payment_alerts.length} alertas</span>
              </div>
              <ul className="mt-4 space-y-3">
                {data.payment_alerts.map((a) => (
                  <li key={`${a.quotation_id}-${a.installment}`} className={`rounded-control p-4 ${a.overdue ? "bg-error-bg" : "bg-surface-low"}`}>
                    <div className="flex justify-between gap-2">
                      <p className="font-semibold">{a.event_title}</p>
                      <p className="whitespace-nowrap font-semibold">{cents(a.amount_due)}</p>
                    </div>
                    <p className="text-label text-on-surface-variant">
                      <Link href={`/cotizador/${a.quotation_id}`} className="hover:underline">{a.quote_number}</Link> · {a.installment}
                    </p>
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                      <span className={`whitespace-nowrap rounded-full px-2.5 py-1 text-label ${a.overdue ? "bg-surface text-error" : "bg-ambar-bg text-ambar"}`}>
                        {a.overdue ? `Venció hace ${a.days} ${a.days === 1 ? "día" : "días"}` : a.days === 0 ? "Vence hoy" : `Vence en ${a.days} ${a.days === 1 ? "día" : "días"}`} ({shortDate(a.due_date)})
                      </span>
                      <button type="button" disabled title="Todavía no disponible" className="cursor-not-allowed whitespace-nowrap rounded-control border border-outline px-2 py-1 text-label opacity-60">
                        Enviar recordatorio
                      </button>
                    </div>
                  </li>
                ))}
                {data.payment_alerts.length === 0 && <li className="text-on-surface-variant">Sin pagos vencidos ni próximos en 7 días.</li>}
              </ul>
            </section>
          </div>
        </>
      )}
    </main>
  );
}
