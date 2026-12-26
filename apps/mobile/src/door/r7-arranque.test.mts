// Arranque con lo guardado dañado y teléfono lleno con la puerta cerrada. `npm test`.
import assert from "node:assert/strict";
import { test } from "node:test";
import type { Door } from "./door.ts";
import { createStore, type Ports, type State } from "./store.ts";

const EV = "ev-1";
const NOW = Date.parse("2026-12-25T02:00:00Z");
const CUT = '[{"id":"e1","event_id":"ev-1","peo';

function world() {
  const disk = new Map<string, string>();
  const secrets = new Map<string, string>();
  const w = { online: true, full: false };
  const door = (): Door => ({
    event: { id: EV, title: "Boda", event_date: "2026-12-24", location: null, status: "CONFIRMED", timezone: "America/Monterrey" }, timezone: "America/Monterrey", public_key: "k", contact_phone: null,
    generated_at: new Date(NOW).toISOString(), guests: [],
  });
  const ports: Ports = {
    storage: {
      get: async (k) => disk.get(k) ?? null,
      set: async (pairs) => { if (w.full) throw new Error("disco lleno"); pairs.forEach(([k, v]) => disk.set(k, v)); },
      remove: async (keys) => keys.forEach((k) => disk.delete(k)),
      keys: async () => [...disk.keys()],
    },
    secret: { get: async (k) => secrets.get(k) ?? null, set: async (k, v) => void secrets.set(k, v), remove: async (k) => void secrets.delete(k) },
    uuid: () => crypto.randomUUID(),
    now: () => NOW,
    async request(method, path) {
      if (!w.online) return { status: 0, body: null };
      if (path === "/auth/login") return { status: 200, body: { access_token: "t" } };
      if (path === "/me") return { status: 200, body: { full_name: "Recepción", role: "WORKER", tenant: { modules: ["CHECKIN_QR"] } } };
      return { status: 200, body: path === "/events" ? [door().event] : door() };
    },
  };
  return { w, ports, disk, secrets };
}

/** Una sesión con la lista bajada; luego se cierra la app. */
async function used() {
  const made = world();
  const store = createStore(made.ports);
  await store.start();
  assert.equal(await store.signIn("puerta@salon.example", "p"), null);
  await store.sync();
  assert.equal(await store.openDoor(EV, "Principal"), null);
  return made;
}
async function restarted(ports: Ports) {
  const store = createStore(ports);
  await store.start();
  return store;
}
const damagedNotice = (s: State) => (s as State & { damaged?: string }).damaged ?? "";
const copies = (disk: Map<string, string>) => [...disk].filter(([k, v]) => k.startsWith("damaged:") && v === CUT).length;

for (const key of ["queue", "voids"]) {
  test(`${key} dañada: la app abre, guarda una copia del texto y avisa`, async () => {
    const { ports, disk } = await used();
    disk.set(key, CUT);
    const store = await restarted(ports);
    assert.equal(store.getState().ready, true);
    assert.match(damagedNotice(store.getState()), /entradas/);
    assert.equal(copies(disk), 1);
    await store.openDoor(EV, "Principal");
    await store.enter("a", 1, "MANUAL");
    await store.sync();
    assert.equal(copies(disk), 1);
    assert.equal(damagedNotice(await restarted(ports).then((s) => s.getState())), "");
  });
}

test("cola dañada con el teléfono lleno: la app abre y el texto original no se pierde", async () => {
  const { w, ports, disk } = await used();
  disk.set("queue", CUT);
  w.full = true;
  const store = await restarted(ports);
  assert.equal(store.getState().ready, true);
  assert.match(damagedNotice(store.getState()), /entradas/);
  assert.equal(disk.get("queue"), CUT);
  w.full = false;
  await store.openDoor(EV, "Principal");
  await store.sync();
  await store.dismissRejected();
  assert.equal(copies(disk), 1);
});

test("eventos dañados: la app abre y con red los vuelve a bajar", async () => {
  const { ports, disk } = await used();
  disk.set("events", CUT);
  const store = await restarted(ports);
  await store.sync();
  assert.equal(store.getState().events.length, 1);
});

test("usuario dañado: la app abre pidiendo entrar, sin las listas de la sesión anterior", async () => {
  const { ports, disk, secrets } = await used();
  disk.set("user", CUT);
  const store = await restarted(ports);
  const { ready, user, events, connection } = store.getState();
  assert.deepEqual([ready, user, events.length, connection, secrets.size], [true, null, 0, "SIGNED_OUT", 0]);
  assert.deepEqual([...disk.keys()].filter((k) => k === "events" || k.startsWith("door:")), []);
  assert.match(damagedNotice(store.getState()), /Vuelve a entrar/);
});

test("teléfono lleno con la puerta cerrada: el servidor contestó, así que no dice «sin conexión»", async () => {
  const { w, ports } = await used();
  const store = await restarted(ports);
  w.full = true;
  await store.sync();
  assert.deepEqual([store.getState().connection, store.getState().events.length], ["ONLINE", 1]);
});
