// Autoprueba del guardado del croquis (B02): `npm run check:format`.
import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";
import type { EventLayout } from "./api.ts";
import { type Plan, type PlanTable, TABLE_PRESET } from "./layout-geometry.ts";
import { createLayoutSaver, type LayoutPorts, RETRY_MS, SAVE_MS } from "./layout-saver.ts";

beforeEach(() => { mock.timers.reset(); mock.timers.enable({ apis: ["setTimeout"] }); });

type Sent = Plan & { version: number; save: { screen: string; seq: number }; removed: number[] };
const settle = async () => { for (let i = 0; i < 5; i++) await new Promise((done) => setImmediate(done)); };
const pass = async (ms: number) => { mock.timers.tick(ms); await settle(); };
const table = (number: number, x_m = 5): PlanTable => ({ number, name: null, shape: "ROUND", x_m, y_m: 5, rotation_deg: 0, ...TABLE_PRESET.ROUND });
const add = (number: number, x_m?: number) => (p: Plan): Plan => ({ ...p, tables: [...p.tables.filter((t) => t.number !== number), table(number, x_m)] });
const remove = (number: number) => (p: Plan): Plan => ({ ...p, tables: p.tables.filter((t) => t.number !== number) });
const numbers = (p: { tables: { number: number }[] }) => p.tables.map((t) => t.number);

/** Un servidor como core-api: la versión sube al guardar y quien repite su propio guardado no choca consigo mismo. */
function world() {
  const w = { online: true, lose: false, version: 1, tables: [table(1)], seated: {} as Record<number, number>, sent: [] as Sent[], calls: [] as string[], busy: 0, most: 0, hold: null as Promise<void> | null, draft: null as string | null };
  let last: Sent["save"] | null = null;
  const refuse = (status: number, code: string, message: string) => Object.assign(new Error(message), { status, code });
  const layout = () => ({ version: w.version, elements: [], tables: w.tables.map((t) => ({ ...t, placed: true, seated: w.seated[t.number] ?? 0 })) }) as unknown as EventLayout;
  const screen = (name = "a") => {
    const ports: LayoutPorts = {
      screen: name,
      draft: { get: () => w.draft, set: (b) => { w.draft = b; }, remove: () => { w.draft = null; } },
      async request<T>(path: string, init?: { method: string; body?: string }): Promise<T> {
        w.calls.push(`${init?.method ?? "GET"} ${path}`.trim());
        w.most = Math.max(w.most, ++w.busy);
        try {
          await w.hold;
          if (!w.online) throw refuse(0, "", "sin red");
          if (init?.method === "PUT") {
            const body = JSON.parse(init.body!) as Sent;
            w.sent.push(body);
            const mine = last?.screen === body.save.screen;
            if (body.version !== w.version && !mine) throw refuse(409, "LAYOUT_CHANGED", "Alguien más cambió el croquis");
            if (!mine || body.save.seq > last!.seq) {
              const untouched = w.tables.filter((t) => !numbers(body).includes(t.number) && !body.removed.includes(t.number));
              Object.assign(w, { version: w.version + 1, tables: [...untouched, ...body.tables].sort((a, b) => a.number - b.number) });
              last = body.save;
            }
          }
          if (init?.method === "POST") w.seated[(JSON.parse(init.body!) as { table_number: number }).table_number] = 2;
          if (w.lose) throw refuse(0, "", "se perdió la respuesta");
          return layout() as T;
        } finally { w.busy--; }
      },
    };
    return createLayoutSaver(ports);
  };
  return { w, screen };
}
async function opened() {
  const { w, screen } = world();
  const saver = screen();
  const stop = saver.start();
  await settle();
  return { w, screen, saver, stop, shown: () => numbers(saver.getState().plan) };
}

test("varios cambios seguidos se guardan juntos y lo que se cambia mientras se guarda sale después, de uno en uno", async () => {
  const { w, saver } = await opened();
  saver.change(add(2));
  await pass(SAVE_MS - 1);
  saver.change(add(3));
  await pass(SAVE_MS - 1);
  assert.equal(w.sent.length, 0);
  let release = () => {};
  w.hold = new Promise((done) => { release = done; });
  await pass(1);
  saver.change(add(4));
  await pass(SAVE_MS);
  assert.equal(saver.getState().saving, true);
  w.hold = null;
  release();
  await settle();
  assert.deepEqual(w.sent.map(numbers), [[1, 2, 3], [1, 2, 3, 4]]);
  assert.deepEqual([w.most, saver.isDirty(), saver.getState().saving, numbers(w)], [1, false, false, [1, 2, 3, 4]]);
});

test("si alguien más cambió el croquis se carga el suyo, sin historial que lo borre", async () => {
  const { w, saver, shown } = await opened();
  Object.assign(w, { version: 7, tables: [table(1), table(9)] });
  saver.change(add(2));
  await pass(SAVE_MS);
  assert.deepEqual([shown(), saver.getState().past, saver.getState().error, saver.isDirty()], [[1, 9], [], "Alguien más cambió el croquis", false]);
});

test("sin red se conserva lo dibujado y se guarda solo al volver", async () => {
  const { w, saver, shown } = await opened();
  w.online = false;
  saver.change(add(2));
  await pass(SAVE_MS);
  assert.match(saver.getState().error, /No se pudo guardar/);
  assert.deepEqual([shown(), saver.isDirty()], [[1, 2], true]);
  w.online = true;
  await pass(RETRY_MS);
  assert.deepEqual([numbers(w), saver.isDirty(), saver.getState().error], [[1, 2], false, ""]);
});

test("una mesa que quizá se guardó y luego se deshizo se quita también en el servidor", async () => {
  const { w, saver, shown } = await opened();
  w.lose = true;
  saver.change(add(2));
  await pass(SAVE_MS);
  assert.deepEqual(numbers(w), [1, 2]);
  w.lose = false;
  saver.undo();
  assert.equal(saver.isDirty(), true); // se ve igual que lo guardado, pero no se sabe qué tiene el servidor
  await pass(SAVE_MS);
  assert.deepEqual([w.sent.at(-1)!.removed, numbers(w), shown(), saver.isDirty()], [[2], [1], [1], false]);
});

test("al salir sin red queda una copia, que se manda al volver a abrir", async () => {
  const { w, screen, saver, stop } = await opened();
  w.online = false;
  saver.change(add(2));
  stop();
  await settle();
  assert.ok(w.draft);
  const again = screen("b");
  again.start();
  await settle();
  assert.match(again.getState().error, /No se pudo cargar/);
  assert.ok(w.draft);
  w.online = true;
  await pass(RETRY_MS);
  assert.deepEqual([numbers(w), numbers(again.getState().plan), w.draft, again.getState().error], [[1, 2], [1, 2], null, ""]);
});

test("al salir con red no queda copia ni sigue intentando", async () => {
  const { w, saver, stop } = await opened();
  saver.change(add(2));
  stop();
  await settle();
  assert.deepEqual([numbers(w), w.draft], [[1, 2], null]);
  await pass(RETRY_MS);
  assert.equal(w.sent.length, 1);
});

test("si alguien cambió el croquis después de salir, la copia no lo pisa y se avisa", async () => {
  const { w, screen, saver, stop } = await opened();
  w.online = false;
  saver.change(add(2));
  stop();
  await settle();
  Object.assign(w, { online: true, version: 7, tables: [table(9)] });
  const again = screen("b");
  again.start();
  await settle();
  assert.deepEqual([numbers(w), numbers(again.getState().plan), w.draft], [[9], [9], null]);
  assert.match(again.getState().error, /después de que saliste/);
});

test("sentar invitados espera a que se guarde la mesa recién puesta", async () => {
  const { w, saver } = await opened();
  saver.change(add(2));
  assert.ok(await saver.act("seating", { table_number: 2 }));
  assert.deepEqual([w.calls, saver.seatedAt(2)], [["GET", "PUT", "POST /seating"], 2]);
});

test("si no llega la respuesta de sentar a alguien, se vuelve a preguntar cómo quedó", async () => {
  const { w, saver } = await opened();
  w.lose = true;
  assert.equal(await saver.act("seating", { table_number: 1 }), undefined);
  assert.match(saver.getState().error, /No se pudo cambiar a los invitados/);
  assert.equal(saver.seatedAt(1), 0);
  w.lose = false;
  await pass(RETRY_MS);
  assert.deepEqual([saver.seatedAt(1), w.calls.at(-1)], [2, "GET"]);
});

test("deshacer y rehacer; una mesa con invitados no se quita deshaciendo", async () => {
  const { saver, shown } = await opened();
  saver.change(add(2));
  saver.undo();
  assert.deepEqual([shown(), saver.getState().future.length], [[1], 1]);
  saver.redo();
  assert.deepEqual(shown(), [1, 2]);
  await saver.act("seating", { table_number: 2 });
  saver.undo();
  assert.deepEqual(shown(), [1, 2]);
  assert.match(saver.getState().error, /La mesa 2 ya tiene invitados/);
  saver.change(remove(2));
  assert.deepEqual([shown(), saver.getState().future], [[1], []]);
});
