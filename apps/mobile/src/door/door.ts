// Reglas de la puerta (Operativo §2.5; FASE4_DISENO §5). Puras: la pantalla y el guardado viven fuera.
import { passHash, verifyPass } from "./pass.ts";

export interface EventInfo {
  id: string;
  title: string;
  event_date: string; // AAAA-MM-DD en la zona del salón
  location: string | null;
  status: "CONFIRMED" | "CLOSED" | "CANCELLED";
  timezone: string;
}
export type Method = "QR" | "MANUAL";
export interface Entry { id: string; people: number; gate: string; method: Method; entered_at: string }
/** Una entrada que todavía no llega al servidor. */
export interface QueuedEntry extends Entry { event_id: string; guest_id: string }
/** Una anulación que todavía no llega al servidor (MrM 24/12/2026: botón para anular una entrada). */
export interface QueuedVoid { id: string; event_id: string; guest_id: string }
export interface DoorGuest {
  id: string;
  qr_code_hash: string | null; // solo las filas confirmadas
  name: string;
  group: string | null;
  rsvp_status: "PENDING" | "CONFIRMED" | "DECLINED";
  party_size: number;
  table: number | null;
  table_name: string | null;
  menu: string;
  allergies: string | null;
  needs_high_chair: boolean;
  entries: Entry[];
}
/** Lo que baja `GET /events/{id}/door`. */
export interface Door {
  event: EventInfo;
  timezone: string;
  public_key: string;
  contact_phone: string | null;
  generated_at: string;
  guests: DoorGuest[];
}
export interface Arrival { guest: DoorGuest; entries: Entry[]; entered: number; remaining: number; pending: boolean }

/** La lista del servidor más lo que sigue en la cola del teléfono, sin lo anulado; una entrada que ya llegó no cuenta dos veces. */
export function arrivals(door: Door, queue: QueuedEntry[], voids: QueuedVoid[] = []): Arrival[] {
  const key = (id: string, guest: string) => `${id} ${guest}`;
  const voided = new Set(voids.map((v) => key(v.id, v.guest_id)));
  const waiting = new Map<string, QueuedEntry[]>();
  for (const e of queue) if (e.event_id === door.event.id) waiting.set(e.guest_id, [...(waiting.get(e.guest_id) ?? []), e]);
  return door.guests.map((guest) => {
    const known = new Set(guest.entries.map((e) => e.id));
    const local = (waiting.get(guest.id) ?? []).filter((e) => !known.has(e.id));
    const entries = [...guest.entries, ...local].filter((e) => !voided.has(key(e.id, guest.id))).sort((a, b) => Date.parse(a.entered_at) - Date.parse(b.entered_at));
    const entered = entries.reduce((n, e) => n + e.people, 0);
    return { guest, entries, entered, remaining: Math.max(0, guest.party_size - entered), pending: entries.some((e) => local.includes(e as QueuedEntry)) };
  });
}

export type ScanResult =
  | { kind: "VALID"; arrival: Arrival }
  | { kind: "USED"; arrival: Arrival }
  | { kind: "INVALID"; reason: "FORMAT" | "SIGNATURE" | "OTHER_EVENT" | "NOT_CONFIRMED" };

/** Firma buena + evento de la puerta + hash en la lista de confirmados (R1), y todavía le quedan pases (R7). */
export function scan(door: Door, list: Arrival[], token: string): ScanResult {
  const text = token.trim();
  const check = verifyPass(door.public_key, text, door.event.id);
  if (!check.ok) return { kind: "INVALID", reason: check.reason };
  const arrival = list.find((a) => a.guest.id === check.guestId);
  if (arrival?.guest.qr_code_hash !== passHash(text)) return { kind: "INVALID", reason: "NOT_CONFIRMED" };
  return { kind: arrival.remaining > 0 ? "VALID" : "USED", arrival };
}

/** MrM 24/12/2026: quien ya entró cuenta como confirmado, como en el portal (`arrivals.attending`). */
const attending = (a: Arrival) => a.guest.rsvp_status === "CONFIRMED" || a.entered > 0;

export interface Totals { expected: number; entered: number; missing: number; unconfirmed: number }

/** Personas, no filas (Q5). Quien declinó no se espera, salvo que haya llegado. */
export function totals(list: Arrival[]): Totals {
  const t: Totals = { expected: 0, entered: 0, missing: 0, unconfirmed: 0 };
  for (const a of list) {
    t.entered += a.entered;
    if (attending(a)) {
      t.expected += a.guest.party_size;
      t.missing += a.remaining;
    } else if (a.guest.rsvp_status === "PENDING") t.unconfirmed += a.guest.party_size;
  }
  return t;
}

export type Filter = "ALL" | "ARRIVED" | "MISSING" | "UNCONFIRMED";

/** Los botones de D03 cuentan personas (Q5), lo mismo que el resumen. */
export function filterPeople(list: Arrival[]): Record<Filter, number> {
  const t = totals(list);
  return { ALL: list.reduce((n, a) => n + a.guest.party_size, 0), ARRIVED: t.entered, MISSING: t.missing, UNCONFIRMED: t.unconfirmed };
}

export const greeting = (guest: DoorGuest) => `${guest.party_size === 1 ? "¡Te damos la bienvenida" : "¡Bienvenidos"}, ${guest.name}!`;

const plain = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

export const matches: Record<Filter, (a: Arrival) => boolean> = {
  ALL: () => true,
  ARRIVED: (a) => a.entered > 0,
  MISSING: (a) => attending(a) && a.remaining > 0,
  UNCONFIRMED: (a) => !attending(a),
};

/** D03: busca por nombre, grupo o mesa sin importar acentos; primero quien falta por llegar. */
export function search(list: Arrival[], text: string, filter: Filter): Arrival[] {
  const query = plain(text);
  const asked = /\bmesa\s*(\d+)\b/.exec(query);
  const words = query.replace(asked?.[0] ?? "", "").split(/\s+/).filter(Boolean);
  return list.filter((a) => {
    const where = plain(`${a.guest.name} ${a.guest.group ?? ""} ${a.guest.table ? `mesa ${a.guest.table}` : ""} ${a.guest.table_name ?? ""}`);
    return matches[filter](a) && (!asked || a.guest.table === Number(asked[1])) && words.every((w) => where.includes(w));
  }).sort((a, b) => Number(b.remaining > 0) - Number(a.remaining > 0) || a.guest.name.localeCompare(b.guest.name, "es"));
}

/** "2026-12-24" del instante en la zona del salón. */
export const dayIn = (timezone: string, at: Date) => new Intl.DateTimeFormat("en-CA", { timeZone: timezone, year: "numeric", month: "2-digit", day: "2-digit" }).format(at);
export const timeIn = (timezone: string, iso: string) => new Intl.DateTimeFormat("es-MX", { timeZone: timezone, hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(iso));
export const showDate = (day: string) => day.split("-").reverse().join("/");

export const isToday = (event: EventInfo, now: Date) => event.event_date === dayIn(event.timezone, now);

/** El evento más cercano a hoy va primero: en la puerta casi siempre es el de esa noche. */
export function nearest(events: EventInfo[], now: Date): EventInfo[] {
  const away = (e: EventInfo) => Math.abs(Date.parse(e.event_date) - Date.parse(dayIn(e.timezone, now)));
  return [...events].sort((a, b) => away(a) - away(b));
}

/** La fiesta puede pasar de medianoche: el último día es el siguiente al evento, igual que en core-api. */
export const doorIsOver = (door: Door, now: Date) => Date.parse(dayIn(door.timezone, now)) > Date.parse(door.event.event_date) + 86_400_000;

export const doorIsOpen = (door: Door, now: Date) => door.event.status !== "CANCELLED" && dayIn(door.timezone, now) >= door.event.event_date && !doorIsOver(door, now);
