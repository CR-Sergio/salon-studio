// Servidor de mentira para probar la app instalada en un iPad simulado (.github/workflows/ipad.yml): contesta las mismas rutas que core-api
// usa la puerta (services/core-api/app/routers/door.py) y se puede "desconectar". No guarda nada. Uso: node e2e/servidor.mjs [puerto]
import { readFileSync } from "node:fs";
import { createServer } from "node:http";

const V = JSON.parse(readFileSync(new URL("../src/door/pass-vectors.json", import.meta.url), "utf8"));
const ZONE = "America/Mexico_City";
const today = new Intl.DateTimeFormat("en-CA", { timeZone: ZONE }).format(new Date());
const event = { id: V.event_id, title: "Boda Camila y Andrés", event_date: today, location: "Jardín Principal", status: "CONFIRMED", timezone: ZONE };
const guest = (id, name, over = {}) => ({
  id, name, qr_code_hash: null, group: null, rsvp_status: "PENDING", party_size: 1, table: null, table_name: null, menu: "", allergies: null, needs_high_chair: false, ...over,
});
const guests = [
  guest(V.guest_id, "Familia López", { qr_code_hash: V.qr_code_hash, rsvp_status: "CONFIRMED", party_size: 4, table: 8, group: "Familia novia", menu: "Res ×4", allergies: "Nuez" }),
  guest("00000000-0000-4000-8000-000000000002", "Mateo Aréchiga", { group: "Amigos universidad" }),
];
const entries = new Map(), voided = new Set();
let online = true;
const alive = () => [...entries.values()].filter((e) => !voided.has(e.id));
const door = () => ({
  event, timezone: ZONE, public_key: V.public_key, contact_phone: null, generated_at: new Date().toISOString(),
  guests: guests.map((g) => ({ ...g, entries: alive().filter((e) => e.guest_id === g.id) })),
});

const ROUTES = {
  "POST /api/v1/auth/login": (b) => (b.password === "puerta-2026" ? [200, { access_token: "sesion" }] : [401, { detail: "Correo o contraseña incorrectos" }]),
  "GET /api/v1/me": () => [200, { full_name: "Recepción jardín", role: "WORKER", tenant: { modules: ["CHECKIN_QR"] } }],
  "GET /api/v1/events": () => [200, [event]],
  [`GET /api/v1/events/${event.id}/door`]: () => [200, door()],
  [`POST /api/v1/events/${event.id}/check-ins`]: (b) => {
    for (const e of b.entries) if (!entries.has(e.id)) entries.set(e.id, e);
    for (const v of b.voids) voided.add(v.id);
    return [200, { results: b.entries.map((e) => ({ id: e.id, status: "SAVED", reason: null })), voided: b.voids.map((v) => v.id), not_voided: [], door: door() }];
  },
  "POST /prueba/red": (b) => ((online = b.online), [200, { online }]),
  "GET /prueba/estado": () => [200, { entraron: alive().reduce((n, e) => n + e.people, 0), registradas: entries.size, anuladas: voided.size }],
};

createServer(async (req, res) => {
  if (!online && !req.url.startsWith("/prueba/")) return req.socket.destroy();
  let text = "";
  for await (const chunk of req) text += chunk;
  const route = ROUTES[`${req.method} ${req.url}`];
  const [status, body] = route ? route(text ? JSON.parse(text) : {}) : [404, { detail: "No existe" }];
  console.log(new Date().toISOString(), req.method, req.url, status);
  res.writeHead(status, { "Content-Type": "application/json" }).end(JSON.stringify(body));
}).listen(Number(process.argv[2] ?? 8099), "127.0.0.1");
