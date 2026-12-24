import { useEffect, useState, useSyncExternalStore } from "react";
import { api, type EventLayout, type GuestRow } from "@/lib/api";
import { createLayoutSaver, type LayoutPorts } from "@/lib/layout-saver";

/** `crypto.randomUUID` no existe al abrir el portal por la IP de la red local (http). */
const uuid = () => "10000000-1000-4000-8000-100000000000".replace(/[018]/g, (c) => (Number(c) ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (Number(c) / 4)))).toString(16));

/** La que sigue de la más alta; si la lista ya usa la 9999, la primera libre. */
function freeNumber(used: Set<number>): number {
  const next = Math.max(0, ...used) + 1;
  if (next <= 9999) return next;
  let n = 1;
  while (used.has(n)) n++;
  return n;
}

function browserPorts(eventId: string): LayoutPorts {
  const key = `croquis:${eventId}`;
  return {
    request: (path, init) => api(`/events/${eventId}/layout${path}`, init ?? { cache: "no-store" }),
    draft: { get: () => sessionStorage.getItem(key), set: (body) => sessionStorage.setItem(key, body), remove: () => sessionStorage.removeItem(key) },
    screen: uuid(),
  };
}

/** El croquis en pantalla (B02): conecta `layout-saver.ts` con React y con los avisos del navegador. */
export function useLayout(eventId: string) {
  const [saver] = useState(() => createLayoutSaver(browserPorts(eventId)));
  const { layout, plan, past, future, saving, error, reloads } = useSyncExternalStore(saver.subscribe, saver.getState, saver.getState);

  useEffect(() => {
    const stop = saver.start();
    window.addEventListener("pagehide", saver.leave);
    window.addEventListener("online", saver.flush);
    window.addEventListener("pageshow", saver.flush);
    return () => {
      window.removeEventListener("pagehide", saver.leave);
      window.removeEventListener("online", saver.flush);
      window.removeEventListener("pageshow", saver.flush);
      stop();
    };
  }, [saver]);

  const placed = new Set(plan.tables.map((t) => t.number));
  return {
    layout, plan, saving, error, reloads, change: saver.change, seatedAt: saver.seatedAt, dirty: saver.isDirty(),
    seating: layout?.tables.map((t) => `${t.number}:${t.seated}`).join() ?? "",
    pending: layout?.tables.filter((t) => !t.placed && !placed.has(t.number)) ?? [],
    nextNumber: freeNumber(new Set([...placed, ...(layout?.tables.map((t) => t.number) ?? [])])),
    undo: past.length ? saver.undo : null,
    redo: future.length ? saver.redo : null,
    /** `seen`: si alguien más ya movió a uno de ellos, el servidor lo dice en vez de quitárselo. */
    seat: (guests: GuestRow[], table: number | null) =>
      saver.act("seating", { guest_ids: guests.map((g) => g.id), table_number: table, seen: Object.fromEntries(guests.map((g) => [g.id, g.table_number])) }),
    autoSeat: () => saver.act<EventLayout & { assigned_people: number; unassigned_people: number }>("auto-seat"),
  };
}
