"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { LEADS_CHANGED } from "@/components/NewLeadDialog";
import { usePortal } from "@/components/PortalContext";
import {
  api, EVENT_TYPE_LABEL, leadName, SOURCE_ICON, SOURCE_LABEL, STAGES,
  type EventType, type Lead, type LeadSource, type Stage, type User,
} from "@/lib/api";
import { eventPill } from "@/lib/event-tone";
import { dateTime, money, shortDate, shortName, sinceLabel } from "@/lib/format";

// Mockup A02 · CRM de Leads (Kanban) · SRS §3 pipeline Kanban · etapas de docs/DECISIONES.md
const ACTIVE = (l: Lead) => l.stage !== "WON" && l.stage !== "LOST";
const plain = (v: string) => v.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();

export default function CrmPage() {
  const [leads, setLeads] = useState<Lead[] | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [loadError, setLoadError] = useState("");
  const [notice, setNotice] = useState("");
  const { activeLocationId } = usePortal();
  const [eventType, setEventType] = useState<EventType | "">("");
  const [seller, setSeller] = useState("");
  const [source, setSource] = useState<LeadSource | "">("");
  const [q, setQ] = useState("");
  const [dragId, setDragId] = useState<string | null>(null);
  const [focusId, setFocusId] = useState<string | null>(null);
  const [overStage, setOverStage] = useState<Stage | null>(null);

  const load = useCallback(() => {
    // shortcut: trae todos los leads del tenant y filtra en el navegador; paginar cuando pasen de ~1,000
    Promise.all([api<Lead[]>("/crm/leads"), api<User[]>("/users")])
      .then(([l, u]) => {
        setLeads(l);
        setUsers(u);
        setLoadError("");
      })
      .catch((e) => setLoadError(e.message));
  }, []);

  useEffect(() => {
    load();
    window.addEventListener(LEADS_CHANGED, load);
    return () => window.removeEventListener(LEADS_CHANGED, load);
  }, [load]);

  useEffect(() => {
    if (!notice) return;
    const t = setTimeout(() => setNotice(""), 4500);
    return () => clearTimeout(t);
  }, [notice]);

  const userName = useMemo(() => new Map(users.map((u) => [u.id, u.full_name])), [users]);
  // recinto activo de la barra superior (DEC Sprint 2)
  const all = (leads ?? []).filter((l) => !activeLocationId || l.preferred_location_id === activeLocationId);
  const countBy = <K extends "event_type" | "source">(key: K) =>
    [...all.reduce((m, l) => (l[key] ? m.set(l[key]!, (m.get(l[key]!) ?? 0) + 1) : m), new Map<NonNullable<Lead[K]>, number>())];
  const eventTypes = countBy("event_type");
  const sources = countBy("source");

  const term = plain(q.trim());
  // el teléfono se guarda en E.164 (sin espacios): un término que parece teléfono se compara solo por sus dígitos
  const termDigits = /^[\d\s()+.-]+$/.test(term) ? term.replace(/\D/g, "") : "";
  const visible = all.filter(
    (l) =>
      (!eventType || l.event_type === eventType) &&
      (!seller || l.assigned_user_id === seller) &&
      (!source || l.source === source) &&
      (!term ||
        plain(`${l.first_name} ${l.last_name ?? ""} ${l.phone ?? ""}`).includes(term) ||
        (termDigits !== "" && (l.phone ?? "").replace(/\D/g, "").includes(termDigits))),
  );
  const pipeline = visible.filter(ACTIVE).reduce((s, l) => s + Number(l.budget ?? 0), 0);

  async function move(lead: Lead, stage: Stage, keepFocus = false) {
    if (lead.stage === stage) return;
    if (stage === "WON") {
      // DEC P-6 · Operativo §2.3
      setNotice(`Un lead pasa a ${STAGES.find((s) => s.id === "WON")!.label} al registrar su anticipo, no arrastrándolo.`);
      return;
    }
    const previous = leads;
    if (keepFocus) setFocusId(lead.id);
    setLeads((ls) => ls!.map((l) => (l.id === lead.id ? { ...l, stage, updated_at: new Date().toISOString() } : l)));
    try {
      await api(`/crm/leads/${lead.id}/stage`, { method: "PATCH", body: JSON.stringify({ stage }) });
    } catch (e) {
      setLeads(previous);
      if (keepFocus) setFocusId(lead.id);
      setNotice(e instanceof Error ? e.message : "No se pudo mover el lead");
    }
  }

  const chip = (active: boolean) =>
    `whitespace-nowrap rounded-md px-3 py-1 font-semibold transition ${active ? "bg-surface text-on-surface shadow-card" : "text-on-surface-variant hover:bg-surface/60 hover:text-on-surface"}`;
  const select =
    "h-9 appearance-none rounded-control border border-outline bg-surface pl-3 pr-8 font-medium focus:border-gold focus:outline-none focus:ring-1 focus:ring-gold";

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:overflow-hidden">
      {/* Encabezado y filtros */}
      <div className="shrink-0 border-b border-outline/60 bg-background px-4 pb-4 pt-6 md:px-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <h1 className="font-display text-[32px] leading-10 md:text-[40px] md:leading-[48px] text-on-surface">CRM de Leads</h1>
              <span className="inline-flex items-center whitespace-nowrap rounded-full bg-gold-soft px-3 py-1 text-label text-gold-ink">
                {visible.length} leads en embudo
              </span>
            </div>
            <p className="mt-1 max-w-2xl text-on-surface-variant">
              Gestión comercial y seguimiento de prospectos para eventos y banquetes.
            </p>
          </div>
          <div>
            <div className="sm:text-right">
              <p className="text-label text-on-surface-variant">Pipeline estimado total</p>
              <p className="font-display text-[26px] leading-9 text-on-surface">{money(pipeline)}</p>
              <p className="text-label text-on-surface-variant">en negociación activa</p>
            </div>
          </div>
        </div>

        <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-outline/60 pt-3">
          <div className="flex max-w-full items-center gap-1 overflow-x-auto rounded-control bg-surface-high p-1" role="group" aria-label="Tipo de evento">
            <button type="button" aria-pressed={!eventType} className={chip(!eventType)} onClick={() => setEventType("")}>
              Todos ({all.length})
            </button>
            {eventTypes.map(([t, n]) => (
              <button key={t} type="button" aria-pressed={eventType === t} className={chip(eventType === t)} onClick={() => setEventType(t)}>
                {EVENT_TYPE_LABEL[t]} ({n})
              </button>
            ))}
          </div>
          <div className="relative">
            <select aria-label="Vendedor" className={select} value={seller} onChange={(e) => setSeller(e.target.value)}>
              <option value="">Vendedor: Todos</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>{u.full_name}</option>
              ))}
            </select>
            <span className="material-symbols-outlined pointer-events-none absolute right-2.5 top-2.5 text-sm text-on-surface-variant" aria-hidden>expand_more</span>
          </div>
          <div className="relative">
            <select aria-label="Origen" className={select} value={source} onChange={(e) => setSource(e.target.value as LeadSource | "")}>
              <option value="">Origen: Todos</option>
              {sources.map(([s, n]) => (
                <option key={s} value={s}>{SOURCE_LABEL[s]} ({n})</option>
              ))}
            </select>
            <span className="material-symbols-outlined pointer-events-none absolute right-2.5 top-2.5 text-sm text-on-surface-variant" aria-hidden>expand_more</span>
          </div>
          <div className="relative min-w-52 flex-1 sm:max-w-72">
            <span className="material-symbols-outlined absolute left-2.5 top-2 text-base text-on-surface-variant" aria-hidden>filter_list</span>
            <input
              aria-label="Buscar prospecto"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Buscar prospecto o empresa…"
              className="h-9 w-full rounded-control border border-outline bg-surface pl-8 pr-3 focus:border-gold focus:outline-none focus:ring-1 focus:ring-gold"
            />
          </div>
          <div className="flex items-center gap-1 whitespace-nowrap rounded-control bg-surface-high p-1 xl:ml-auto">
            <span className="flex items-center gap-1.5 rounded-md bg-surface px-3 py-1 font-semibold text-gold shadow-card">
              <span className="material-symbols-outlined text-base" aria-hidden>view_kanban</span>
              Vista Kanban
            </span>
            <span className="flex cursor-not-allowed items-center gap-1.5 px-3 py-1 text-on-surface-variant" title="Vista Lista: próximamente">
              <span className="material-symbols-outlined text-base" aria-hidden>format_list_bulleted</span>
              Vista Lista
            </span>
          </div>
        </div>
      </div>

      {/* Tablero */}
      <main className="flex shrink-0 items-start gap-5 overflow-x-auto bg-background p-4 md:p-8 lg:min-h-0 lg:flex-1 lg:shrink">
        {loadError && (
          <div role="alert" className="rounded-card border border-error/30 bg-error-bg p-4 text-error">
            No se pudieron cargar los leads: {loadError}.{" "}
            <button className="font-semibold underline" onClick={load}>Reintentar</button>
          </div>
        )}
        {!loadError && leads === null && <p className="text-on-surface-variant">Cargando leads…</p>}
        {leads !== null &&
          STAGES.map((stage) => {
            const items = visible.filter((l) => l.stage === stage.id);
            const total = items.reduce((s, l) => s + Number(l.budget ?? 0), 0);
            return (
              <section
                key={stage.id}
                aria-label={stage.label}
                onDragOver={(e) => {
                  e.preventDefault(); // también en Ganado: al soltar ahí se explica por qué no entra
                  if (stage.id !== "WON") setOverStage(stage.id);
                }}
                onDragLeave={() => setOverStage((s) => (s === stage.id ? null : s))}
                onDrop={(e) => {
                  e.preventDefault();
                  setOverStage(null);
                  const lead = all.find((l) => l.id === dragId);
                  if (lead) move(lead, stage.id);
                }}
                className={`flex max-h-full w-[300px] shrink-0 flex-col rounded-card transition duration-200 ${stage.column} ${
                  overStage === stage.id ? "ring-2 ring-current" : ""
                }`}
              >
                <div className="flex items-center justify-between gap-2 whitespace-nowrap px-4 pb-1 pt-3.5">
                  <div className="flex items-center gap-2">
                    <span className={`h-2.5 w-2.5 rounded-full ${stage.dot}`} />
                    <h2 className="font-medium">{stage.label}</h2>
                    <span>{items.length}</span>
                  </div>
                  <span className="text-label">{money(total)}</span>
                </div>
                <div className="flex max-h-[calc(100vh-290px)] flex-col gap-2.5 overflow-y-auto p-2">
                  {items.length === 0 && (
                    <p className="p-4 text-center text-label text-on-surface/75">
                      {stage.id === "WON" ? "Se llena al registrar anticipos" : "Sin leads en esta etapa"}
                    </p>
                  )}
                  {items.map((lead) => (
                    <LeadCard
                      key={lead.id}
                      lead={lead}
                      owner={lead.assigned_user_id ? userName.get(lead.assigned_user_id) : undefined}
                      dragging={dragId === lead.id}
                      onDragStart={() => setDragId(lead.id)}
                      onDragEnd={() => {
                        setDragId(null);
                        setOverStage(null);
                      }}
                      onMove={(s) => move(lead, s, true)}
                      takeFocus={focusId === lead.id}
                      onFocused={() => setFocusId(null)}
                    />
                  ))}
                </div>
              </section>
            );
          })}
      </main>

      {notice && (
        <div role="status" className="fixed bottom-6 right-6 z-40 max-w-sm rounded-card bg-navy px-4 py-3 text-white shadow-card">
          {notice}
        </div>
      )}
    </div>
  );
}

function LeadCard(props: {
  lead: Lead;
  owner?: string;
  dragging: boolean;
  onDragStart: () => void;
  onDragEnd: () => void;
  onMove: (s: Stage) => void;
  takeFocus: boolean;
  onFocused: () => void;
}) {
  const { lead, owner, takeFocus, onFocused } = props;
  // elegir no mueve: con teclado cada flecha cambia el valor del select (WCAG 3.2.2)
  const [choice, setChoice] = useState<Stage>(lead.stage);
  const stageSelect = useRef<HTMLSelectElement>(null);
  const confirm = () => {
    if (choice !== lead.stage) props.onMove(choice);
  };
  // al cambiar de columna la tarjeta se vuelve a montar: recupera el foco que tenía
  useEffect(() => {
    if (!takeFocus) return;
    stageSelect.current?.focus();
    onFocused();
  }, [takeFocus, onFocused]);
  const name = leadName(lead);
  const meta = [lead.tentative_date && shortDate(lead.tentative_date), lead.guest_count != null && `${lead.guest_count} invitados`]
    .filter(Boolean)
    .join(" · ");

  return (
    <article
      draggable={lead.stage !== "WON"}
      onDragStart={(e) => {
        e.dataTransfer.effectAllowed = "move";
        props.onDragStart();
      }}
      onDragEnd={props.onDragEnd}
      className={`group cursor-grab rounded-control bg-surface p-3.5 text-on-surface shadow-card transition duration-200 hover:-translate-y-0.5 hover:shadow-lg active:cursor-grabbing motion-reduce:hover:translate-y-0 ${
        props.dragging ? "opacity-50" : ""
      }`}
    >
      <div className="mb-2 flex items-center justify-between">
        <span className="material-symbols-outlined text-sm text-on-surface-variant opacity-40 group-hover:opacity-100" aria-hidden>
          drag_indicator
        </span>
        <div className="flex items-center gap-1.5">
          {lead.event_type && <span className={eventPill(lead.event_type)}>{EVENT_TYPE_LABEL[lead.event_type]}</span>}
          {lead.score != null && <span className="text-label text-on-surface-variant">{lead.score} pts</span>}
        </div>
      </div>

      <h3 className="text-base font-medium leading-snug text-on-surface">
        <Link href={`/crm/${lead.id}`} draggable={false} className="hover:text-gold hover:underline">{name}</Link>
      </h3>
      {lead.waiting_advisor && (
        <p className="mt-1.5 inline-flex items-center gap-1 rounded-full bg-error-bg px-2.5 py-0.5 text-label text-error">
          <span className="material-symbols-outlined text-sm" aria-hidden>support_agent</span>Espera asesor
        </p>
      )}

      <div className="mt-2 space-y-1 text-on-surface-variant">
        {meta && (
          <div className="flex items-center gap-1.5">
            <span className="material-symbols-outlined text-sm" aria-hidden>event</span>
            <span>{meta}</span>
          </div>
        )}
        <div className="flex items-center justify-between pt-1">
          <span className="font-semibold text-on-surface">{lead.budget ? money(lead.budget) : "Sin presupuesto"}</span>
          {lead.source && (
            <span className="inline-flex items-center gap-1 text-label font-medium">
              <span className="material-symbols-outlined text-sm" aria-hidden>{SOURCE_ICON[lead.source]}</span>
              {SOURCE_LABEL[lead.source]}
            </span>
          )}
        </div>
      </div>

      {lead.next_appointment && (
        <div className="mt-3 flex items-center gap-2 rounded-control bg-violeta-bg p-2.5">
          <span className="material-symbols-outlined text-violeta" aria-hidden>event_available</span>
          <div className="leading-tight">
            <p className="text-label font-semibold text-on-surface">{dateTime(lead.next_appointment.scheduled_at)}</p>
            <p className="text-label text-on-surface/75">{lead.next_appointment.title}</p>
          </div>
        </div>
      )}

      <div className="mt-3 flex flex-col gap-1 border-t border-outline/60 pt-2.5">
        <div className="flex items-center justify-between gap-2 text-label font-medium text-on-surface-variant">
          <span className="whitespace-nowrap">
            Resp: <strong className="text-on-surface">{owner ? shortName(owner) : "Sin asignar"}</strong>
          </span>
          <span className="whitespace-nowrap">
            Sin act: <strong>{sinceLabel(lead.updated_at)}</strong>
          </span>
        </div>
        {lead.next_action && (
          <div className="mt-1 text-label text-on-surface">
            <span className="line-clamp-2">Próx: {lead.next_action}</span>
          </div>
        )}
        {/* Alternativa al arrastre para teclado y lectores de pantalla; un lead Ganado no sale de Ganado */}
        {lead.stage !== "WON" && (
          <div className="mt-1 flex items-center gap-1">
            <select
              ref={stageSelect}
              aria-label={`Mover ${name} a otra etapa`}
              value={choice}
              onChange={(e) => setChoice(e.target.value as Stage)}
              onKeyDown={(e) => {
                if (e.key !== "Enter") return;
                e.preventDefault();
                confirm();
              }}
              className="-ml-2 h-8 min-w-0 flex-1 rounded-control bg-surface px-1.5 hover:bg-surface-low text-label text-on-surface-variant"
            >
              {STAGES.map((s) => (
                <option key={s.id} value={s.id} disabled={s.id === "WON"}>
                  Mover a: {s.label}
                </option>
              ))}
            </select>
            {choice !== lead.stage && (
              <button
                type="button"
                aria-label={`Mover ${name}`}
                onClick={confirm}
                className="h-8 rounded-full bg-gold px-3 text-label font-semibold text-white hover:bg-gold-ink"
              >
                Mover
              </button>
            )}
          </div>
        )}
      </div>
    </article>
  );
}
