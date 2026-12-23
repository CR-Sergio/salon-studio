// Cola sin conexión: lo que entra por la puerta no se pierde ni se duplica. `npm test`.
import assert from "node:assert/strict";
import { test } from "node:test";
import type { Door, DoorGuest, QueuedEntry } from "./door.ts";
import { arrivals } from "./door.ts";
import { createStore, type Ports, type Reply } from "./store.ts";

const NOW = Date.parse("2026-12-25T02:00:00Z"); // 20:00 en Monterrey
const row = (id: string, over: Partial<DoorGuest> = {}): DoorGuest => ({
  id, qr_code_hash: "h", name: `Fila ${id}`, group: null, rsvp_status: "CONFIRMED", party_size: 4, table: 1, table_name: null, menu: "", allergies: null, needs_high_chair: false, entries: [], ...over,
});

/** Un servidor como core-api: idempotente por id de entrada; `online`, `status` y `lose` simulan la red. */
function world(guests = [row("a"), row("b")]) {
  const disk = new Map<string, string>();
  const secrets = new Map<string, string>();
  const w = { online: true, status: 200, lose: false, clock: NOW, serverClock: NOW, reject: "", received: [] as string[], disk, secrets, failWrites: false, eventDate: "2026-12-24", role: "ADMIN" };
  const saved = new Map<string, QueuedEntry>();
  let n = 0;
  const door = (): Door => ({
    event: { id: "ev", title: "Boda", event_date: w.eventDate, location: null, status: "CONFIRMED" }, timezone: "America/Monterrey", public_key: "k", contact_phone: null,
    generated_at: new Date(w.serverClock).toISOString(), guests: guests.map((g) => ({ ...g, entries: [...saved.values()].filter((e) => e.guest_id === g.id) })),
  });
  const ports: Ports = {
    storage: {
      get: async (k) => disk.get(k) ?? null,
      set: async (pairs) => { if (w.failWrites) throw new Error("disco lleno"); pairs.forEach(([k, v]) => disk.set(k, v)); },
      remove: async (keys) => keys.forEach((k) => disk.delete(k)),
      keys: async () => [...disk.keys()],
    },
    secret: { get: async (k) => secrets.get(k) ?? null, set: async (k, v) => void secrets.set(k, v), remove: async (k) => void secrets.delete(k) },
    uuid: () => `id-${++n}-${Math.random()}`,
    now: () => w.clock,
    async request(method, path, _token, body): Promise<Reply> {
      if (!w.online) return { status: 0, body: null };
      if (w.status !== 200) return { status: w.status, body: { detail: "No" } };
      if (path === "/auth/login") return { status: 200, body: { access_token: "t" } };
      if (path === "/me") return { status: 200, body: { full_name: "Mariana", role: w.role, tenant: { modules: ["CHECKIN_QR"] } } };
      if (path === "/events") return { status: 200, body: [door().event] };
      if (method === "GET") return { status: 200, body: door() };
      const { entries } = body as { entries: QueuedEntry[] };
      const results = entries.map((e) => {
        w.received.push(e.id);
        if (!w.reject) saved.set(e.id, e);
        return { id: e.id, status: w.reject ? "REJECTED" : "SAVED", reason: w.reject || null };
      });
      return w.lose ? { status: 0, body: null } : { status: 200, body: { results, door: door() } };
    },
  };
  return { w, ports, saved };
}
async function atTheDoor(guests?: DoorGuest[]) {
  const x = world(guests);
  const store = createStore(x.ports);
  await store.start();
  assert.equal(await store.signIn("m@x.mx", "p"), null);
  assert.equal(await store.openDoor("ev", "Principal"), null);
  const entered = (id: string) => arrivals(store.getState().door!, store.getState().queue).find((a) => a.guest.id === id)!.entered;
  return { ...x, store, entered };
}

test("sin red la entrada queda en el teléfono, sobrevive a que se cierre la app y se manda al volver", async () => {
  const { w, ports, store, saved } = await atTheDoor();
  w.online = false;
  assert.equal(await store.enter("a", 3, "QR"), "SAVED");
  await store.sync();
  assert.equal(store.getState().connection, "OFFLINE");

  const again = createStore(ports); // la app se cerró y abrió sin conexión
  await again.start();
  assert.equal(await again.openDoor("ev", "Principal"), null);
  assert.equal(arrivals(again.getState().door!, again.getState().queue)[0]!.entered, 3);

  w.online = true;
  await again.sync();
  assert.deepEqual([again.getState().queue.length, again.getState().connection, saved.size], [0, "ONLINE", 1]);
  assert.equal(arrivals(again.getState().door!, [])[0]!.entered, 3);
});

test("si se pierde la respuesta, la misma entrada se reenvía con el mismo id", async () => {
  const { w, store, saved, entered } = await atTheDoor();
  await store.enter("a", 1, "QR");
  w.lose = true;
  await store.sync();
  assert.equal(store.getState().queue.length, 1);
  w.lose = false;
  await store.sync();
  assert.deepEqual([new Set(w.received).size, w.received.length, saved.size, entered("a")], [1, 2, 1, 1]);
});

test("dos toques seguidos no admiten más personas que pases", async () => {
  const { store, entered } = await atTheDoor([row("a", { party_size: 1 })]);
  assert.deepEqual(await Promise.all([store.enter("a", 1, "QR"), store.enter("a", 1, "QR")]), ["SAVED", "FULL"]);
  assert.equal(entered("a"), 1);
});

test("una entrada hecha mientras se sincroniza no se pierde", async () => {
  const { store, saved, entered } = await atTheDoor();
  await store.enter("a", 1, "QR");
  const sync = store.sync();
  await store.enter("b", 2, "MANUAL");
  await sync;
  await store.sync();
  assert.deepEqual([store.getState().queue.length, saved.size, entered("a"), entered("b")], [0, 2, 1, 2]);
});

test("con la sesión vencida se sigue registrando y al volver a entrar se manda", async () => {
  const { w, store, saved } = await atTheDoor();
  w.status = 401;
  await store.enter("a", 1, "QR");
  await store.sync();
  assert.deepEqual([store.getState().connection, store.getState().queue.length, store.getState().door !== null], ["SIGNED_OUT", 1, true]);
  w.status = 200;
  assert.equal(await store.signIn("m@x.mx", "p"), null);
  await store.sync();
  assert.deepEqual([saved.size, store.getState().queue.length], [1, 0]);
});

test("lo que el servidor rechaza sale de la cola y se avisa con el nombre", async () => {
  const { w, store } = await atTheDoor();
  await store.enter("a", 1, "QR");
  w.reject = "EVENT_CANCELLED";
  await store.sync();
  assert.deepEqual(store.getState().rejected.map((r) => [r.name, r.reason]), [["Fila a", "EVENT_CANCELLED"]]);
  assert.equal(store.getState().queue.length, 0);
});

test("la hora de entrada es la del servidor aunque el reloj del teléfono esté mal", async () => {
  const x = world();
  x.w.clock = NOW - 86_400_000 * 2; // el teléfono cree que es antier
  const store = createStore(x.ports);
  await store.start();
  await store.signIn("m@x.mx", "p");
  await store.openDoor("ev", "Principal");
  assert.equal(await store.enter("a", 1, "QR"), "SAVED");
  assert.equal(store.getState().queue[0]!.entered_at, new Date(NOW).toISOString());
});

test("antes del día del evento no se registran entradas", async () => {
  const { w, store } = await atTheDoor();
  w.eventDate = "2026-12-26";
  await store.sync();
  assert.equal(await store.enter("a", 1, "QR"), "CLOSED");
});

test("si el teléfono no puede guardar, la entrada no se da por buena", async () => {
  const { w, store, entered } = await atTheDoor();
  w.failWrites = true;
  assert.equal(await store.enter("a", 1, "QR"), "NOT_STORED");
  assert.equal(entered("a"), 0);
});

test("una lista grande se guarda por partes y se lee completa", async () => {
  const many = Array.from({ length: 1201 }, (_, i) => row(`g${i}`));
  const { w, ports } = await atTheDoor(many);
  w.online = false;
  const again = createStore(ports);
  await again.start();
  await again.openDoor("ev", "Principal");
  assert.equal(again.getState().door!.guests.length, 1201);
});

test("cerrar sesión borra a los invitados del teléfono, pero no la cola", async () => {
  const { w, store, disk } = await atTheDoor().then((x) => ({ ...x, disk: x.w.disk }));
  await store.signOut();
  assert.deepEqual([...disk.keys()].filter((k) => k.startsWith("door:")), []);
  w.online = false;
  assert.match((await store.signIn("m@x.mx", "p"))!, /internet/);
});

test("un anfitrión no entra a la recepción", async () => {
  const x = world();
  x.w.role = "HOST";
  const store = createStore(x.ports);
  await store.start();
  assert.match((await store.signIn("h@x.mx", "p"))!, /personal del salón/);
  assert.equal(store.getState().user, null);
});
