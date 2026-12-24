// Autoprueba de la geometría del croquis (B02): `npm run check:format`.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { ELEMENT_PRESET, findSpot, gap, halfBox, keepInside, type Plan, type PlanTable, TABLE_PRESET, warnings } from "./layout-geometry.ts";

const round = (number: number, x_m: number, y_m: number): PlanTable => ({ number, name: null, shape: "ROUND", x_m, y_m, rotation_deg: 0, ...TABLE_PRESET.ROUND });
const rect = (number: number, x_m: number, y_m: number, rotation_deg = 0): PlanTable => ({ number, name: null, shape: "RECTANGULAR", x_m, y_m, rotation_deg, ...TABLE_PRESET.RECTANGULAR });
const near = (a: number, b: number) => assert.ok(Math.abs(a - b) < 1e-6, `${a} ≠ ${b}`);
const room = { length_m: 30, width_m: 18 };

near(gap(round(1, 5, 5), round(2, 9, 5)), 2.2);
near(gap(round(1, 5, 5), round(2, 5, 5)), 0);
near(gap(rect(1, 5, 5), round(2, 9, 5)), 1.6); // 4 − 1.5 − 0.9
near(gap(rect(1, 5, 5, 90), round(2, 9, 5)), 2.6); // girada estorba menos: 4 − 0.5 − 0.9
near(gap(rect(1, 5, 5), rect(2, 5, 8)), 2);
near(gap(rect(1, 5, 5), rect(2, 6, 5.5)), 0);
near(gap(rect(1, 5, 5), rect(2, 5, 5)), 0);
near(gap(rect(1, 5, 5), { x_m: 5, y_m: 5, length_m: 0.5, width_m: 0.5, rotation_deg: 0 }), 0); // una dentro de la otra
near(gap(rect(1, 5, 5), rect(2, 5, 5, 90)), 0); // en cruz: ninguna esquina dentro de la otra

const plan = (tables: PlanTable[]): Plan => ({ tables, elements: [{ kind: "STAGE", x_m: 15, y_m: 1.75, rotation_deg: 0, ...ELEMENT_PRESET.STAGE }] });
assert.deepEqual(warnings(plan([round(1, 5, 8), round(2, 8.9, 8)]), room), []); // 2.10 m entre orillas = 1.20 m de pasillo
assert.deepEqual(warnings(plan([round(7, 5, 8), round(8, 8.8, 8)]), room), [{ kind: "AISLE", tables: [7, 8], aisle_m: 1.1 }]);
assert.deepEqual(warnings(plan([round(1, 5, 8), round(2, 5.5, 8)]), room), [{ kind: "OVERLAP", tables: [1, 2] }]);
assert.deepEqual(warnings(plan([round(1, 15, 3)]), room), [{ kind: "ON_ELEMENT", table: 1, element: "Escenario" }]);

assert.deepEqual(warnings(plan([round(1, 28, 16)]), { length_m: 20, width_m: 12 }), [{ kind: "OUTSIDE", piece: { table: 1 }, name: "La mesa 1" }]);
assert.deepEqual(warnings(plan([]), { length_m: 18, width_m: 12 }), [{ kind: "OUTSIDE", piece: { element: 0 }, name: "Escenario" }]);

// Los mismos casos que comprueba core-api (tests/test_seating.py): el aviso de la pantalla y el rechazo del servidor no se separan
const vectors = JSON.parse(readFileSync(new URL("./layout-vectors.json", import.meta.url), "utf8")) as { room: typeof room; cases: ({ name: string; round: boolean; inside: boolean } & Omit<PlanTable, "name" | "number" | "shape" | "seats">)[] };
for (const { name, round: isRound, inside, ...piece } of vectors.cases) {
  const outside = warnings({ tables: [{ ...piece, number: 1, name: null, shape: isRound ? "ROUND" : "RECTANGULAR", seats: 10 }], elements: [] }, vectors.room).length > 0;
  assert.equal(!outside, inside, name);
}

near(halfBox(rect(1, 0, 0, 90))[0], 0.5);
assert.deepEqual([keepInside(room, round(1, -3, 40)).x_m, keepInside(room, round(1, -3, 40)).y_m], [0.9, 17.1]);

// Colocar una lista de 24 mesas en un recinto de 30 × 18 m: ninguna encimada ni fuera
let filled = plan([]);
for (let n = 1; n <= 24; n++) filled = { ...filled, tables: [...filled.tables, findSpot(room, filled, round(n, 0, 0))] };
assert.deepEqual(warnings(filled, room).filter((w) => w.kind !== "AISLE"), []);
for (const t of filled.tables) assert.deepEqual(keepInside(room, t), t);
const stage = findSpot(room, { tables: [], elements: [] }, { kind: "STAGE", x_m: 0, y_m: 0, rotation_deg: 0, ...ELEMENT_PRESET.STAGE });
assert.deepEqual([stage.x_m, stage.y_m], [15, 1.75]); // arriba al centro
assert.deepEqual(findSpot({ length_m: 1, width_m: 1 }, plan([]), round(1, 0, 0)).x_m, 0.5); // no cabe: al centro, sin fallar
console.log("layout-geometry: ok");
