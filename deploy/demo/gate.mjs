// Única puerta de la demo: pide la clave de acceso y luego reparte a la web (3000), a las fotos firmadas del S3 (8333)
// o a la app de recepción (/recepcion).
// Conserva el Host original porque la firma de las fotos lo incluye.
import { createHash, createHmac, timingSafeEqual } from "node:crypto";
import { readFile } from "node:fs/promises";
import http from "node:http";
import path from "node:path";

const { DEMO_ACCESS_KEY, JWT_SECRET, S3_BUCKET, PUBLIC_URL } = process.env;
if (!DEMO_ACCESS_KEY || DEMO_ACCESS_KEY.length < 12) throw new Error("DEMO_ACCESS_KEY debe tener 12 caracteres o más");

const COOKIE = "demo_acceso";
const PASS = createHmac("sha256", JWT_SECRET).update(`demo:${DEMO_ACCESS_KEY}`).digest("hex");
// La app de recepción no manda cookies (en el iPad usa su propio token): su versión web lleva esta clave en la dirección de la API
const DOOR_PASS = createHmac("sha256", JWT_SECRET).update(`recepcion:${DEMO_ACCESS_KEY}`).digest("hex");
const DOOR_API = `/recepcion-api/${DOOR_PASS}`, DOOR_FILES = "/app/door";
const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".ttf": "font/ttf", ".png": "image/png", ".ico": "image/x-icon", ".json": "application/json" };
const MAX_FAILS = 10, WINDOW_MS = 5 * 60_000;
const fails = new Map(); // ip -> [instantes de los intentos fallidos]

const digest = (s) => createHash("sha256").update(s).digest();
const same = (a, b) => timingSafeEqual(digest(a), digest(b));
const clientIp = (req) => req.headers["cf-connecting-ip"] ?? req.socket.remoteAddress ?? "?";
const recentFails = (ip) => (fails.get(ip) ?? []).filter((t) => t > Date.now() - WINDOW_MS);
const cookie = (req) => (req.headers.cookie ?? "").split(/;\s*/).find((c) => c.startsWith(`${COOKIE}=`))?.slice(COOKIE.length + 1) ?? "";

const page = (error) => `<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Salón Studio · Demo privada</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#F5F6FE;color:#11142B;font:16px/1.5 system-ui,sans-serif}
form{width:min(340px,calc(100vw - 48px));display:grid;gap:12px}h1{font-size:24px;margin:0}p{margin:0}
input,button{font:inherit;padding:12px;border-radius:12px;border:1px solid #D5D9EE}button{background:#2036C7;border:0;border-radius:99px;color:#fff;font-weight:500}
[role=alert]{color:#B3261E}</style>
<form method="post" action="/demo-acceso"><h1>Demo privada</h1><p>Escribe la clave que te compartieron.</p>
<label for="k">Clave de acceso</label><input id="k" name="clave" type="password" autocomplete="current-password" required autofocus>
${error ? `<p role="alert">${error}</p>` : ""}<button>Entrar</button></form></html>`;

function answer(res, status, body, headers = {}) {
  res.writeHead(status, { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "X-Robots-Tag": "noindex",
    "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY", ...headers }).end(body);
}

function login(req, res) {
  const ip = clientIp(req);
  if (recentFails(ip).length >= MAX_FAILS) return answer(res, 429, page("Demasiados intentos. Espera unos minutos."));
  let body = "";
  req.on("data", (d) => { body += d; if (body.length > 2000) req.destroy(); });
  req.on("end", () => {
    if (same(new URLSearchParams(body).get("clave")?.trim() ?? "", DEMO_ACCESS_KEY)) {
      const secure = PUBLIC_URL.startsWith("https:") ? "; Secure" : "";
      return answer(res, 303, "", { Location: "/", "Set-Cookie": `${COOKIE}=${PASS}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000${secure}` });
    }
    fails.set(ip, [...recentFails(ip), Date.now()]);
    answer(res, 401, page("Esa clave no es correcta."));
  });
}

async function door(req, res) {
  try { // una dirección mal escrita también es un 404
    const { pathname } = new URL(req.url, "http://demo");
    const name = path.normalize(decodeURIComponent(pathname.slice("/recepcion".length)));
    const file = path.join(DOOR_FILES, path.extname(name) ? name : "index.html");
    let body = await readFile(file);
    if (file.endsWith(".js")) body = body.toString().replaceAll("CLAVE-DE-RECEPCION", DOOR_PASS);
    answer(res, 200, body, { "Content-Type": TYPES[path.extname(file)] ?? "application/octet-stream" }); // no-store: lleva la clave
  } catch {
    answer(res, 404, "No existe");
  }
}

function forward(req, res) {
  const port = req.url.startsWith(`/${S3_BUCKET}/`) ? 8333 : 3000;
  const headers = { ...req.headers, "x-forwarded-for": clientIp(req) };
  const up = http.request({ host: "127.0.0.1", port, method: req.method, path: req.url, headers }, (r) => {
    res.writeHead(r.statusCode, { ...r.headers, "x-robots-tag": "noindex" });
    r.pipe(res);
  });
  up.on("error", () => (res.headersSent ? res.destroy() : answer(res, 502, "La demo está arrancando. Recarga en unos segundos.")));
  res.on("close", () => up.destroy());
  req.pipe(up);
}

http.createServer((req, res) => {
  if (req.url === "/demo-salud") return answer(res, 200, "ok");
  if (req.url.startsWith(`${DOOR_API}/api/v1/`)) {
    req.url = req.url.slice(DOOR_API.length);
    return forward(req, res);
  }
  if (same(cookie(req), PASS)) return /^\/recepcion([/?]|$)/.test(req.url) ? door(req, res) : forward(req, res);
  if (req.method === "POST" && req.url === "/demo-acceso") return login(req, res);
  answer(res, 401, page(""));
}).listen(8080, "0.0.0.0");
