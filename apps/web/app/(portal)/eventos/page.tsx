"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, ApiError, EVENT_STATUS_CLS, EVENT_STATUS_LABEL, EVENT_TYPE_LABEL, type EventSummary } from "@/lib/api";
import { usePortal } from "@/components/PortalContext";
import { eventPill } from "@/lib/event-tone";
import { shortDate } from "@/lib/format";

// Sprint 11 · eventos confirmados (SPRINT11_DISENO §6.1 GET /events). ADMIN y SALES ven el salón; el anfitrión, los suyos.
export default function EventsPage() {
  const { user, hasModule } = usePortal();
  const [events, setEvents] = useState<EventSummary[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<EventSummary[]>("/events").then(setEvents).catch((e) => setError(e instanceof ApiError ? e.message : "No se pudieron cargar los eventos"));
  }, []);

  return (
    <main className="flex-1 overflow-y-auto bg-background px-4 pb-10 pt-6 md:px-8">
      <h1 className="font-display text-[32px] leading-10 md:text-[40px] md:leading-[48px] text-on-surface">Eventos</h1>
      <p className="mt-1 text-on-surface-variant">Eventos con anticipo, también los cerrados y cancelados: lista de invitados, invitaciones por WhatsApp y confirmaciones.</p>
      {error && <p role="alert" className="mt-4 rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
      {events === null && !error && <p className="mt-6 text-on-surface-variant">Cargando…</p>}
      {events?.length === 0 && <p className="mt-6 text-on-surface-variant">Todavía no hay eventos confirmados.</p>}
      <ul className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {events?.map((e) => (
          <li key={e.id} className="rounded-card border border-outline bg-surface p-5 shadow-card transition duration-200 hover:-translate-y-0.5 hover:shadow-lg motion-reduce:hover:translate-y-0">
            <div className="flex items-center justify-between gap-2">
              <p className={e.event_type ? eventPill(e.event_type) : "text-label text-on-surface-variant"}>{e.event_type ? EVENT_TYPE_LABEL[e.event_type] : "Evento"}</p>
              <span className={`rounded-full px-3 py-0.5 text-label ${EVENT_STATUS_CLS[e.status]}`}>{EVENT_STATUS_LABEL[e.status]}</span>
            </div>
            <h2 className="mt-3 font-display text-xl text-on-surface">{e.title}</h2>
            <p className="mt-1 flex items-center gap-1 text-on-surface-variant">
              <span className="material-symbols-outlined text-base" aria-hidden>apartment</span>
              {e.location} · {shortDate(e.event_date)}
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              <Link href={`/eventos/${e.id}`} className="grow basis-full rounded-full bg-gold px-3 py-2 text-center font-medium text-white hover:bg-gold-ink">
                Panel del evento
              </Link>
              <Link href={`/eventos/${e.id}/invitados`} className="grow rounded-full border border-outline px-3 py-2 text-center font-medium text-on-surface hover:bg-surface-low">
                Invitados
              </Link>
              {hasModule("CROQUIS_2D") && (
                <Link href={`/eventos/${e.id}/croquis`} className="grow rounded-full border border-outline px-3 py-2 text-center font-medium text-on-surface hover:bg-surface-low">
                  Croquis
                </Link>
              )}
              {user.role !== "HOST" && (
                <Link href={`/eventos/${e.id}/cierre`} className="grow rounded-full border border-outline px-3 py-2 text-center font-medium text-on-surface hover:bg-surface-low">
                  Cierre
                </Link>
              )}
            </div>
          </li>
        ))}
      </ul>
    </main>
  );
}
