"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useConfirm } from "@/components/ConfirmDialog";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, EVENT_TYPE_LABEL, type EventStatus, type EventType, type QuotationStatus } from "@/lib/api";
import { eventPill } from "@/lib/event-tone";
import { cents, localToday } from "@/lib/format";

// Mockup A04 · Calendario (PLAN_FASE3 §8, Sprint 9). Datos del documento: eventos confirmados, apartados de 48 h y
// citas. Sin "Bloqueado / Mantenimiento" ni "Extender 24 h": no están en los documentos (registrado en DECISIONES).
type Entry = {
  kind: "EVENT" | "HOLD" | "APPOINTMENT"; id: string; status?: EventStatus; date: string; title?: string; time?: string; lead_id: string; lead_name: string;
  event_type?: EventType | null; guests?: number | null; quotation_id?: string | null; quotation_status?: QuotationStatus | null; total?: string | null; paid?: string;
  deposit_required?: string | null; deposit_percentage?: string; expires_at?: string; executive?: string | null;
};
type Loc = { id: string; name: string; banquet_capacity: number | null; cocktail_capacity: number | null; entries: Entry[] };
type Calendar = { month: string; today: string; hold_hours: number; locations: Loc[]; unassigned: Entry[] };
const NO_LOCATION = "sin-recinto";

const MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
const DAYS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
const DAY_WIDTH = 84; // px: cabe "Cita 17:00" completo
const LETTER = ["D", "L", "M", "M", "J", "V", "S"];

const shiftMonth = (month: string, delta: number) => {
  const [y, m] = month.split("-").map(Number);
  const d = new Date(Date.UTC(y, m - 1 + delta, 1));
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
};
const iso = (month: string, day: number) => `${month}-${String(day).padStart(2, "0")}`;
const weekday = (date: string) => new Date(`${date}T12:00:00`).getDay();
const longDate = (date: string) => {
  const [y, m, d] = date.split("-").map(Number);
  const w = DAYS[weekday(date)];
  return `${w[0].toUpperCase()}${w.slice(1)} ${d} de ${MONTHS[m - 1]} de ${y}`;
};
const hoursLeft = (expires: string) => Math.max(0, Math.ceil((new Date(expires).getTime() - Date.now()) / 3_600_000));

function Chip({ e, place, onClick }: { e: Entry; place?: string; onClick: () => void }) {
  const label = e.kind === "APPOINTMENT" ? [`Cita ${e.time}`, place].filter(Boolean).join(" · ") : e.kind === "EVENT" ? e.title : e.lead_name;
  const style = e.status === "CANCELLED" ? "border border-error/40 bg-surface text-error line-through" : e.kind === "EVENT" ? "bg-navy text-white" : e.kind === "HOLD" ? "bg-ambar-bg text-ambar ring-1 ring-inset ring-ambar/60" : "bg-rosa-bg text-rosa";
  return (
    <button type="button" onClick={onClick} title={e.status === "CANCELLED" ? `Cancelado: ${label}` : (label ?? "")}
      className={`flex w-full items-center gap-1 truncate rounded-control px-1.5 py-1 text-left text-label transition hover:brightness-95 ${style}`}>
      {e.kind === "EVENT" && e.status !== "CANCELLED" && <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-success-bg" aria-hidden />}
      {e.status === "CANCELLED" && <span className="sr-only">Cancelado: </span>}
      <span className="truncate">{label}</span>
    </button>
  );
}

export default function CalendarPage() {
  const router = useRouter();
  const [month, setMonth] = useState(() => localToday().slice(0, 7));
  const [view, setView] = useState<"salones" | "mes">("salones");
  const [data, setData] = useState<Calendar | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [ask, confirmDialog] = useConfirm();
  const detail = useRef<HTMLElement>(null);
  // en pantallas angostas el detalle del día queda debajo del calendario
  useEffect(() => {
    detail.current?.scrollIntoView({ block: "nearest" });
  }, [selected]);
  const pick = (date: string | null) => {
    if (date === selected) detail.current?.scrollIntoView({ block: "nearest" });
    setSelected(date);
  };

  const inFlight = useRef(false);
  const request = useRef(0); // al pasar meses rápido, la respuesta de un mes anterior puede llegar al final
  const load = useCallback(() => {
    const mine = ++request.current;
    setError("");
    api<Calendar>(`/calendar?month=${month}`).then((d) => mine === request.current && setData(d)).catch((e) => mine === request.current && setError(e.message));
  }, [month]);
  useEffect(load, [load]);

  const [y, m] = month.split("-").map(Number);
  const days = new Date(y, m, 0).getDate();
  // las citas sin recinto van en su propio renglón, que solo existe cuando hay alguna
  const rows = useMemo<Loc[]>(() => !data ? [] : data.unassigned.length === 0 ? data.locations
    : [...data.locations, { id: NO_LOCATION, name: "Sin recinto", banquet_capacity: null, cocktail_capacity: null, entries: data.unassigned }], [data]);
  const byDay = useMemo(() => {
    const map: Record<string, { loc: Loc; e: Entry }[]> = {};
    rows.forEach((loc) => loc.entries.forEach((e) => (map[e.date] ??= []).push({ loc, e })));
    return map;
  }, [rows]);

  // A04 sin cotización (MrM 14/11/2026): "Cotizar" abre A06 con el lead, la fecha y el recinto del apartado
  async function quote(hold: Entry, locationId: string) {
    if (inFlight.current) return;
    inFlight.current = true; // si sale bien se queda puesto: la pantalla ya va a la cotización
    try {
      const id = hold.quotation_id ?? (await api<{ id: string }>("/quotations", { method: "POST", body: JSON.stringify({ lead_id: hold.lead_id }) })).id;
      if (!hold.quotation_id) {
        await api(`/quotations/${id}`, { method: "PATCH", body: JSON.stringify({ event_date: hold.date, location_id: locationId, guest_count: hold.guests ?? undefined }) });
      }
      router.push(`/cotizador/${id}`);
    } catch (e) {
      inFlight.current = false;
      setError(e instanceof Error ? e.message : "No se pudo abrir el cotizador");
    }
  }

  async function release(hold: Entry) {
    if (!(await ask({ title: "Liberar fecha", message: `¿Liberar la fecha de ${hold.lead_name}? El recinto queda disponible para otros clientes.`, confirmLabel: "Liberar fecha" }))) return;
    try {
      await api(`/holds/${hold.id}/release`, { method: "POST" });
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo liberar la fecha");
    }
  }

  const legend = (
    <dl className="flex flex-wrap items-center gap-x-6 gap-y-2 text-on-surface-variant" aria-label="Leyenda">
      <dt className="text-label">Leyenda:</dt>
      <dd className="flex items-center gap-2"><span className="h-3.5 w-3.5 shrink-0 rounded border-2 border-ambar bg-ambar-bg" aria-hidden />Apartado tentativo {data ? `(con límite ${data.hold_hours} h)` : ""}</dd>
      <dd className="flex items-center gap-2"><span className="h-3.5 w-3.5 shrink-0 rounded bg-navy" aria-hidden />Confirmado (anticipo pagado)</dd>
      <dd className="flex items-center gap-2"><span className="h-3.5 w-3.5 shrink-0 rounded border border-error/60 bg-surface" aria-hidden /><span className="line-through">Cancelado</span> (no ocupa la fecha)</dd>
      <dd className="flex items-center gap-2"><span className="h-3.5 w-3.5 shrink-0 rounded bg-rosa" aria-hidden />Cita con cliente</dd>
      <dd className="flex items-center gap-2"><span className="h-3.5 w-3.5 shrink-0 rounded border border-outline bg-surface" aria-hidden />Disponible para cotizar</dd>
    </dl>
  );

  return (
    <main className="flex flex-1 flex-col gap-6 overflow-y-auto bg-background px-4 pb-10 pt-6 md:px-8 xl:flex-row">
      {confirmDialog}
      <section className="min-w-0 space-y-5 xl:flex-1">
        <header className="flex flex-wrap items-center gap-4 border-b border-outline pb-4">
          <h1 className="font-display text-[32px] leading-10 md:text-[40px] md:leading-[48px] text-on-surface">Disponibilidad de salones</h1>
          <div className="flex items-center">
            <button type="button" aria-label="Mes anterior" onClick={() => setMonth(shiftMonth(month, -1))} className="grid h-touch w-touch place-items-center rounded-full hover:bg-surface-high">
              <span className="material-symbols-outlined" aria-hidden>chevron_left</span>
            </button>
            <span className="min-w-40 text-center text-card capitalize" aria-live="polite">{MONTHS[m - 1]} {y}</span>
            <button type="button" aria-label="Mes siguiente" onClick={() => setMonth(shiftMonth(month, 1))} className="grid h-touch w-touch place-items-center rounded-full hover:bg-surface-high">
              <span className="material-symbols-outlined" aria-hidden>chevron_right</span>
            </button>
          </div>
          <button type="button" onClick={() => { setMonth(localToday().slice(0, 7)); pick(data?.today ?? null); }}
            className="rounded-full border border-outline bg-surface px-4 py-2 font-medium hover:bg-surface-low">Hoy</button>
          <div role="tablist" aria-label="Vista" className="ml-auto flex rounded-control bg-surface-high p-1">
            {(["salones", "mes"] as const).map((v) => (
              <button key={v} role="tab" aria-selected={view === v} type="button" onClick={() => setView(v)}
                className={`whitespace-nowrap rounded-md px-4 py-1.5 font-medium transition ${view === v ? "bg-surface text-on-surface shadow-card" : "text-on-surface-variant hover:text-on-surface"}`}>
                Vista {v}
              </button>
            ))}
          </div>
        </header>
        {legend}
        {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
        {!data ? (error
          ? <button type="button" onClick={load} className="rounded-full border border-outline bg-surface px-4 py-2 font-medium hover:bg-surface-low">Reintentar</button>
          : <p className="text-on-surface-variant">Cargando…</p>
        ) : rows.length === 0 ? (
          <p className="rounded-card border border-outline bg-surface p-6 text-on-surface-variant">Registra tus recintos para ver su disponibilidad.</p>
        ) : view === "salones" ? (
          <div className="overflow-x-auto rounded-card border border-outline bg-surface shadow-card">
            <table className="table-fixed border-collapse" style={{ width: 224 + days * DAY_WIDTH }} aria-label={`Disponibilidad por recinto, ${MONTHS[m - 1]} ${y}`}>
              <thead>
                <tr>
                  <th scope="col" className="sticky left-0 z-10 w-56 bg-surface px-4 py-3 text-left text-label">Recinto / Salón</th>
                  {Array.from({ length: days }, (_, i) => {
                    const date = iso(month, i + 1);
                    const weekend = [0, 5, 6].includes(weekday(date));
                    return (
                      <th key={date} scope="col" className={`border-l border-outline/50 px-1 py-2 text-center text-label ${weekend ? "bg-surface-low" : ""} ${date === data.today ? "text-gold" : ""}`}>
                        {LETTER[weekday(date)]}<br />{i + 1}
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>
                {rows.map((loc) => (
                  <tr key={loc.id} className="border-t border-outline">
                    <th scope="row" className="sticky left-0 z-10 bg-surface px-4 py-4 text-left align-top font-normal">
                      <p className="text-card text-on-surface">{loc.name}</p>
                      {loc.banquet_capacity && (
                        <p className="flex items-center gap-1 text-on-surface-variant"><span className="material-symbols-outlined text-base" aria-hidden>group</span>Capacidad: {loc.banquet_capacity} pax</p>
                      )}
                    </th>
                    {Array.from({ length: days }, (_, i) => {
                      const date = iso(month, i + 1);
                      const entries = loc.entries.filter((e) => e.date === date);
                      return (
                        <td key={date} className={`border-l border-outline/50 p-1 align-top ${selected === date ? "bg-gold-soft/25" : [0, 5, 6].includes(weekday(date)) ? "bg-surface-low" : ""}`}>
                          <div className="flex min-h-14 flex-col gap-1">
                            {entries.map((e) => <Chip key={e.id} e={e} onClick={() => pick(date)} />)}
                            {entries.length === 0 && (
                              <button type="button" aria-label={`${loc.name}, ${longDate(date)}`} onClick={() => pick(date)} className="h-12 w-full rounded-control hover:bg-surface-low" />
                            )}
                          </div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="overflow-x-auto rounded-card border border-outline bg-surface shadow-card">
            <div className="grid min-w-[700px] grid-cols-7" role="grid" aria-label={`Mes de ${MONTHS[m - 1]}`}>
              {LETTER.map((l, i) => <div key={i} className="bg-surface-low py-2 text-center text-label">{l}</div>)}
              {Array.from({ length: weekday(iso(month, 1)) }, (_, i) => <div key={`v${i}`} className="border-t border-outline/50 bg-surface-low/50" />)}
              {Array.from({ length: days }, (_, i) => {
                const date = iso(month, i + 1);
                return (
                  <div key={date} role="gridcell" className={`min-h-28 min-w-0 border-l border-t border-outline/50 p-1.5 ${selected === date ? "bg-gold-soft/25" : ""}`}>
                    <button type="button" onClick={() => pick(date)} aria-label={longDate(date)}
                      className={`mb-1 rounded-full px-2 text-label ${date === data.today ? "bg-navy text-white" : "text-on-surface-variant"}`}>{i + 1}</button>
                    <div className="flex flex-col gap-1">
                      {(byDay[date] ?? []).map(({ loc, e }) => <Chip key={e.id} e={{ ...e, title: `${loc.name} · ${e.title ?? e.lead_name}` }} place={loc.id === NO_LOCATION ? loc.name : undefined} onClick={() => pick(date)} />)}
                    </div>
                  </div>
                );
              })}
              {Array.from({ length: 6 - weekday(iso(month, days)) }, (_, i) => <div key={`f${i}`} className={`border-t border-outline/50 bg-surface-low/50 ${i === 0 ? "border-l" : ""}`} />)}
            </div>
          </div>
        )}
      </section>

      {data && selected && (
        <aside ref={detail} className="w-full shrink-0 space-y-4 xl:sticky xl:top-4 xl:w-96 xl:self-start" aria-label="Detalle del día">
          <div className="flex items-start justify-between gap-2">
            <div>
              {[0, 5, 6].includes(weekday(selected)) && <span className="rounded-full bg-gold-soft px-3 py-1 text-label text-gold-ink">Fin de semana</span>}
              <h2 className="mt-2 font-display text-2xl text-on-surface">{longDate(selected)}</h2>
              <p className="text-on-surface-variant">{data.locations.length} salones en este corte</p>
            </div>
            <button type="button" aria-label="Cerrar detalle" onClick={() => setSelected(null)} className="rounded-control p-1 hover:bg-surface-low">
              <span className="material-symbols-outlined" aria-hidden>close</span>
            </button>
          </div>
          {rows.map((loc) => {
            const entries = loc.entries.filter((e) => e.date === selected);
            const unassigned = loc.id === NO_LOCATION; // no es un salón: ni "Disponible" ni se muestra vacío
            if (unassigned && entries.length === 0) return null;
            const hold = entries.find((e) => e.kind === "HOLD");
            const event = entries.find((e) => e.kind === "EVENT" && e.status !== "CANCELLED");
            const status = event ? [event.status === "CLOSED" ? "Cerrado" : "Confirmado", "bg-navy text-white"] : hold ? ["Apartado tentativo", "bg-ambar-bg text-ambar"] : ["Disponible", "bg-success-bg text-success"];
            const main = event ?? hold;
            return (
              <article key={loc.id} aria-label={loc.name} className={`space-y-3 rounded-card bg-surface p-5 shadow-card ${hold && !event ? "border-2 border-ambar/50" : "border border-outline"}`}>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-card text-on-surface">{loc.name}</h3>
                    {loc.banquet_capacity && <p className="text-on-surface-variant">Capacidad: {loc.banquet_capacity} pax</p>}
                  </div>
                  {!unassigned && <span className={`whitespace-nowrap rounded-full px-3 py-1 text-label ${status[1]}`}>{status[0]}</span>}
                </div>
                {main && (
                  <div className="space-y-3 border-t border-outline pt-3">
                    <p className="text-label text-on-surface-variant">Titulares del evento</p>
                    <Link href={`/crm/${main.lead_id}`} className="block text-card text-on-surface hover:underline">{main.lead_name}</Link>
                    <p className="text-on-surface-variant">
                      {main.event_type && <span className={`mr-2 ${eventPill(main.event_type)}`}>{EVENT_TYPE_LABEL[main.event_type]}</span>}
                      {main.guests ? `${main.guests} invitados` : ""}
                    </p>
                    {hold && !event && (
                      <>
                        <div className="flex gap-2 rounded-control bg-ambar-bg p-3">
                          <span className="material-symbols-outlined text-ambar" aria-hidden>schedule</span>
                          <p><strong className="text-ambar">Faltan {hoursLeft(hold.expires_at!)} h para expirar</strong><br />
                            <span className="text-on-surface/75">Regla comercial: sin anticipo, la fecha se libera sola.</span></p>
                        </div>
                        <div className="grid grid-cols-2 gap-2">
                          {Number(hold.total ?? 0) > 0 ? (
                            <div className="rounded-control bg-surface-low p-3">
                              <p className="text-label text-on-surface-variant">Anticipo requerido ({Number(hold.deposit_percentage)}%)</p>
                              <p className="text-card">{cents(hold.deposit_required)}</p>
                              <p className="text-label text-on-surface-variant">Sobre total de {cents(hold.total)}</p>
                            </div>
                          ) : (
                            <div className="space-y-2 rounded-control bg-surface-low p-3">
                              <p className="font-medium text-on-surface">Sin cotización todavía</p>
                              <button type="button" onClick={() => quote(hold, loc.id)} className="rounded-full bg-gold px-3 py-1.5 font-medium text-white hover:bg-gold-ink">
                                Cotizar
                              </button>
                            </div>
                          )}
                          <div className="rounded-control bg-surface-low p-3">
                            <p className="text-label text-on-surface-variant">Ejecutivo a cargo</p>
                            <p className="font-medium">{hold.executive ?? "Sin asignar"}</p>
                          </div>
                        </div>
                        {hold.quotation_id && Number(hold.total ?? 0) > 0 && (
                          <>
                            {hold.quotation_status !== "ACCEPTED" && <p className="text-on-surface-variant">El anticipo se registra cuando el cliente acepta la propuesta.</p>}
                            <Link href={`/cotizador/${hold.quotation_id}`} className="flex h-touch items-center justify-center gap-2 rounded-full bg-gold font-medium text-white hover:bg-gold-ink">
                              <span className="material-symbols-outlined" aria-hidden>task_alt</span>
                              {hold.quotation_status === "ACCEPTED" ? "Registrar anticipo y confirmar" : "Abrir la cotización"}
                            </Link>
                          </>
                        )}
                        <button type="button" onClick={() => release(hold)} className="flex h-touch w-full items-center justify-center gap-2 rounded-full border border-error/40 font-medium text-error hover:bg-error-bg">
                          <span className="material-symbols-outlined" aria-hidden>cancel</span>Liberar fecha
                        </button>
                      </>
                    )}
                    {event && <p className="rounded-control bg-surface-low p-3"><strong><Link href={`/eventos/${event.id}`} className="hover:underline">{event.title}</Link></strong><br />Pagado: {cents(event.paid)} de {cents(event.total)}</p>}
                  </div>
                )}
                {entries.filter((e) => e.status === "CANCELLED").map((c) => (
                  <p key={c.id} className="flex items-center gap-2 text-error">
                    <span className="material-symbols-outlined text-base" aria-hidden>event_busy</span>
                    <span>Cancelado: <Link href={`/eventos/${c.id}/cierre`} className="line-through">{c.title}</Link></span>
                  </p>
                ))}
                {entries.filter((e) => e.kind === "APPOINTMENT").map((a) => (
                  <p key={a.id} className="flex items-center gap-2 text-on-surface-variant"><span className="material-symbols-outlined text-base" aria-hidden>event</span>{a.time} · {a.title} · {a.lead_name}</p>
                ))}
              </article>
            );
          })}
        </aside>
      )}
    </main>
  );
}
