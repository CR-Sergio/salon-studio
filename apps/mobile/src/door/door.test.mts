// Reglas de la puerta y pase sin red: `npm test`. Los pases los firmó core-api (tests/test_pass_vectors.py).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { arrivals, type Door, type DoorGuest, doorIsOpen, type EventInfo, isToday, nearest, scan, search, totals, type QueuedEntry } from "./door.ts";

const V = JSON.parse(readFileSync(path.join(import.meta.dirname, "pass-vectors.json"), "utf8")) as {
  public_key: string; event_id: string; guest_id: string; qr_code_hash: string; cases: { name: string; token: string; expected: string }[];
};
const GOOD = V.cases.find((c) => c.name === "good")!.token;

export const guest = (over: Partial<DoorGuest> = {}): DoorGuest => ({
  id: V.guest_id, qr_code_hash: V.qr_code_hash, name: "Familia López", group: "Familia novia", rsvp_status: "CONFIRMED", party_size: 4, table: 8, table_name: null,
  menu: "Res ×4", allergies: null, needs_high_chair: false, entries: [], ...over,
});
const door = (guests: DoorGuest[], over: Partial<Door["event"]> = {}): Door => ({
  event: { id: V.event_id, title: "Boda", event_date: "2026-12-24", location: "Salón", status: "CONFIRMED", timezone: "America/Monterrey", ...over },
  timezone: "America/Monterrey", public_key: V.public_key, contact_phone: null, generated_at: "2026-12-25T02:00:00Z", guests,
});
const entry = (id: string, people: number, over: Partial<QueuedEntry> = {}): QueuedEntry => ({
  id, people, gate: "Principal", method: "QR", entered_at: "2026-12-25T02:00:00Z", event_id: V.event_id, guest_id: V.guest_id, ...over,
});

for (const c of V.cases) {
  test(`pase ${c.name}: ${c.expected}`, () => {
    const d = door([guest()]);
    const r = scan(d, arrivals(d, []), c.token);
    assert.equal(r.kind === "INVALID" ? r.reason : r.arrival.guest.id, c.expected);
  });
}

test("un pase de 4 admite 4 personas, en una o varias tandas, contando la cola del teléfono", () => {
  const d = door([guest({ entries: [entry("a", 1)] })]);
  const partly = scan(d, arrivals(d, [entry("b", 2)]), GOOD);
  assert.ok(partly.kind === "VALID" && partly.arrival.remaining === 1 && partly.arrival.pending);
  const full = scan(d, arrivals(d, [entry("b", 3)]), GOOD);
  assert.equal(full.kind, "USED");
});

test("la entrada que ya llegó al servidor no se cuenta dos veces aunque siga en la cola", () => {
  const d = door([guest({ entries: [entry("a", 2)] })]);
  assert.equal(arrivals(d, [entry("a", 2)])[0]!.entered, 2);
});

test("la cola de otro evento no cuenta aquí", () => {
  assert.equal(arrivals(door([guest()]), [entry("a", 2, { event_id: "otro" })])[0]!.entered, 0);
});

test("si dos teléfonos sin red admitieron de más, no quedan pases negativos", () => {
  const d = door([guest({ entries: [entry("a", 4), entry("b", 4)] })]);
  const [a] = arrivals(d, []);
  assert.deepEqual([a!.entered, a!.remaining], [8, 0]);
});

test("los totales cuentan personas, y quien entró sin confirmar cuenta como confirmado", () => {
  const list = arrivals(door([guest({ entries: [entry("a", 3)] }), guest({ id: "p", rsvp_status: "PENDING", party_size: 2, entries: [entry("b", 1)] }), guest({ id: "d", rsvp_status: "DECLINED", party_size: 5 }), guest({ id: "s", rsvp_status: "PENDING", party_size: 3 })]), []);
  assert.deepEqual(totals(list), { expected: 6, entered: 4, missing: 2, unconfirmed: 3 });
  assert.deepEqual([search(list, "", "UNCONFIRMED").map((a) => a.guest.id), search(list, "", "MISSING").length], [["d", "s"], 2]);
});

test("se busca sin acentos, por nombre, grupo o mesa, y primero quien falta", () => {
  const list = arrivals(door([guest({ id: "1", name: "Ana Núñez", entries: [entry("a", 4)] }), guest({ id: "2", name: "Zoé Nuñez", table: 12 }), guest({ id: "3", name: "Luis", group: "Amigos", rsvp_status: "PENDING" })]), []);
  const names = (q: string, f: Parameters<typeof search>[2] = "ALL") => search(list, q, f).map((a) => a.guest.name);
  assert.deepEqual(names("nunez"), ["Zoé Nuñez", "Ana Núñez"]);
  assert.deepEqual(names("mesa 12"), ["Zoé Nuñez"]);
  assert.deepEqual(names("amigos"), ["Luis"]);
  assert.deepEqual([names("", "ARRIVED"), names("", "MISSING"), names("", "UNCONFIRMED")], [["Ana Núñez"], ["Zoé Nuñez"], ["Luis"]]);
});

test("la puerta abre el día del evento en la zona del salón y sigue abierta pasada la medianoche", () => {
  const d = door([]);
  assert.equal(doorIsOpen(d, new Date("2026-12-24T05:59:00Z")), false); // 23:59 del 23 en Monterrey
  assert.equal(doorIsOpen(d, new Date("2026-12-24T06:01:00Z")), true);
  assert.equal(doorIsOpen(d, new Date("2026-12-25T08:00:00Z")), true);
  assert.equal(doorIsOpen(door([], { status: "CANCELLED" }), new Date("2026-12-25T02:00:00Z")), false);
});

test("un pase cuya fila ya no está confirmada, o que se volvió a emitir, no entra aunque la firma sea buena", () => {
  for (const over of [{ qr_code_hash: null, rsvp_status: "DECLINED" as const }, { qr_code_hash: "0".repeat(64) }]) {
    const d = door([guest(over)]);
    assert.deepEqual(scan(d, arrivals(d, []), GOOD), { kind: "INVALID", reason: "NOT_CONFIRMED" });
  }
});

test("«Hoy» y el orden de los eventos son los del salón, no los del teléfono", () => {
  const event = (event_date: string): EventInfo => ({ ...door([]).event, id: event_date, event_date });
  const night = new Date("2026-12-25T05:30:00Z"); // 23:30 del 24 en Monterrey; en otras zonas ya es 25
  assert.deepEqual(["2026-12-23", "2026-12-24", "2026-12-25"].map((d) => isToday(event(d), night)), [false, true, false]);
  assert.deepEqual(nearest([event("2026-12-26"), event("2026-12-25"), event("2026-12-24")], night).map((e) => e.id), ["2026-12-24", "2026-12-25", "2026-12-26"]);
  assert.equal(isToday({ ...event("2026-12-25"), timezone: "Europe/Madrid" }, night), true);
});
