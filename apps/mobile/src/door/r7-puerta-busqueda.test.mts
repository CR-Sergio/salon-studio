// Issue #131: búsqueda por mesa (FASE4_DISENO §5, D03), filtros que cuentan personas (Q5) y saludo (D02).
import assert from "node:assert/strict";
import { test } from "node:test";
import * as rules from "./door.ts";
import type { Arrival, DoorGuest } from "./door.ts";

const row = (id: string, over: Partial<DoorGuest> = {}, entered = 0): Arrival => {
  const guest: DoorGuest = {
    id, qr_code_hash: null, name: id, group: null, rsvp_status: "CONFIRMED", party_size: 1, table: null, table_name: null,
    menu: "", allergies: null, needs_high_chair: false, entries: [], ...over,
  };
  return { guest, entries: [], entered, remaining: Math.max(0, guest.party_size - entered), pending: false };
};
const found = (list: Arrival[], text: string) => rules.search(list, text, "ALL").map((a) => a.guest.id).sort();

test("«mesa N» trae solo la mesa N", () => {
  const list = [1, 2, 10, 12, 20, 21].map((n) => row(`m${n}`, { table: n }));
  assert.deepEqual(found(list, "mesa 1"), ["m1"]);
  assert.deepEqual(found(list, "Mesa 02"), ["m2"]);
  assert.deepEqual(found([...list, row("Ana", { table: 12 })], "ana mesa 12"), ["Ana"]);
});

test("se busca por el nombre de la mesa", () => {
  const list = [row("a", { table: 1, table_name: "Novios" }), row("b", { table: 2, table_name: "Jardín" })];
  assert.deepEqual(found(list, "novios"), ["a"]);
  assert.deepEqual(found(list, "jardin"), ["b"]);
});

test("los botones de filtro cuentan personas, igual que el resumen", () => {
  const list = [
    row("llegaron", { party_size: 4 }, 4),
    row("faltan", { party_size: 3 }, 1),
    row("pendiente", { party_size: 5, rsvp_status: "PENDING" }),
    row("declino", { party_size: 2, rsvp_status: "DECLINED" }),
  ];
  const t = rules.totals(list);
  assert.deepEqual(rules.filterPeople?.(list), { ALL: 14, ARRIVED: t.entered, MISSING: t.missing, UNCONFIRMED: t.unconfirmed });
});

test("a una sola persona se le saluda en singular", () => {
  assert.equal(rules.greeting?.(row("Sofía", { party_size: 1 }).guest), "¡Te damos la bienvenida, Sofía!");
  assert.equal(rules.greeting?.(row("Familia López", { party_size: 4 }).guest), "¡Bienvenidos, Familia López!");
});
