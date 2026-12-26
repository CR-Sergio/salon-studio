// Vecinos del #130 en la puerta: teléfono lleno al sincronizar, lista guardada dañada y aviso de sesión cerrada (#129). `npm test`.
import assert from "node:assert/strict";
import { test } from "node:test";
import { arrivals, type Door } from "./door.ts";
import { createStore, type Ports, type Store } from "./store.ts";

const EV = "ev-1";
const NOW = Date.parse("2026-12-25T02:00:00Z");

function world() {
  const disk = new Map<string, string>();
  const secrets = new Map<string, string>();
  const w = { online: true, full: false, noRoomForList: false, revoked: false, tick: 0, slowPost: null as Promise<void> | null, saved: new Map<string, { id: string; guest_id: string; people: number; gate: string; method: "MANUAL"; entered_at: string }>() };
  const door = (): Door => ({
    event: { id: EV, title: "Boda", event_date: "2026-12-24", location: null, status: "CONFIRMED", timezone: "America/Monterrey" }, timezone: "America/Monterrey", public_key: "k", contact_phone: null,
    generated_at: new Date(NOW + w.tick++).toISOString(),
    guests: [{ id: "a", qr_code_hash: "h", name: "Ana", group: null, rsvp_status: "CONFIRMED", party_size: 4, table: 1, table_name: null, menu: "", allergies: null, needs_high_chair: false,
      entries: [...w.saved.values()] }],
  });
  const ports: Ports = {
    storage: {
      get: async (k) => disk.get(k) ?? null,
      set: async (pairs) => { if (w.full || (w.noRoomForList && pairs.some(([k]) => k.startsWith("door:")))) throw new Error("disco lleno"); pairs.forEach(([k, v]) => disk.set(k, v)); },
      remove: async (keys) => keys.forEach((k) => disk.delete(k)),
      keys: async () => [...disk.keys()],
    },
    secret: { get: async (k) => secrets.get(k) ?? null, set: async (k, v) => void secrets.set(k, v), remove: async (k) => void secrets.delete(k) },
    uuid: () => crypto.randomUUID(),
    now: () => NOW,
    async request(method, path, _token, body) {
      if (!w.online) return { status: 0, body: null };
      if (path === "/auth/login") return { status: 200, body: { access_token: "t" } };
      if (w.revoked) return { status: 401, body: { detail: { code: "SESSION_REVOKED", message: "Tu sesión ya no es válida. Vuelve a entrar." } } };
      if (path === "/me") return { status: 200, body: { full_name: "Recepción", role: "WORKER", tenant: { modules: ["CHECKIN_QR"] } } };
      if (method === "GET") return { status: 200, body: path === "/events" ? [door().event] : door() };
      const { entries } = body as { entries: (typeof w.saved extends Map<string, infer E> ? E : never)[] };
      for (const e of entries) if (!w.saved.has(e.id)) w.saved.set(e.id, e); // como el core-api: reenviar el mismo id no duplica
      const reply = { status: 200, body: { results: entries.map((e) => ({ id: e.id, status: "SAVED", reason: null })), voided: [], not_voided: [], door: door() } };
      await w.slowPost;
      return reply;
    },
  };
  return { w, ports, disk };
}

async function opened(ports: Ports): Promise<Store> {
  const store = createStore(ports);
  await store.start();
  assert.equal(await store.signIn("puerta@salon.example", "p"), null);
  assert.equal(await store.openDoor(EV, "Principal"), null);
  return store;
}
const entered = (store: Store) => arrivals(store.getState().door!, store.getState().queue, store.getState().voids)[0]!.entered;

async function syncedWithAFullPhone() {
  const made = world();
  const store = await opened(made.ports);
  made.w.online = false;
  assert.equal(await store.enter("a", 2, "MANUAL"), "SAVED");
  await store.sync();
  Object.assign(made.w, { online: true, full: true });
  await store.sync();
  return { ...made, store };
}

/** Cerrar la app y volver a abrir la puerta sin red. */
async function reopenedOffline(ports: Ports, w: ReturnType<typeof world>["w"]) {
  w.online = false;
  const store = createStore(ports);
  await store.start();
  assert.equal(await store.openDoor(EV, "Principal"), null);
  return store;
}

test("teléfono lleno al sincronizar: el servidor contestó, así que hay conexión y la cola se vacía", async () => {
  const { w, store } = await syncedWithAFullPhone();
  const { connection, queue } = store.getState();
  assert.deepEqual([connection, queue.length, entered(store), w.saved.size], ["ONLINE", 0, 2, 1]);
});

test("teléfono lleno al sincronizar: al reabrir sin red la entrada sigue contada una vez, y al volver la red no se duplica", async () => {
  const { w, ports } = await syncedWithAFullPhone();
  const store = await reopenedOffline(ports, w);
  assert.equal(entered(store), 2);
  Object.assign(w, { online: true, full: false });
  await store.sync();
  assert.deepEqual([store.getState().queue.length, entered(store), w.saved.size], [0, 2, 1]);
});

test("teléfono lleno: cerrar la puerta y volver a abrirla no olvida a quien ya entró", async () => {
  const { store } = await syncedWithAFullPhone();
  store.closeDoor();
  assert.equal(await store.openDoor(EV, "Principal"), null);
  assert.equal(entered(store), 2);
});

test("al liberar espacio se guarda la lista y la cola queda vacía también en el teléfono", async () => {
  const { w, ports, store, disk } = await syncedWithAFullPhone();
  w.full = false;
  await store.sync();
  assert.equal(disk.get("queue"), "[]");
  assert.equal(entered(await reopenedOffline(ports, w)), 2);
});

test("teléfono lleno: una respuesta vieja que llega tarde no saca del teléfono a quien ya entró", async () => {
  const { w, ports, store } = await syncedWithAFullPhone();
  w.full = false;
  w.online = false;
  assert.equal(await store.enter("a", 1, "MANUAL"), "SAVED");
  await store.sync();
  let release!: () => void;
  Object.assign(w, { online: true, noRoomForList: true, slowPost: new Promise<void>((done) => { release = done; }) });
  const sending = store.sync();
  assert.equal(await store.openDoor(EV, "Principal"), null); // una lista más nueva contesta antes, y tampoco cabe
  release();
  await sending;
  assert.equal(entered(await reopenedOffline(ports, w)), 3);
});

for (const damaged of [`door:${EV}`, `door:${EV}:0`]) {
  test(`lista guardada dañada (${damaged}): sin red avisa en vez de reventar, y con red se baja otra vez`, async () => {
    const { w, ports, disk } = world();
    await opened(ports);
    disk.set(damaged, '{"a":');
    w.online = false;
    const store = createStore(ports);
    await store.start();
    assert.match((await store.openDoor(EV, "Principal")) ?? "", /Sin conexión/);
    w.online = true;
    assert.equal(await store.openDoor(EV, "Principal"), null);
    assert.equal(store.getState().door?.guests.length, 1);
  });
}

test("cuando el salón cierra la sesión, la pantalla de entrada tiene por qué; al volver a entrar se quita", async () => {
  const { w, ports } = world();
  const store = await opened(ports);
  w.revoked = true;
  await store.sync();
  assert.equal(store.getState().user, null);
  assert.match(store.getState().closedWhy ?? "", /contraseña/);
  w.revoked = false;
  assert.equal(await store.signIn("puerta@salon.example", "p"), null);
  assert.equal(store.getState().closedWhy, "");
});
