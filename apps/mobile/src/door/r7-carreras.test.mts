// Ronda 7: dos respuestas del salón que se cruzan con el teléfono lleno no olvidan a quien ya entró (Operativo §4 "sin dependencia de internet").
import assert from "node:assert/strict";
import { test } from "node:test";
import { arrivals, type Door, type QueuedEntry, type QueuedVoid } from "./door.ts";
import { createStore, type Ports, type Store } from "./store.ts";

const EV = "ev-1";
const NOW = Date.parse("2026-12-25T02:00:00Z");
const settle = () => new Promise((r) => setTimeout(r, 5));
const gate = () => { let open!: () => void; const wait = new Promise<void>((r) => { open = r; }); return { wait, open }; };

function world() {
  const disk = new Map<string, string>();
  const secrets = new Map<string, string>();
  const salon = new Map<string, Door["guests"][number]["entries"][number]>();
  const w = { online: true, full: false, answers: 0, tenant: "A", get: null as Promise<void> | null, post: null as Promise<void> | null, save: null as Promise<void> | null };
  const door = (): Door => ({
    event: { id: EV, title: "Boda", event_date: "2026-12-24", location: null, status: "CONFIRMED", timezone: "America/Monterrey" }, timezone: "America/Monterrey", public_key: "", contact_phone: null,
    generated_at: new Date(NOW + w.answers++).toISOString(),
    guests: [{ id: "a", qr_code_hash: "h", name: "Ana", group: null, rsvp_status: "CONFIRMED", party_size: 4, table: 1, table_name: null, menu: "", allergies: null, needs_high_chair: false, entries: [...salon.values()] }],
  });
  const ports: Ports = {
    storage: {
      get: async (k) => disk.get(k) ?? null,
      set: async (pairs) => {
        if (pairs.some(([k]) => k.startsWith("door:"))) {
          const full = w.full;
          await w.save;
          if (full) throw new Error("teléfono lleno");
        }
        pairs.forEach(([k, v]) => disk.set(k, v));
      },
      remove: async (keys) => keys.forEach((k) => disk.delete(k)),
      keys: async () => [...disk.keys()],
    },
    secret: { get: async (k) => secrets.get(k) ?? null, set: async (k, v) => void secrets.set(k, v), remove: async (k) => void secrets.delete(k) },
    uuid: () => crypto.randomUUID(),
    now: () => NOW,
    async request(method, path, _token, body) {
      if (!w.online) return { status: 0, body: null };
      if (path === "/auth/login") return { status: 200, body: { access_token: crypto.randomUUID() } };
      if (path === "/me") return { status: 200, body: { full_name: "R", role: "WORKER", tenant: { modules: ["CHECKIN_QR"] } } };
      if (path === "/events") return { status: 200, body: w.tenant === "A" ? [door().event] : [] };
      if (w.tenant !== "A") return { status: 404, body: { detail: "Evento no encontrado" } };
      if (method === "GET") { const reply = { status: 200, body: door() }; await w.get; return reply; }
      const { entries, voids } = body as { entries: QueuedEntry[]; voids: QueuedVoid[] };
      entries.forEach((e) => salon.set(e.id, e));
      const reply = { status: 200, body: { results: entries.map((e) => ({ id: e.id, status: "SAVED", reason: null })), voided: voids.map((v) => v.id), not_voided: [], door: door() } };
      await w.post;
      return reply;
    },
  };
  return { w, ports, disk };
}

/** La puerta abierta, con 2 de los 4 de Ana adentro y esa entrada todavía por mandar. */
async function withEntry() {
  const m = world();
  const s = createStore(m.ports);
  await s.start();
  assert.equal(await s.signIn("p@x", "p"), null);
  assert.equal(await s.openDoor(EV, "P"), null);
  m.w.online = false;
  assert.equal(await s.enter("a", 2, "MANUAL"), "SAVED");
  await s.sync();
  m.w.online = true;
  return { ...m, s };
}
const entered = (s: Store) => arrivals(s.getState().door!, s.getState().queue, s.getState().voids)[0]!.entered;
async function reopenedOffline({ w, ports }: { w: { online: boolean }; ports: Ports }) {
  w.online = false;
  const s = createStore(ports);
  await s.start();
  assert.equal(await s.openDoor(EV, "P"), null);
  return s;
}

test("una respuesta vieja que llega mientras la lista nueva se guarda no saca la entrada del teléfono", async () => {
  const m = await withEntry();
  const post = gate(), save = gate();
  m.w.post = post.wait;
  const sending = m.s.sync();
  await settle();
  Object.assign(m.w, { full: true, save: save.wait });
  const opening = m.s.openDoor(EV, "P");
  await settle();
  post.open();
  await settle();
  save.open();
  await Promise.all([sending, opening]);
  assert.deepEqual([entered(m.s), entered(await reopenedOffline(m))], [2, 2]);
});

test("abrir la puerta con el teléfono lleno no borra la lista más nueva que llegó al mandar la cola", async () => {
  const m = await withEntry();
  const get = gate(), save = gate();
  Object.assign(m.w, { full: true, get: get.wait, save: save.wait });
  const opening = m.s.openDoor(EV, "P");
  await settle();
  get.open();
  await settle();
  const sending = m.s.sync();
  await settle();
  save.open();
  await Promise.all([opening, sending]);
  m.w.online = false;
  assert.equal(entered(m.s), 2);
  assert.equal(await m.s.enter("a", 4, "MANUAL"), "FULL");
  assert.equal(entered(await reopenedOffline(m)), 2);
});

test("una lista vieja que sí se guardó no da por guardada la nueva que no cupo", async () => {
  const m = await withEntry();
  const get = gate(), post = gate(), first = gate(), second = gate();
  Object.assign(m.w, { get: get.wait, post: post.wait, save: first.wait });
  const older = m.s.openDoor(EV, "P");
  await settle();
  const sending = m.s.sync();
  await settle();
  get.open();
  await settle();
  Object.assign(m.w, { full: true, save: second.wait });
  const newer = m.s.openDoor(EV, "P");
  await settle();
  first.open();
  await settle();
  post.open();
  await settle();
  second.open();
  await Promise.all([sending, older, newer]);
  assert.deepEqual([entered(m.s), entered(await reopenedOffline(m))], [2, 2]);
});

test("cerrar sesión no le deja a la siguiente cuenta entradas que el salón ya recibió", async () => {
  const m = await withEntry();
  m.w.full = true;
  await m.s.sync();
  m.w.full = false;
  await m.s.signOut();
  m.w.tenant = "B";
  assert.equal(await m.s.signIn("otro@y", "p"), null);
  const next = createStore(m.ports);
  await next.start();
  await next.sync();
  assert.deepEqual([next.getState().queue, next.getState().stuck], [[], ""]);
});
