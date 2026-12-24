// Cola sin conexión: lo que entra por la puerta no se pierde ni se duplica. `npm test`.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import type { Door, DoorGuest, QueuedEntry } from "./door.ts";
import { arrivals } from "./door.ts";
import { createStore, type Ports, type Reply } from "./store.ts";

/** El pase bueno que firmó core-api (tests/test_pass_vectors.py). */
const V = JSON.parse(readFileSync(path.join(import.meta.dirname, "pass-vectors.json"), "utf8")) as { public_key: string; event_id: string; guest_id: string; qr_code_hash: string; cases: { name: string; token: string }[] };
const PASS = V.cases.find((c) => c.name === "good")!.token;
const EV = V.event_id;
const NOW = Date.parse("2026-12-25T02:00:00Z"); // 20:00 en Monterrey
const row = (id: string, over: Partial<DoorGuest> = {}): DoorGuest => ({
  id, qr_code_hash: "h", name: `Fila ${id}`, group: null, rsvp_status: "CONFIRMED", party_size: 4, table: 1, table_name: null, menu: "", allergies: null, needs_high_chair: false, entries: [], ...over,
});

/** Un servidor como core-api: idempotente por id de entrada; `online`, `status` y `lose` simulan la red. */
function world(guests = [row("a"), row("b")]) {
  const disk = new Map<string, string>();
  const secrets = new Map<string, string>();
  const w = { online: true, status: 200, lose: false, clock: NOW, serverClock: NOW, reject: "", received: [] as string[], voided: [] as string[], disk, secrets, failWrites: false, eventDate: "2026-12-24", role: "ADMIN" };
  const saved = new Map<string, QueuedEntry>();
  const dead = new Set<string>();
  let n = 0;
  const door = (): Door => ({
    event: { id: EV, title: "Boda", event_date: w.eventDate, location: null, status: "CONFIRMED", timezone: "America/Monterrey" }, timezone: "America/Monterrey", public_key: V.public_key, contact_phone: null,
    generated_at: new Date(w.serverClock).toISOString(), guests: guests.map((g) => ({ ...g, entries: [...saved.values()].filter((e) => e.guest_id === g.id && !dead.has(e.id)) })),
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
      const { entries, voids } = body as { entries: QueuedEntry[]; voids: { id: string; guest_id: string }[] };
      if (entries.length > 200 || voids.length > 200) return { status: 422, body: { detail: "Demasiadas" } };
      const results = entries.map((e) => {
        w.received.push(e.id);
        if (!w.reject) saved.set(e.id, e);
        return { id: e.id, status: w.reject ? "REJECTED" : "SAVED", reason: w.reject || null };
      });
      for (const v of voids) { w.voided.push(v.id); if (saved.has(v.id)) dead.add(v.id); }
      w.serverClock += 1;
      return w.lose ? { status: 0, body: null } : { status: 200, body: { results, voided: voids.map((v) => v.id), not_voided: [], door: door() } };
    },
  };
  return { w, ports, saved };
}
async function atTheDoor(guests?: DoorGuest[]) {
  const x = world(guests);
  const store = createStore(x.ports);
  await store.start();
  assert.equal(await store.signIn("m@x.mx", "p"), null);
  assert.equal(await store.openDoor(EV, "Principal"), null);
  const entered = (id: string) => arrivals(store.getState().door!, store.getState().queue, store.getState().voids).find((a) => a.guest.id === id)!.entered;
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
  assert.equal(await again.openDoor(EV, "Principal"), null);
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
  await store.openDoor(EV, "Principal");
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
  await again.openDoor(EV, "Principal");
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

const day = 86_400_000;
test("cerrar sesión también borra los avisos de entradas rechazadas, que llevan nombres", async () => {
  const { w, store, disk } = await (async () => { const x = await atTheDoor(); return { ...x, disk: x.w.disk }; })();
  await store.enter("a", 1, "QR"); w.reject = "EVENT_CANCELLED"; await store.sync();
  await store.signOut();
  assert.equal(disk.get("rejected") ?? "[]", "[]");
  assert.equal(store.getState().rejected.length, 0);
});
test("un teléfono adelantado cinco días no borra la lista de hoy al reiniciar sin red", async () => {
  const x = world(); x.w.clock = NOW + 5 * day;
  const s = createStore(x.ports); await s.start(); await s.signIn("m@x.mx", "p"); await s.openDoor(EV, "P");
  x.w.online = false;
  const again = createStore(x.ports); await again.start();
  assert.equal(await again.openDoor(EV, "P"), null);
});
test("una lista vieja que llega tarde no borra una entrada que ya se mandó", async () => {
  const x = world(); const s = createStore(x.ports); await s.start(); await s.signIn("m@x.mx", "p"); await s.openDoor(EV, "P");
  x.w.online = false; await s.enter("a", 4, "QR"); s.closeDoor(); x.w.online = true;
  const real = x.ports.request; let release!: () => void; const hold = new Promise<void>((r) => { release = r; });
  x.ports.request = async (m, p, t, b) => { const r = structuredClone(await real(m, p, t, b)); if (m === "GET" && p.endsWith("/door")) await hold; return r; };
  const opening = s.openDoor(EV, "P"); await new Promise((r) => setTimeout(r, 5));
  await s.sync(); release(); await opening;
  x.w.online = false;
  assert.equal(await s.enter("a", 4, "QR"), "FULL");
});
test("al cancelarse el evento los nombres salen del teléfono", async () => {
  const x = await atTheDoor(); const real = x.ports.request;
  x.ports.request = async (m, p, t, b) => { const r = structuredClone(await real(m, p, t, b)); if (p.endsWith("/door")) { (r.body as Door).guests = []; (r.body as Door).event.status = "CANCELLED"; } return r; };
  await x.store.sync();
  assert.equal([...x.w.disk.entries()].some(([k, v]) => k.startsWith("door:") && v.includes("Fila a")), false);
});
test("la lista de un evento que ya pasó se borra sin reiniciar la app", async () => {
  const x = await atTheDoor(); x.store.closeDoor(); x.w.clock += 10 * day; x.w.serverClock += 10 * day;
  await x.store.sync();
  assert.equal([...x.w.disk.keys()].some((k) => k.startsWith("door:")), false);
});
test("si entra otra persona con la puerta abierta, la puerta se cierra", async () => {
  const x = await atTheDoor(); x.w.status = 401; await x.store.sync(); x.w.status = 200;
  await x.store.signIn("otro@y.mx", "p");
  assert.equal(x.store.getState().door, null);
});

test("abrir la puerta mientras se sincroniza no pierde la entrada", async () => {
  const x = world(); const s = createStore(x.ports); await s.start(); await s.signIn("m@x.mx", "p"); await s.openDoor(EV, "P");
  x.w.online = false; await s.enter("a", 4, "QR"); s.closeDoor(); x.w.online = true;
  const real = x.ports.request; let posted!: () => void; const post = new Promise<void>((r) => { posted = r; });
  x.ports.request = async (m, p, t, b) => {
    if (m === "POST") { await new Promise((r) => setTimeout(r, 5)); const r = structuredClone(await real(m, p, t, b)); setTimeout(posted, 5); return r; }
    const r = structuredClone(await real(m, p, t, b)); if (p.endsWith("/door")) await Promise.race([post, new Promise((r) => setTimeout(r, 50))]); return r; };
  const syncing = s.sync(); const opening = s.openDoor(EV, "P"); await syncing; await opening;
  x.w.online = false;
  assert.equal(await s.enter("a", 4, "QR"), "FULL");
});

/** Otra puerta registra directo en el servidor. */
const elsewhere = (saved: Map<string, QueuedEntry>, guest_id: string, people: number) =>
  saved.set(`otra-${saved.size}`, { id: `otra-${saved.size}`, event_id: EV, guest_id, people, method: "QR", gate: "Jardín", entered_at: new Date(NOW).toISOString() });

test("con red, un pase usado en otra puerta ya no entra aquí", async () => {
  const { store, saved } = await atTheDoor();
  elsewhere(saved, "a", 4);
  await store.refresh();
  assert.equal(await store.enter("a", 1, "QR"), "FULL");
});

test("si el servidor no contesta a tiempo, la puerta sigue con la lista del teléfono", async () => {
  const { ports, store } = await atTheDoor();
  ports.request = () => new Promise(() => undefined);
  const start = Date.now();
  await store.refresh();
  assert.ok(Date.now() - start < 2_500);
  const again = Date.now();
  await store.refresh(); // al tocar «Registrar» no se vuelve a esperar
  assert.ok(Date.now() - again < 500);
  assert.equal(await store.enter("a", 1, "QR"), "SAVED");
});

test("lo pendiente se manda aunque la puerta ya esté cerrada, y el rechazo conserva el nombre", async () => {
  const { w, store } = await atTheDoor();
  w.online = false;
  await store.enter("a", 1, "QR");
  store.closeDoor();
  w.online = true;
  w.reject = "EVENT_CANCELLED";
  await store.sync();
  assert.deepEqual([store.getState().queue.length, store.getState().rejected.map((r) => r.name)], [0, ["Fila a"]]);
});

test("una respuesta que llega después de cerrar sesión no vuelve a dejar nombres en el teléfono", async () => {
  const { w, ports, store } = await atTheDoor();
  const real = ports.request;
  let release!: () => void;
  const hold = new Promise<void>((r) => { release = r; });
  ports.request = async (...a) => { const r = await real(...a); await hold; return r; };
  const syncing = store.sync();
  await store.signOut();
  release();
  await syncing;
  assert.deepEqual([[...w.disk.keys()].filter((k) => k.startsWith("door:")), store.getState().connection], [[], "SIGNED_OUT"]);
});

test("cerrar sesión borra la llave del teléfono y conserva la lista que todavía debe entradas", async () => {
  const { w, store } = await atTheDoor();
  w.online = false;
  await store.enter("a", 1, "QR");
  await store.signOut();
  assert.deepEqual([w.secrets.size, store.getState().queue.length, w.disk.has(`door:${EV}`)], [0, 1, true]);
});

test("si entra otra persona no ve los eventos ni la lista de la anterior", async () => {
  const { w, store } = await atTheDoor();
  await store.sync();
  assert.equal(await store.signIn("otro@y.mx", "p"), null);
  assert.deepEqual([store.getState().events, [...w.disk.keys()].filter((k) => k.startsWith("door:"))], [[], []]);
});

test("sin el módulo en el plan del salón no se entra a la recepción", async () => {
  const x = world();
  const real = x.ports.request;
  x.ports.request = async (m, p, t, b) => (p === "/me" ? { status: 200, body: { full_name: "M", role: "ADMIN", tenant: { modules: ["CORE"] } } } : real(m, p, t, b));
  const store = createStore(x.ports);
  await store.start();
  assert.match((await store.signIn("m@x.mx", "p"))!, /plan de tu salón/);
});

const tick = (ms: number) => new Promise((r) => setTimeout(r, ms));
const names = (x: { w: { disk: Map<string, string> } }) => [...x.w.disk.keys()].filter((k) => k.startsWith("door:"));

test("cerrar sesión con el teléfono lleno también borra a los invitados", async () => {
  const x = await atTheDoor(); x.w.failWrites = true;
  await x.store.signOut();
  assert.deepEqual([x.store.getState().user, names(x)], [null, []]);
});

test("si la app muere a media salida, la siguiente cuenta termina de limpiar", async () => {
  const x = await atTheDoor(); await x.store.sync();
  const rm = x.ports.storage.remove; let n = 0;
  x.ports.storage.remove = async (k) => { if (++n > 1) return new Promise(() => undefined); return rm(k); };
  void x.store.signOut(); await tick(20);
  x.ports.storage.remove = rm;
  const again = createStore(x.ports); await again.start();
  assert.equal(await again.signIn("otro@y.mx", "p"), null);
  assert.deepEqual(names(x), []);
});

test("cerrar sesión mientras se guarda un rechazo no deja el nombre", async () => {
  const x = await atTheDoor(); await x.store.enter("a", 1, "QR"); x.w.reject = "EVENT_CANCELLED";
  const set = x.ports.storage.set; x.ports.storage.set = async (p) => { await tick(20); return set(p); };
  const s = x.store.sync(); await tick(5);
  await x.store.signOut(); await s; await tick(60);
  assert.deepEqual([x.store.getState().rejected, x.w.disk.get("rejected") ?? "[]"], [[], "[]"]);
});

test("cerrar sesión mientras se abre la puerta no la abre ni guarda la lista", async () => {
  const x = world(); const s = createStore(x.ports); await s.start(); await s.signIn("m@x.mx", "p"); await s.sync();
  const set = x.ports.storage.set; x.ports.storage.set = async (p) => { await tick(20); return set(p); };
  const o = s.openDoor(EV, "P"); await tick(5); await s.signOut(); await o; await tick(60);
  assert.deepEqual([s.getState().door, names(x)], [null, []]);
});

test("lo que otro salón rechaza no deja sin red a la cuenta nueva", async () => {
  const x = await atTheDoor(); x.w.online = false; await x.store.enter("a", 1, "QR"); await x.store.signOut(); x.w.online = true;
  const real = x.ports.request;
  x.ports.request = async (m, p, t, b) => m === "POST" && p.includes(`/${EV}/`) ? { status: 404, body: { detail: "Evento no encontrado" } } : real(m, p, t, b);
  await x.store.signIn("otro@y.mx", "p"); await x.store.sync();
  assert.deepEqual([x.store.getState().connection, x.store.getState().queue.length], ["ONLINE", 1]);
});

test("con entradas pendientes y red lenta, cerrar sesión no deja abrir la puerta", async () => {
  const x = await atTheDoor(); x.w.online = false; await x.store.enter("a", 1, "QR"); x.store.closeDoor();
  let release!: () => void; const hold = new Promise<void>((r) => { release = r; });
  x.ports.request = async () => { await hold; return { status: 0, body: null }; };
  const o = x.store.openDoor(EV, "P"); await tick(20);
  await x.store.signOut(); release(); await o;
  const s = x.store.getState();
  assert.equal(s.door, null);
});

test("la cuenta nueva no espera una petición colgada de la anterior", async () => {
  const x = await atTheDoor();
  const real = x.ports.request;
  x.ports.request = () => new Promise(() => undefined);
  void x.store.sync();
  x.ports.request = real;
  await x.store.signOut();
  await x.store.signIn("otro@y.mx", "p");
  await x.store.sync();
  assert.equal(x.store.getState().events.length, 1);
});

test("si el salón no recibe lo pendiente, la lista de eventos dice por qué", async () => {
  const x = await atTheDoor();
  x.w.online = false;
  await x.store.enter("a", 1, "QR");
  x.store.closeDoor();
  x.w.online = true;
  const real = x.ports.request;
  x.ports.request = async (m, p, t, b) => (m === "POST" ? { status: 403, body: { detail: "No está en tu plan" } } : real(m, p, t, b));
  await x.store.sync();
  assert.deepEqual([x.store.getState().stuck, x.store.getState().connection], ["No está en tu plan", "ONLINE"]);
  x.ports.request = real;
  await x.store.sync();
  assert.deepEqual([x.store.getState().stuck, x.store.getState().queue.length], ["", 0]);
});

test("al cerrar sesión no quedan en el disco los eventos ni la puerta", async () => {
  const x = await atTheDoor();
  x.store.closeDoor();
  await x.store.sync();
  assert.ok(x.w.disk.has("events") && x.w.disk.has("gate"));
  await x.store.signOut();
  assert.deepEqual(["events", "gate", "user"].filter((k) => x.w.disk.has(k)), []);
});

test("al arrancar se borra la lista de un evento que pasó hace más de 3 días", async () => {
  const x = await atTheDoor();
  x.w.clock += 5 * day;
  await createStore(x.ports).start();
  assert.deepEqual(names(x), []);
});

test("tras un corte breve, el primer escaneo ya sabe lo que entró por la otra puerta", async () => {
  const { w, store, saved } = await atTheDoor();
  w.online = false;
  await store.sync();
  assert.equal(store.getState().connection, "OFFLINE");
  w.online = true;
  elsewhere(saved, "a", 4);
  await store.refresh();
  assert.equal(await store.enter("a", 1, "QR"), "FULL");
});

test("cerrar sesión a la mitad de guardar la lista no la deja en el teléfono", async () => {
  const x = await atTheDoor();
  const keys = x.ports.storage.keys;
  let first = true;
  x.ports.storage.keys = async () => { const slow = first; first = false; const k = await keys(); if (slow) await tick(30); return k; };
  const syncing = x.store.sync();
  await tick(5);
  await x.store.signOut();
  await syncing;
  await tick(40);
  assert.deepEqual(names(x), []);
});

const paid = (over: Partial<DoorGuest> = {}) => row(V.guest_id, { qr_code_hash: V.qr_code_hash, ...over });

test("un pase de una persona entra al escanearlo; el segundo escaneo dice que ya se usó", async () => {
  const { store, saved } = await atTheDoor([paid({ party_size: 1 })]);
  assert.partialDeepStrictEqual(await store.scanned(PASS), { kind: "IN", guestId: V.guest_id, people: 1 });
  await store.sync();
  assert.deepEqual([saved.size, await store.scanned(PASS)], [1, { kind: "USED", guestId: V.guest_id }]);
});

test("un pase de varias personas pregunta cuántas entran y no registra a nadie todavía", async () => {
  const { store, entered } = await atTheDoor([paid()]);
  assert.deepEqual(await store.scanned(PASS), { kind: "ASK", guestId: V.guest_id, method: "QR" });
  assert.equal(entered(V.guest_id), 0);
  assert.partialDeepStrictEqual(await store.admit(V.guest_id, 3, "QR"), { kind: "IN", guestId: V.guest_id, people: 3 });
  assert.equal(entered(V.guest_id), 3);
});

test("quien confirmó después de abrir la puerta entra: antes de rechazarlo se pregunta al salón", async () => {
  const guests = [paid({ qr_code_hash: null, rsvp_status: "PENDING" })];
  const { w, store } = await atTheDoor(guests);
  guests[0] = paid();
  w.online = false;
  assert.deepEqual(await store.scanned(PASS), { kind: "INVALID", reason: "NOT_CONFIRMED" });
  w.online = true;
  assert.deepEqual(await store.scanned(PASS), { kind: "ASK", guestId: V.guest_id, method: "QR" });
});

test("si otra puerta dejó pasar a parte del grupo mientras se elegía cuántos, se vuelve a preguntar", async () => {
  const { store, saved, entered } = await atTheDoor([paid()]);
  const elsewhere = (id: string, people: number) => saved.set(id, { id, event_id: EV, guest_id: V.guest_id, people, method: "QR", gate: "Jardín", entered_at: new Date(NOW).toISOString() });
  elsewhere("x", 3);
  assert.deepEqual(await store.admit(V.guest_id, 4, "QR"), { kind: "ASK", guestId: V.guest_id, method: "QR", changed: true });
  elsewhere("y", 1);
  assert.deepEqual(await store.admit(V.guest_id, 1, "QR"), { kind: "USED", guestId: V.guest_id });
  assert.equal(entered(V.guest_id), 4);
});

test("antes del día del evento ni el escaneo ni la lista dejan pasar", async () => {
  const { w, store } = await atTheDoor([paid({ party_size: 1 })]);
  assert.deepEqual(store.byHand(V.guest_id), { kind: "ASK", guestId: V.guest_id, method: "MANUAL" });
  w.eventDate = "2026-12-31";
  await store.sync();
  assert.deepEqual([await store.scanned(PASS), store.byHand(V.guest_id)], [{ kind: "CLOSED" }, { kind: "CLOSED" }]);
});

test("un código que no es de aquí se rechaza, y sin puerta abierta no se contesta nada", async () => {
  const { store } = await atTheDoor([paid()]);
  assert.deepEqual(await store.scanned("https://example.com"), { kind: "INVALID", reason: "FORMAT" });
  store.closeDoor();
  assert.equal(await store.scanned(PASS), null);
});

test("con red, un pase que ya se usó en otra puerta no se pone en verde al escanearlo", async () => {
  const { store, saved } = await atTheDoor([paid({ party_size: 1 })]);
  saved.set("x", { id: "x", event_id: EV, guest_id: V.guest_id, people: 1, method: "QR", gate: "Jardín", entered_at: new Date(NOW).toISOString() });
  assert.deepEqual(await store.scanned(PASS), { kind: "USED", guestId: V.guest_id });
});

test("antes del día del evento, un pase de varias personas ni siquiera pregunta cuántas entran", async () => {
  const { w, store } = await atTheDoor([paid()]);
  w.eventDate = "2026-12-31";
  await store.sync();
  assert.deepEqual(await store.scanned(PASS), { kind: "CLOSED" });
});

test("un trabajador entra a la recepción", async () => {
  const x = world();
  x.w.role = "WORKER";
  const store = createStore(x.ports);
  await store.start();
  assert.equal(await store.signIn("w@x.mx", "p"), null);
  assert.equal(store.getState().user!.role, "WORKER");
});

const lastEntry = (store: { getState(): { door: Door | null; queue: QueuedEntry[] } }) => arrivals(store.getState().door!, store.getState().queue)[0]!.entries.at(-1)!.id;

test("anular sin red devuelve los lugares, sobrevive a que se cierre la app y se manda junto con su entrada", async () => {
  const { w, ports, store, entered } = await atTheDoor();
  w.online = false;
  await store.enter("a", 4, "QR");
  assert.equal(await store.annul("a", lastEntry(store)), true);
  assert.equal(entered("a"), 0);
  assert.equal(await store.enter("a", 1, "QR"), "SAVED"); // la buena
  await store.sync();

  const again = createStore(ports);
  await again.start();
  await again.openDoor(EV, "Principal");
  const now = () => arrivals(again.getState().door!, again.getState().queue, again.getState().voids)[0]!.entered;
  assert.equal(now(), 1);
  w.online = true;
  await again.sync();
  assert.deepEqual([again.getState().queue.length, again.getState().voids.length, w.received.length, w.voided.length, now()], [0, 0, 2, 1, 1]);
});

test("se anula una entrada que ya estaba en el salón, y si se pierde la respuesta se vuelve a mandar", async () => {
  const { w, store, entered } = await atTheDoor();
  await store.enter("a", 3, "QR");
  await store.sync();
  w.lose = true;
  await store.annul("a", lastEntry(store));
  await store.sync();
  assert.deepEqual([entered("a"), store.getState().voids.length], [0, 1]);
  w.lose = false;
  await store.sync();
  assert.deepEqual([entered("a"), store.getState().voids.length, new Set(w.voided).size], [0, 0, 1]);
});

test("una entrada anulada que el salón rechaza no deja aviso", async () => {
  const { w, store } = await atTheDoor();
  w.online = false;
  await store.enter("a", 1, "QR");
  await store.annul("a", lastEntry(store));
  await store.sync(); // termina el intento sin red
  w.online = true;
  w.reject = "UNKNOWN_GUEST";
  await store.sync();
  assert.deepEqual([store.getState().rejected.length, store.getState().queue.length, store.getState().voids.length], [0, 0, 0]);
});

test("con más de 200 entradas en cola, cada anulación espera a que salga su entrada", async () => {
  const { w, store, entered } = await atTheDoor([row("a", { party_size: 500 })]);
  w.online = false;
  for (let i = 0; i < 250; i++) await store.enter("a", 1, "QR");
  await store.annul("a", lastEntry(store));
  await store.sync(); // termina el intento sin red
  w.online = true;
  await store.sync();
  assert.deepEqual([store.getState().queue.length, store.getState().voids.length, entered("a")], [0, 0, 249]);
});

test("si el teléfono no puede guardar la anulación, la entrada sigue contando", async () => {
  const { w, store, entered } = await atTheDoor();
  await store.enter("a", 2, "QR");
  const id = lastEntry(store);
  w.failWrites = true;
  assert.deepEqual([await store.annul("a", id), entered("a"), store.getState().voidFailed], [false, 2, id]);
  w.failWrites = false;
  await store.enter("b", 1, "QR");
  assert.equal(store.getState().voidFailed, ""); // el aviso es de esa entrada, no de la siguiente
});

test("cerrar sesión conserva la anulación pendiente y su lista", async () => {
  const { w, store } = await atTheDoor();
  await store.enter("a", 1, "QR");
  await store.sync();
  w.online = false;
  await store.annul("a", lastEntry(store));
  await store.signOut();
  assert.deepEqual([store.getState().voids.length, w.disk.has(`door:${EV}`)], [1, true]);
  w.online = true;
  await store.signIn("m@x.mx", "p");
  await store.sync();
  assert.equal(store.getState().voids.length, 0);
});

test("al registrar, la respuesta trae la entrada que se puede anular", async () => {
  const { store, entered } = await atTheDoor();
  const out = await store.admit("a", 2, "MANUAL");
  assert.ok(out.kind === "IN");
  await store.annul("a", out.entryId);
  assert.equal(entered("a"), 0);
});

/** Otra puerta anula directo en el servidor. */
const voidElsewhere = (x: { ports: Ports }, id: string, guest_id: string) => x.ports.request("POST", `/events/${EV}/check-ins`, "t", { entries: [], voids: [{ id, guest_id }] });

test("con red, un pase cuya entrada anuló la otra puerta vuelve a abrir al primer escaneo", async () => {
  const x = await atTheDoor([paid()]);
  await x.store.admit(V.guest_id, 4, "QR");
  await x.store.sync();
  await voidElsewhere(x, [...x.saved.keys()][0]!, V.guest_id);
  assert.equal((await x.store.scanned(PASS))?.kind, "ASK");
});

test("anular mientras ya corría otra sincronización se manda enseguida", async () => {
  const x = await atTheDoor();
  await x.store.enter("a", 1, "QR");
  await x.store.sync();
  const real = x.ports.request;
  x.ports.request = async (...a) => { const r = await real(...a); await tick(15); return r; };
  void x.store.sync();
  await tick(5);
  await x.store.annul("a", lastEntry(x.store));
  await tick(80);
  assert.deepEqual([x.w.voided.length, x.store.getState().voids.length], [1, 0]);
});

test("si ese evento ya no le toca a la cuenta, lo pendiente se entrega aunque no regrese la lista", async () => {
  const x = await atTheDoor();
  await x.store.enter("a", 1, "QR");
  const real = x.ports.request;
  x.ports.request = async (...a) => { const r = await real(...a); return a[0] === "POST" ? { ...r, body: { ...(r.body as object), door: null } } : r; };
  await x.store.sync();
  assert.deepEqual([x.saved.size, x.store.getState().queue.length, x.store.getState().connection], [1, 0, "ONLINE"]);
  assert.deepEqual([x.store.getState().door, x.store.getState().ended], [null, true]); // sin la cola, la lista vieja diría que no entró nadie
});

test("una anulación que el salón no aplicó sale de la cola y se avisa", async () => {
  const x = await atTheDoor();
  await x.store.enter("a", 1, "QR");
  await x.store.sync();
  const id = lastEntry(x.store);
  const real = x.ports.request;
  x.ports.request = async (...a) => (a[0] === "POST" ? { status: 200, body: { results: [], voided: [], not_voided: [id], door: null } } : real(...a));
  await x.store.annul("a", id);
  await x.store.sync();
  assert.deepEqual([x.store.getState().voids.length, x.store.getState().rejected.map((r) => [r.name, r.reason])], [0, [["Fila a", "VOID"]]]);
});
