// Issue 129: una cuenta que el salón quitó (o a la que le cambió la contraseña) ya no abre la puerta. `npm test`.
import assert from "node:assert/strict";
import { test } from "node:test";
import type { Door } from "./door.ts";
import { createStore, type Ports } from "./store.ts";

const EV = "ev-1";
const NOW = Date.parse("2026-12-25T02:00:00Z");
const REVOKED = { detail: { code: "SESSION_REVOKED", message: "Tu cuenta cambió. Vuelve a entrar." } };
const EXPIRED = { detail: "No autenticado" };

async function atTheDoorWithAQueuedEntry() {
  const disk = new Map<string, string>();
  const secrets = new Map<string, string>();
  const w = { online: true, unauthorized: null as unknown };
  const door: Door = {
    event: { id: EV, title: "Boda", event_date: "2026-12-24", location: null, status: "CONFIRMED", timezone: "America/Monterrey" }, timezone: "America/Monterrey", public_key: "k", contact_phone: null,
    generated_at: new Date(NOW).toISOString(),
    guests: [{ id: "a", qr_code_hash: "h", name: "Ana", group: null, rsvp_status: "CONFIRMED", party_size: 4, table: 1, table_name: null, menu: "", allergies: "nuez", needs_high_chair: false, entries: [] }],
  };
  const ports: Ports = {
    storage: {
      get: async (k) => disk.get(k) ?? null,
      set: async (pairs) => pairs.forEach(([k, v]) => disk.set(k, v)),
      remove: async (keys) => keys.forEach((k) => disk.delete(k)),
      keys: async () => [...disk.keys()],
    },
    secret: { get: async (k) => secrets.get(k) ?? null, set: async (k, v) => void secrets.set(k, v), remove: async (k) => void secrets.delete(k) },
    uuid: () => crypto.randomUUID(),
    now: () => NOW,
    async request(method, path, _token, body) {
      if (!w.online) return { status: 0, body: null };
      if (path === "/auth/login") return { status: 200, body: { access_token: "t" } };
      if (w.unauthorized) return { status: 401, body: w.unauthorized };
      if (path === "/me") return { status: 200, body: { full_name: "Recepción", role: "WORKER", tenant: { modules: ["CHECKIN_QR"] } } };
      if (method === "GET") return { status: 200, body: path === "/events" ? [door.event] : door };
      const results = (body as { entries: { id: string }[] }).entries.map((e) => ({ id: e.id, status: "SAVED", reason: null }));
      return { status: 200, body: { results, voided: [], not_voided: [], door } };
    },
  };
  const store = createStore(ports);
  await store.start();
  assert.equal(await store.signIn("puerta@salon.example", "p"), null);
  assert.equal(await store.openDoor(EV, "Principal"), null);
  w.online = false;
  assert.equal(await store.enter("a", 1, "MANUAL"), "SAVED");
  await store.sync();
  w.online = true;
  const listOnDisk = () => [...disk.keys()].some((k) => k.startsWith("door:"));
  return { w, ports, store, secrets, listOnDisk };
}

test("si el salón revocó la cuenta, se cierran la puerta y la sesión, y la entrada pendiente se conserva", async () => {
  const { w, ports, store, secrets, listOnDisk } = await atTheDoorWithAQueuedEntry();
  w.unauthorized = REVOKED;
  await store.sync();
  const { user, door, events, connection, queue } = store.getState();
  assert.deepEqual([user, door, events.length, connection, queue.length, secrets.size], [null, null, 0, "SIGNED_OUT", 1, 0]);

  const again = createStore(ports);
  await again.start();
  assert.deepEqual([again.getState().user, again.getState().queue.length], [null, 1]);
  w.unauthorized = null;
  assert.equal(await again.signIn("otra@salon.example", "p"), null);
  await again.sync();
  assert.deepEqual([again.getState().queue.length, listOnDisk()], [0, true]); // se entrega al volver a entrar
});

test("abrir la puerta con la cuenta revocada no muestra la lista guardada", async () => {
  const { w, store } = await atTheDoorWithAQueuedEntry();
  store.closeDoor();
  w.unauthorized = REVOKED;
  assert.notEqual(await store.openDoor(EV, "Principal"), null);
  assert.deepEqual([store.getState().door, store.getState().user], [null, null]);
});

test("una sesión vencida por tiempo no cierra la puerta", async () => {
  const { w, store, listOnDisk } = await atTheDoorWithAQueuedEntry();
  w.unauthorized = EXPIRED;
  await store.sync();
  const { connection, door, queue } = store.getState();
  assert.deepEqual([connection, door !== null, queue.length, listOnDisk()], ["SIGNED_OUT", true, 1, true]);
});
