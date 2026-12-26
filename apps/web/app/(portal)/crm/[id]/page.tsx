"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { DuplicatesWarning, inputCls, leadChanges, LeadFormFields } from "@/components/LeadForm";
import { useConfirm } from "@/components/ConfirmDialog";
import { LEADS_CHANGED } from "@/components/NewLeadDialog";
import LeadConversation from "@/components/LeadConversation";
import { usePortal } from "@/components/PortalContext";
import {
  api, APPOINTMENT_STATUS_LABEL, EVENT_STATUS_CLS, EVENT_STATUS_LABEL, EVENT_TYPE_LABEL, leadName, SOURCE_ICON, SOURCE_LABEL, STAGES,
  QUOTATION_STATUS_LABEL,
  type Activity, type Appointment, type AppointmentStatus, type CatalogItem, type EventStatus, type Lead, type LeadRef, type LeadWrite,
  type QuotationSummary, type Stage, type User,
} from "@/lib/api";
import { cents, dateTime, money, salonLocalToIso, shortDate } from "@/lib/format";

const EVENT_ICON: Record<EventStatus, string> = { CONFIRMED: "verified", CLOSED: "task_alt", CANCELLED: "event_busy" };

// Cotizaciones del lead (A03 "Cotizaciones vinculadas") · Sprint 3
function LinkedQuotations({ leadId, readOnly, onError, userName }: {
  leadId: string; readOnly: boolean; onError: (m: string) => void; userName: (uid: string | null) => string | undefined;
}) {
  const router = useRouter();
  const [quotes, setQuotes] = useState<QuotationSummary[]>([]);
  const [failed, setFailed] = useState(false);
  const inFlight = useRef(false);
  const load = useCallback(() => {
    api<QuotationSummary[]>(`/quotations?lead_id=${leadId}`).then((x) => (setQuotes(x), setFailed(false))).catch(() => setFailed(true));
  }, [leadId]);
  useEffect(load, [load]);

  async function create() {
    if (inFlight.current) return;
    inFlight.current = true; // si sale bien se queda puesto: la pantalla ya va a la cotización
    try {
      const q = await api<QuotationSummary>("/quotations", { method: "POST", body: JSON.stringify({ lead_id: leadId }) });
      router.push(`/cotizador/${q.id}`);
    } catch (e) {
      inFlight.current = false;
      onError(e instanceof Error ? e.message : "No se pudo crear la cotización");
    }
  }

  return (
    <section className="rounded-card border border-outline bg-surface p-5 shadow-card" aria-label="Cotizaciones vinculadas">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <h2 className="flex items-center gap-2 text-card"><span className="material-symbols-outlined text-gold" aria-hidden>receipt_long</span>Cotizaciones vinculadas</h2>
        {!readOnly && <button type="button" onClick={create} className="whitespace-nowrap font-semibold text-gold hover:underline">+ Nueva cotización</button>}
      </div>
      {failed && <LoadFailed message="No se pudieron cargar las cotizaciones." onRetry={load} />}
      <ul className="mt-3 space-y-2">
        {quotes.map((q) => (
          <li key={q.id} className="flex items-center justify-between gap-3 rounded-control border border-outline/70 bg-surface-low p-3">
            <div className="min-w-0">
              <Link href={`/cotizador/${q.id}`} className="font-bold text-gold hover:underline">{q.quote_number}</Link>
              <p className="text-label text-on-surface-variant">
                {QUOTATION_STATUS_LABEL[q.status]}{q.valid_until ? ` · Vigencia: ${shortDate(q.valid_until)}` : ""}
              </p>
              {q.acceptance && (
                <p className="text-label text-on-surface-variant" data-testid="quotation-acceptance">
                  {q.acceptance.by === "ONLINE" ? "Aceptó el cliente en línea, desde su enlace" : `Aceptó ${userName(q.acceptance.user_id) ?? "un usuario del salón"} en el portal`}
                  {q.acceptance.ip ? ` · IP ${q.acceptance.ip}` : ""}
                  {q.acceptance.user_agent ? <span className="block truncate" title={q.acceptance.user_agent}>Navegador: {q.acceptance.user_agent}</span> : null}
                </p>
              )}
              {q.date_held_by_other && (
                <p role="alert" className="mt-1 flex items-center gap-1 rounded-control bg-error-bg px-2 py-1 text-label text-error">
                  <span className="material-symbols-outlined text-base" aria-hidden>event_busy</span>
                  La fecha ya no está disponible: la tiene otro prospecto. Contacta al cliente para ofrecerle opciones.
                </p>
              )}
            </div>
            <span className="whitespace-nowrap font-bold">{cents(q.total)}</span>
          </li>
        ))}
        {!failed && quotes.length === 0 && <li className="text-on-surface-variant">Sin cotizaciones todavía.</li>}
      </ul>
    </section>
  );
}

// Mockup A03 · Ficha del lead · SRS §4 LEADS · Operativo §2.1 (citas) · DEC (bitácora, archivado, E.164)
export default function LeadPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { isAdmin, locations } = usePortal();
  const [lead, setLead] = useState<Lead | null>(null);
  const [error, setError] = useState("");
  const [users, setUsers] = useState<User[]>([]);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [activity, setActivity] = useState<Activity[]>([]);
  const [failed, setFailed] = useState({ appointments: false, activity: false });
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [editing, setEditing] = useState<Lead | null>(null); // el lead como estaba al abrir «Editar datos»
  const [duplicates, setDuplicates] = useState<LeadRef[]>([]);
  const [notice, setNotice] = useState("");
  const [ask, confirmDialog] = useConfirm();

  const load = useCallback(() => {
    api<Lead>(`/crm/leads/${id}`).then(setLead).catch((e) => setError(e.message));
    const mark = (list: "appointments" | "activity", value: boolean) => setFailed((f) => ({ ...f, [list]: value }));
    api<Appointment[]>(`/crm/leads/${id}/appointments`).then((x) => (setAppointments(x), mark("appointments", false))).catch(() => mark("appointments", true));
    api<Activity[]>(`/crm/leads/${id}/activity`).then((x) => (setActivity(x), mark("activity", false))).catch(() => mark("activity", true));
  }, [id]);

  useEffect(() => {
    load();
    api<User[]>("/users").then(setUsers).catch(() => {});
    api<CatalogItem[]>("/catalog/items").then(setCatalog).catch(() => {});
  }, [load]);

  if (error) return <main className="p-4 md:p-8"><p role="alert" className="rounded-card bg-error-bg p-4 text-error">{error}</p></main>;
  if (!lead) return <main className="p-4 md:p-8 text-on-surface-variant">Cargando ficha…</main>;

  const archived = lead.archived_at !== null;
  const userName = (uid: string | null) => users.find((u) => u.id === uid)?.full_name;
  const locationName = (lid: string | null) => locations.find((l) => l.id === lid)?.name;
  const stage = STAGES.find((s) => s.id === lead.stage)!;
  const { event, deposit_quotation_id: depositId } = lead;
  const confirmed = event?.status === "CONFIRMED";
  const selectedItems = (lead.ambiance_preferences?.selected_decoration_ids ?? []).map((sid) => catalog.find((c) => c.id === sid) ?? sid);

  const refresh = () => {
    load();
    window.dispatchEvent(new Event(LEADS_CHANGED));
  };

  async function changeStage(next: Stage) {
    try {
      setLead(await api<Lead>(`/crm/leads/${id}/stage`, { method: "PATCH", body: JSON.stringify({ stage: next }) }));
      refresh();
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "No se pudo cambiar la etapa");
    }
  }

  async function saveEdit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    try {
      const saved = await api<LeadWrite>(`/crm/leads/${id}`, { method: "PATCH", body: JSON.stringify(leadChanges(e.currentTarget, editing!)) });
      setNotice("");
      setDuplicates(saved.possible_duplicates);
      setEditing(null);
      refresh();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "No se pudo guardar");
    }
  }

  async function archive() {
    if (!(await ask({ title: "Archivar lead", message: `¿Archivar a ${leadName(lead!)}? Saldrá del Kanban, pero su historial se conserva.`, confirmLabel: "Archivar" }))) return;
    try {
      await api(`/crm/leads/${id}`, { method: "DELETE" });
      window.dispatchEvent(new Event(LEADS_CHANGED));
      router.push("/crm");
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "No se pudo archivar");
    }
  }

  const tile = (label: string, value: React.ReactNode, sub?: React.ReactNode) => (
    <div className="rounded-card border border-outline/70 bg-surface p-4">
      <p className="text-label uppercase tracking-wider text-on-surface-variant">{label}</p>
      <div className="mt-1 text-card text-on-surface">{value}</div>
      {sub && <p className="text-label font-medium text-on-surface-variant">{sub}</p>}
    </div>
  );
  const card = "rounded-card border border-outline bg-surface shadow-card";

  return (
    <main className="flex-1 overflow-y-auto bg-background px-4 pb-10 pt-6 md:px-8">
      {confirmDialog}
      <nav aria-label="Ruta" className="flex flex-wrap items-center gap-2 text-on-surface-variant">
        <Link href="/crm" className="hover:text-gold hover:underline">CRM de Leads</Link>
        <span aria-hidden>/</span>
        <span className="rounded-control border border-outline bg-surface px-2 py-0.5 text-on-surface [overflow-wrap:anywhere]">{leadName(lead)}</span>
      </nav>

      <div className="mt-3 flex flex-wrap items-start justify-between gap-4 border-b border-outline/60 pb-5">
        <div className="flex min-w-0 flex-wrap items-center gap-4">
          <h1 className="min-w-0 [overflow-wrap:anywhere] font-display text-[32px] leading-10 md:text-[40px] md:leading-[48px] text-on-surface">{leadName(lead)}</h1>
          {lead.score !== null && (
            <span className="flex items-center gap-1 rounded-full bg-gold-soft px-3 py-1 font-semibold text-gold-ink">
              <span className="material-symbols-outlined text-base" aria-hidden>star</span>
              {lead.score} pts
            </span>
          )}
        </div>
        <div className="flex flex-wrap gap-3">
          {isAdmin && !archived && (
            <button type="button" onClick={archive} className="flex h-11 items-center gap-2 rounded-control border border-outline bg-surface px-4 font-semibold hover:bg-surface-low">
              <span className="material-symbols-outlined" aria-hidden>archive</span>
              Archivar
            </button>
          )}
          {confirmed && isAdmin && <HostAccess lead={lead} ask={ask} onNotice={setNotice} onChanged={refresh} />}
          {event && (
            <Link href={`/eventos/${event.id}/cierre`} className={`flex h-11 items-center gap-2 rounded-control px-5 font-semibold hover:underline ${EVENT_STATUS_CLS[event.status]}`}>
              <span className="material-symbols-outlined" aria-hidden>{EVENT_ICON[event.status]}</span>
              Evento {EVENT_STATUS_LABEL[event.status].toLowerCase()}
            </Link>
          )}
          {!confirmed && depositId ? (
            // Operativo §2.3 · P-16: el anticipo se registra sobre la cotización aceptada
            <Link href={`/cotizador/${depositId}`} className="flex h-11 items-center gap-2 rounded-control bg-gold px-5 font-semibold text-white hover:bg-gold-ink">
              <span className="material-symbols-outlined" aria-hidden>payments</span>Registrar anticipo
            </Link>
          ) : !event && (
            <button type="button" disabled title="Primero registra la aceptación de una cotización enviada" className="flex h-11 cursor-not-allowed items-center gap-2 rounded-control bg-gold px-5 font-semibold text-white opacity-50">
              <span className="material-symbols-outlined" aria-hidden>payments</span>Registrar anticipo
            </button>
          )}
        </div>
      </div>

      {archived && (
        <p role="status" className="mt-4 rounded-card border border-outline bg-surface-high p-3 font-semibold">
          Lead archivado el {dateTime(lead.archived_at!)}. Se conserva su historial; solo se puede consultar.
        </p>
      )}
      {confirmed && !archived && <SamePerson lead={lead} ask={ask} onDone={(m) => { setNotice(m); refresh(); }} />}
      {duplicates.length > 0 && <div className="mt-4"><DuplicatesWarning duplicates={duplicates} /></div>}

      <div className="mt-6 grid grid-cols-12 gap-6">
        {/* Columna A: expediente comercial */}
        <div className="col-span-12 min-w-0 space-y-6 xl:col-span-5">
          <section className={card} aria-label="Expediente">
            <div className="flex flex-wrap items-center gap-2 border-b border-outline/60 bg-surface-low px-5 py-3">
              {lead.event_type && <span className="rounded px-2 py-0.5 text-label bg-gold-soft/40 text-gold-ink">{EVENT_TYPE_LABEL[lead.event_type]}</span>}
              <span className="flex items-center gap-1.5 rounded bg-surface px-2 py-0.5 text-label">
                <span className={`h-2 w-2 rounded-full ${stage.dot}`} />{stage.label}
              </span>
              <label className="ml-auto flex items-center gap-2 text-label text-on-surface-variant">
                Etapa:
                <select
                  value={lead.stage}
                  disabled={archived || lead.stage === "WON"}
                  title={lead.stage === "WON" ? "Un lead ganado ya es un evento confirmado" : undefined}
                  onChange={(e) => changeStage(e.target.value as Stage)}
                  className="h-9 rounded-control border border-outline bg-surface px-2 font-semibold text-on-surface"
                >
                  {STAGES.map((s, i) => (
                    <option key={s.id} value={s.id} disabled={s.id === "WON" && lead.stage !== "WON"}>{i + 1}. {s.label}</option>
                  ))}
                </select>
              </label>
            </div>

            {editing ? (
              <form onSubmit={saveEdit} className="space-y-4 p-5">
                <LeadFormFields lead={editing} users={users} />
                <div className="flex justify-end gap-3">
                  <button type="button" onClick={() => setEditing(null)} className="h-10 rounded-control border border-outline px-4 font-semibold hover:bg-surface-low">Cancelar</button>
                  <button className="h-10 rounded-control bg-gold px-5 font-semibold text-white hover:bg-gold-ink">Guardar cambios</button>
                </div>
              </form>
            ) : (
              <div className="space-y-4 p-5">
                <div className="flex items-start gap-3 rounded-card border border-outline/70 bg-surface-low p-4">
                  <span className="material-symbols-outlined text-gold" aria-hidden>insights</span>
                  <div className="flex-1">
                    <p className="flex justify-between font-bold">
                      Calificación del lead <span className="text-gold">{lead.score ?? "—"} / 100</span>
                    </p>
                    <p className="text-label font-medium text-on-surface-variant">Puntuación manual; el cálculo automático llega cuando se definan sus criterios.</p>
                  </div>
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  {tile("Fecha tentativa", lead.tentative_date ? shortDate(lead.tentative_date) : "Sin definir")}
                  {tile("Invitados", lead.guest_count !== null ? `${lead.guest_count} invitados` : "Sin definir")}
                </div>
                {tile("Recinto preferido", locationName(lead.preferred_location_id) ?? "Sin definir", "La disponibilidad de la fecha se valida al apartarla")}
                <div className="grid gap-4 sm:grid-cols-2">
                  {tile("Presupuesto estimado", lead.budget ? <span className="text-gold">{money(lead.budget)}</span> : "Sin definir")}
                  {tile(
                    "Canal de origen",
                    lead.source ? (
                      <span className="flex items-center gap-1.5">
                        <span className="material-symbols-outlined text-lg" aria-hidden>{SOURCE_ICON[lead.source]}</span>
                        {SOURCE_LABEL[lead.source]}
                      </span>
                    ) : "Sin definir",
                  )}
                </div>
                <dl className="divide-y divide-outline/60 border-t border-outline/60">
                  {[
                    ["badge", "Ejecutivo asignado", userName(lead.assigned_user_id) ?? "Sin asignar"],
                    ["call", "Teléfono (E.164)", lead.phone ?? "WhatsApp no lo muestra"],
                    ["mail", "Correo electrónico", lead.email ?? "—"],
                    ["assignment", "Próxima acción", lead.next_action ?? "—"],
                  ].map(([icon, label, value]) => (
                    <div key={label} className="flex items-center justify-between gap-4 py-3">
                      <dt className="flex items-center gap-2 text-on-surface-variant">
                        <span className="material-symbols-outlined text-lg" aria-hidden>{icon}</span>{label}
                      </dt>
                      <dd className="min-w-0 break-words text-right font-semibold">{value}</dd>
                    </div>
                  ))}
                </dl>
                {!archived && (
                  <button type="button" onClick={() => setEditing(lead)} className="flex h-10 w-full items-center justify-center gap-2 rounded-control border border-outline font-semibold hover:bg-surface-low">
                    <span className="material-symbols-outlined text-lg" aria-hidden>edit</span>
                    Editar datos
                  </button>
                )}
              </div>
            )}
          </section>

          <Appointments leadId={id} appointments={appointments} failed={failed.appointments} onRetry={load} readOnly={archived} onChanged={refresh} onError={setNotice} />

          <LinkedQuotations leadId={id} readOnly={archived} onError={setNotice} userName={userName} />

          <section className={`${card} p-5`} aria-label="Montajes de catálogo seleccionados">
            <h2 className="flex items-center gap-2 text-card"><span className="material-symbols-outlined text-gold" aria-hidden>photo_library</span>Montajes de catálogo seleccionados</h2>
            {selectedItems.length === 0 ? (
              <p className="mt-3 text-on-surface-variant">Sin selección de ambientación todavía (preferencias del lead).</p>
            ) : (
              <ul className="mt-3 space-y-2">
                {selectedItems.map((it) => (
                  <li key={typeof it === "string" ? it : it.id} className="rounded-control bg-surface-low px-3 py-2">
                    {typeof it === "string" ? `Insumo ${it} (no está en el catálogo)` : `${it.item_name} · ${it.sku}`}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className={`${card} p-5`} aria-label="Bitácora de actividad">
            <h2 className="flex items-center gap-2 text-card"><span className="material-symbols-outlined text-gold" aria-hidden>history</span>Bitácora de actividad</h2>
            {failed.activity && <LoadFailed message="No se pudo cargar la bitácora." onRetry={load} />}
            <ol className="mt-3 space-y-3 border-l-2 border-outline pl-4">
              {activity.map((a) => (
                <li key={a.id}>
                  <p className="font-semibold">{userName(a.user_id) ?? "Sistema"} · {a.description}</p>
                  <p className="text-label text-on-surface-variant">{dateTime(a.created_at)}</p>
                </li>
              ))}
              {!failed.activity && activity.length === 0 && <li className="text-on-surface-variant">Sin actividad registrada.</li>}
            </ol>
          </section>
        </div>

        {/* Columna B: conversación de WhatsApp (Sprint 10) */}
        <LeadConversation leadId={lead.id} leadName={leadName(lead)} phone={lead.phone} readOnly={archived} />
      </div>

      {notice && (
        <div role="status" className="fixed bottom-6 right-6 z-40 max-w-sm rounded-card bg-navy px-4 py-3 text-white shadow-card">
          {notice}
          <button className="ml-3 underline" onClick={() => setNotice("")}>Cerrar</button>
        </div>
      )}
    </main>
  );
}

function LoadFailed({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <p role="alert" className="mt-3 rounded-control bg-error-bg px-3 py-2 text-error">
      {message} <button type="button" onClick={onRetry} className="font-semibold underline">Reintentar</button>
    </p>
  );
}

// Citas y degustaciones · Operativo §2.1 · DEC APPOINTMENTS
function Appointments(props: { leadId: string; appointments: Appointment[]; failed: boolean; onRetry: () => void; readOnly: boolean; onChanged: () => void; onError: (m: string) => void }) {
  const { locations } = usePortal();
  const [adding, setAdding] = useState(false);
  const [rescheduling, setRescheduling] = useState<string | null>(null);
  const base = `/crm/leads/${props.leadId}/appointments`;
  const inFlight = useRef(false);

  async function send(path: string, method: string, body: object) {
    try {
      await api(path, { method, body: JSON.stringify(body) });
      props.onChanged();
      return true;
    } catch (e) {
      props.onError(e instanceof Error ? e.message : "No se pudo guardar la cita");
      return false;
    }
  }

  async function onAdd(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (inFlight.current) return;
    inFlight.current = true;
    const f = new FormData(e.currentTarget);
    const ok = await send(base, "POST", {
      title: String(f.get("title")).trim(),
      scheduled_at: salonLocalToIso(String(f.get("scheduled_at"))),
      location_id: String(f.get("location_id")) || null,
    });
    inFlight.current = false;
    if (ok) setAdding(false);
  }

  const badge: Record<AppointmentStatus, string> = {
    SCHEDULED: "bg-surface-high text-on-surface", CONFIRMED: "bg-navy text-white", DONE: "bg-success-bg text-success", CANCELLED: "bg-error-bg text-error",
  };

  return (
    <section className="rounded-card border border-outline bg-surface p-5 shadow-card" aria-label="Citas y degustaciones">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <h2 className="flex items-center gap-2 text-card"><span className="material-symbols-outlined text-gold" aria-hidden>event_available</span>Citas y degustaciones</h2>
        {!props.readOnly && !adding && (
          <button type="button" onClick={() => setAdding(true)} className="whitespace-nowrap font-semibold text-gold hover:underline">+ Agendar</button>
        )}
      </div>

      {adding && (
        <form onSubmit={onAdd} className="mt-3 grid gap-3 rounded-card bg-surface-low p-4 sm:grid-cols-2">
          <label className="space-y-1 sm:col-span-2"><span className="text-label text-on-surface-variant">Título *</span>
            <input name="title" required maxLength={200} placeholder="Recorrido de salón y degustación" className={inputCls} /></label>
          <label className="space-y-1"><span className="text-label text-on-surface-variant">Fecha y hora *</span>
            <input name="scheduled_at" type="datetime-local" required className={inputCls} /></label>
          <label className="space-y-1"><span className="text-label text-on-surface-variant">Recinto</span>
            <select name="location_id" defaultValue="" className={inputCls}>
              <option value="">Sin recinto</option>
              {locations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
            </select></label>
          <div className="flex justify-end gap-2 sm:col-span-2">
            <button type="button" onClick={() => setAdding(false)} className="h-10 rounded-control border border-outline px-4 font-semibold">Cancelar</button>
            <button className="h-10 rounded-control bg-gold px-4 font-semibold text-white hover:bg-gold-ink">Agendar cita</button>
          </div>
        </form>
      )}

      {props.failed && <LoadFailed message="No se pudieron cargar las citas." onRetry={props.onRetry} />}
      <ul className="mt-3 space-y-3">
        {props.appointments.map((a) => (
          <li key={a.id} className="rounded-card border border-outline/70 bg-surface-low p-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <span className={`rounded px-2 py-0.5 text-label ${badge[a.status]}`}>{APPOINTMENT_STATUS_LABEL[a.status]}</span>
                <p className="mt-1.5 font-bold">{a.title}</p>
                <p className="flex items-center gap-1 text-on-surface-variant">
                  <span className="material-symbols-outlined text-base" aria-hidden>schedule</span>{dateTime(a.scheduled_at)}
                  {a.location_id && ` · ${locations.find((l) => l.id === a.location_id)?.name ?? ""}`}
                </p>
              </div>
              {!props.readOnly && (
                <div className="flex flex-col items-end gap-2">
                  <select
                    aria-label={`Estado de ${a.title}`}
                    value={a.status}
                    onChange={(e) => send(`${base}/${a.id}`, "PATCH", { status: e.target.value })}
                    className="h-8 rounded-control border border-outline bg-surface px-2 text-label"
                  >
                    {Object.entries(APPOINTMENT_STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </select>
                  <button type="button" onClick={() => setRescheduling(a.id)} className="text-label font-semibold text-gold hover:underline">Reagendar</button>
                </div>
              )}
            </div>
            {rescheduling === a.id && (
              <form
                className="mt-3 flex flex-wrap gap-2 sm:flex-nowrap"
                onSubmit={async (e) => {
                  e.preventDefault();
                  const v = String(new FormData(e.currentTarget).get("when"));
                  if (await send(`${base}/${a.id}`, "PATCH", { scheduled_at: salonLocalToIso(v) })) setRescheduling(null);
                }}
              >
                <input name="when" type="datetime-local" required aria-label="Nueva fecha y hora" className={inputCls} />
                <button className="h-10 rounded-control bg-gold px-3 font-semibold text-white">Guardar</button>
                <button type="button" onClick={() => setRescheduling(null)} className="h-10 rounded-control border border-outline px-3">Cancelar</button>
              </form>
            )}
          </li>
        ))}
        {!props.failed && props.appointments.length === 0 && !adding && <li className="text-on-surface-variant">Sin citas agendadas.</li>}
      </ul>
    </section>
  );
}

// #76 · el correo del lead ganado ya abre la cuenta de otro cliente con otro teléfono: el evento no se liga hasta que el vendedor confirma.
function SamePerson({ lead, ask, onDone }: { lead: Lead; ask: ReturnType<typeof useConfirm>[0]; onDone: (m: string) => void }) {
  const [other, setOther] = useState<{ account_id: string; name: string; phone: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const url = `/leads/${lead.id}/host-access`;
  useEffect(() => {
    api<{ same_person_as: typeof other }>(url).then((r) => setOther(r.same_person_as)).catch(() => {});
  }, [url, lead]);
  if (!other) return null;

  async function confirm(account: NonNullable<typeof other>) {
    const ok = await ask({
      title: "¿Es la misma persona?",
      message: `${leadName(lead)} va a ver también los eventos de ${account.name} (${account.phone}). Los enlaces de acceso que se mandaron antes dejan de servir.`,
      confirmLabel: "Sí, es la misma persona",
    });
    if (!ok) return;
    setBusy(true);
    try {
      const r = await api<{ sent: boolean }>(`${url}/same-person`, { method: "POST", body: JSON.stringify({ account_id: account.account_id }) });
      onDone(r.sent ? "Quedó ligado a su cuenta y se le mandó su acceso por WhatsApp." : "Quedó ligado a su cuenta, pero el aviso no salió por WhatsApp. Si aún no tiene contraseña, un administrador puede usar «Reenviar acceso».");
    } catch (e) {
      onDone(e instanceof Error ? e.message : "No se pudo confirmar");
    }
    setBusy(false);
  }
  return (
    <div role="status" className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-card border border-gold bg-gold-soft/40 p-4">
      <p className="min-w-0 flex-1 basis-72">
        <strong>Todavía no se le manda su acceso.</strong> El correo {lead.email} ya es de {other.name} ({other.phone}). Si es otra persona, corrige el correo en
        «Editar datos» y pide a un administrador que use «Reenviar acceso».
      </p>
      <button type="button" disabled={busy} onClick={() => confirm(other)} className="h-11 rounded-control bg-gold px-5 font-semibold text-white hover:bg-gold-ink disabled:opacity-50">
        Es la misma persona
      </button>
    </div>
  );
}

type HostReset = { account_id: string; account_email: string; email: string; phone: string | null; others: { id: string; name: string }[] };

function resetMessage(r: HostReset): string {
  const others = r.others.map((o) => o.name).join(", ");
  const changed = r.account_email !== r.email;
  return [
    r.phone ? `El enlace para crear una contraseña nueva va por WhatsApp al ${r.phone}.` : "La ficha no tiene teléfono: vas a copiar el enlace para compartirlo.",
    `El cliente entra con el correo ${r.email}.`,
    changed && others
      ? `Este evento sale de la cuenta ${r.account_email}, que se queda con: ${others}.`
      : `La cuenta ${r.account_email} se cierra en todos sus dispositivos y su contraseña deja de servir.`,
    !changed && others && `Con esta cuenta también se abre el evento de: ${others}.`,
    "Revisa que el teléfono y el correo sean del cliente. Si no, cancela y corrígelos en «Editar datos».",
  ].filter(Boolean).join("\n\n");
}

// P-43 · acceso del anfitrión (solo ADMIN, lead ganado). Antes de activar su cuenta: "Reenviar acceso". Después: "Restablecer acceso" (#140),
// que cierra la cuenta anterior. Si no sale por WhatsApp, el enlace queda aquí para copiarlo.
function HostAccess({ lead, ask, onNotice, onChanged }: { lead: Lead; ask: ReturnType<typeof useConfirm>[0]; onNotice: (m: string) => void; onChanged: () => void }) {
  const [url, setUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [reset, setReset] = useState<HostReset | null>(null);
  const path = `/leads/${lead.id}/host-access`;
  useEffect(() => {
    api<{ reset: HostReset | null }>(`${path}/reset`).then((r) => setReset(r.reset)).catch(() => {});
  }, [path, lead]);

  async function resend() {
    setBusy(true);
    try {
      const r = await api<{ sent: boolean; url: string | null }>(`${path}/resend`, { method: "POST" });
      setUrl(r.url);
      onNotice(r.sent ? "Se mandó un acceso nuevo por WhatsApp; el anterior ya no sirve." : "No salió por WhatsApp: copia el enlace y compártelo.");
    } catch (e) {
      onNotice(e instanceof Error ? e.message : "No se pudo reenviar el acceso");
      onChanged(); // si acaba de activar su cuenta, aparece «Restablecer acceso»
    }
    setBusy(false);
  }

  async function restore(seen: HostReset) {
    if (!(await ask({ title: "Restablecer acceso", message: resetMessage(seen), confirmLabel: "Restablecer y mandar" }))) return;
    setBusy(true);
    try {
      const { account_id, email, phone } = seen;
      const r = await api<{ sent: boolean; url: string | null; outcome: "LINK" | "LINKED" | "CONFIRM" }>(`${path}/reset`, {
        method: "POST", body: JSON.stringify({ account_id, email, phone }),
      });
      setUrl(r.url);
      onNotice(
        r.outcome === "CONFIRM" ? "Se quitó el acceso anterior. El correo ya es de otro cliente: confirma abajo que es la misma persona o corrígelo."
          : !r.sent ? "Se quitó el acceso anterior. El mensaje no salió por WhatsApp: copia el enlace y compártelo."
            : r.outcome === "LINK" ? `Se mandó el enlace nuevo al ${phone}. El acceso anterior ya no sirve.`
              : `Se quitó el acceso anterior. El evento quedó en la cuenta ${email}, que ya tiene contraseña, y se le avisó por WhatsApp.`,
      );
    } catch (e) {
      onNotice(e instanceof Error ? e.message : "No se pudo restablecer el acceso");
    }
    onChanged();
    setBusy(false);
  }
  return (
    <div className="flex flex-wrap items-center gap-2">
      {url && (
        <button type="button" onClick={() => navigator.clipboard.writeText(url).then(() => onNotice("Enlace copiado"))}
          className="flex h-11 items-center gap-2 rounded-control border border-outline bg-surface px-4 font-semibold hover:bg-surface-low">
          <span className="material-symbols-outlined" aria-hidden>content_copy</span>Copiar enlace
        </button>
      )}
      <button type="button" disabled={busy} onClick={() => (reset ? restore(reset) : resend())}
        className="flex h-11 items-center gap-2 rounded-control border border-outline bg-surface px-4 font-semibold hover:bg-surface-low disabled:opacity-50">
        <span className="material-symbols-outlined" aria-hidden>key</span>{reset ? "Restablecer acceso" : "Reenviar acceso"}
      </button>
    </div>
  );
}
