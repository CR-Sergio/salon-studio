// #130: la puerta con señal mala o teléfono lleno, y #133: la puerta cierra al terminar el día siguiente al evento.
// Corre la app de verdad (`device.ts` + `store.ts`); solo el teléfono (almacén, llavero) y la red son de mentira.
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { test } from "node:test";
import { type Door, doorIsOpen } from "./door.ts";
import type { Store } from "./store.ts";

const disk = new Map<string, string>();
const keychain = new Map<string, string>();
const phone = { full: false };
Object.assign(globalThis, {
  __DEV__: true,
  __r7: {
    disk: {
      getItem: async (k: string) => disk.get(k) ?? null,
      multiSet: async (pairs: [string, string][]) => { if (phone.full) throw new Error("disco lleno"); pairs.forEach(([k, v]) => disk.set(k, v)); },
      multiRemove: async (keys: string[]) => keys.forEach((k) => disk.delete(k)),
      getAllKeys: async () => [...disk.keys()],
    },
    keychain: {
      getItemAsync: async (k: string) => keychain.get(k) ?? null,
      setItemAsync: async (k: string, v: string) => void keychain.set(k, v),
      deleteItemAsync: async (k: string) => void keychain.delete(k),
    },
  },
});
const fakes: Record<string, string> = {
  "@react-native-async-storage/async-storage": "export default globalThis.__r7.disk;",
  "expo-crypto": "export const randomUUID = () => crypto.randomUUID();",
  "expo-secure-store": "export const { getItemAsync, setItemAsync, deleteItemAsync } = globalThis.__r7.keychain;",
  "react-native": "export const Platform = { OS: 'android' };",
};
registerHooks({
  resolve: (specifier, context, next) => (specifier in fakes ? { url: `data:text/javascript,${encodeURIComponent(fakes[specifier]!)}`, shortCircuit: true } : next(specifier, context)),
});

const EV = "ev";
const NOW = "2026-12-25T02:00:00.000Z"; // 20:00 del 24 en Monterrey
const door = (): Door => ({
  event: { id: EV, title: "Boda", event_date: "2026-12-24", location: null, status: "CONFIRMED", timezone: "America/Monterrey" }, timezone: "America/Monterrey", public_key: "", contact_phone: null, generated_at: NOW,
  guests: [{ id: "a", qr_code_hash: "h", name: "Ana", group: null, rsvp_status: "CONFIRMED", party_size: 2, table: 1, table_name: null, menu: "", allergies: null, needs_high_chair: false, entries: [] }],
});

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
/** Llegan los encabezados 200 y la señal se cae antes de que termine el cuerpo. */
const cut = () => new Response(new ReadableStream({ start: (c) => { c.enqueue(new TextEncoder().encode('{"event":{"id"')); c.error(new TypeError("terminated")); } }), { status: 200 });
/** La página de «acepta los términos» de un WiFi. */
const portal = () => new Response("<html>Acepta los términos del WiFi</html>", { status: 200 });

const net: { garbled: (() => Response) | null; hold: Promise<void> | null; calls: string[] } = { garbled: null, hold: null, calls: [] };
globalThis.fetch = (async (url: string, init: { method: string }) => {
  const path = new URL(url).pathname.replace("/api/v1", "");
  net.calls.push(`${init.method} ${path}`);
  if (net.garbled) return net.garbled();
  if (path === "/auth/login") return json({ access_token: "t" });
  if (path === "/me") return json({ full_name: "Mariana", role: "WORKER", tenant: { modules: ["CHECKIN_QR"] } });
  if (path === "/events") return json([door().event]);
  if (init.method === "GET") { const answer = door(); await net.hold; return json(answer); }
  return json({ results: [], voided: [], not_voided: [], door: door() });
}) as typeof fetch;

let opened = 0;
/** Abrir la app. `wipe`: un teléfono nuevo; sin él, lo guardado sigue ahí. */
async function openApp(wipe = true): Promise<Store> {
  if (wipe) { disk.clear(); keychain.clear(); }
  Object.assign(phone, { full: false });
  Object.assign(net, { garbled: null, hold: null, calls: [] });
  const { store } = (await import(`../device.ts?${++opened}`)) as { store: Store };
  await store.start();
  return store;
}
async function withSavedList() {
  const store = await openApp();
  assert.equal(await store.signIn("m@x.mx", "p"), null);
  assert.equal(await store.openDoor(EV, "Principal"), null);
  return openApp(false);
}

for (const [name, garbled] of [["la señal se corta a media respuesta", cut], ["contesta la página del WiFi", portal]] as const) {
  test(`${name}: la puerta abre con la lista guardada`, async () => {
    const store = await withSavedList();
    net.garbled = garbled;
    assert.equal(await store.openDoor(EV, "Principal"), null);
    assert.equal(store.getState().door?.guests.length, 1);
    assert.equal(store.getState().connection, "OFFLINE");
  });

  test(`${name}: «Entrar» avisa que no hay conexión`, async () => {
    const store = await openApp();
    net.garbled = garbled;
    assert.match((await store.signIn("m@x.mx", "p")) ?? "", /conexión/);
  });
}

test("teléfono lleno: la puerta abre con la lista guardada y no presume una hora de descarga nueva", async () => {
  const store = await withSavedList();
  const before = disk.get("syncs");
  phone.full = true;
  assert.equal(await store.openDoor(EV, "Principal"), null);
  assert.equal(store.getState().door?.guests.length, 1);
  assert.equal(store.getState().lastSync, (JSON.parse(before!) as Record<string, string>)[EV]);
});

test("teléfono lleno y sin lista guardada: dice que falta espacio", async () => {
  const store = await openApp();
  assert.equal(await store.signIn("m@x.mx", "p"), null);
  phone.full = true;
  assert.match((await store.openDoor(EV, "Principal")) ?? "", /espacio/);
});

test("teléfono lleno al entrar: avisa, no revienta y no deja una sesión a medias", async () => {
  const store = await openApp();
  phone.full = true;
  // el identificador del teléfono ya se guardó al abrir; lo que falla es guardar quién entró
  assert.equal(await store.signIn("m@x.mx", "p"), "No se pudo entrar. Intenta de nuevo.");
  assert.deepEqual([store.getState().user, keychain.size], [null, 0]);
});

test("con la red lenta, la entrada recién registrada se manda en cuanto termina la consulta en curso", async () => {
  const store = await openApp();
  assert.equal(await store.signIn("m@x.mx", "p"), null);
  assert.equal(await store.openDoor(EV, "Principal"), null);
  let release!: () => void;
  const stall = () => { net.hold = new Promise<void>((r) => { release = r; }); };
  stall();
  await store.refresh(); // el servidor no contesta a tiempo: por un rato la puerta ya no lo espera
  release();
  await new Promise((r) => setTimeout(r, 50));
  stall();
  net.calls = [];
  const slow = store.sync(); // el GET de cada 15 s, que salió antes de la entrada
  assert.equal((await store.admit("a", 2, "QR")).kind, "IN");
  release();
  await slow;
  await new Promise((r) => setTimeout(r, 50));
  assert.ok(net.calls.includes(`POST /events/${EV}/check-ins`), `sin mandar: ${net.calls.join(", ")}`);
});

test("la puerta registra hasta el día siguiente al evento, en la hora del salón, y después no", async () => {
  assert.equal(doorIsOpen(door(), new Date("2026-12-26T05:59:00Z")), true); // 23:59 del 25 en Monterrey
  assert.equal(doorIsOpen(door(), new Date("2026-12-26T06:01:00Z")), false);
  assert.equal(doorIsOpen({ ...door(), event: { ...door().event, event_date: "2026-12-31" } }, new Date("2027-01-01T20:00:00Z")), true);
});
