// control-salon: maneja la instancia de verify.sh (web 3011, API 8011) desde la terminal, con un Chromium vivo entre comandos.
// `verify.sh up` llama a `start` y `verify.sh down` a `stop`. Cada comando se conecta por CDP a la misma pestaña, así la
// sesión, la URL y el estado de la página sobreviven de un comando al siguiente. Uso, desde la raíz del repo:
//   node .claude/skills/verify-salon-studio/control-salon.mjs <comando> [args]
// Comandos: start | stop | doctor | login <mariana|carlos|admin2|host> [--email --password] | logout | goto <ruta>
//   click (--role R --name N | --text T | --label L | --title T | --css C) [--exact] [--last] [--within NOMBRE]
//   fill (…mismo selector…) --value V | check (…) | press <tecla> | wait-text <texto> [--timeout s] | wait-settle
//   snapshot --aria [--path f] | screenshot --path f | sim-send <tel> "<texto>" [--reply-id ID --reply-title T]
//   sim-read <tel> | open-link <tel> <propuesta|anfitrion|rsvp|pase> [--keep] | upload (…selector…) --file f
//   api-get <ruta> --as <usuario> [--expr "d => …"] | api-post <ruta> --as <usuario> [--json '{…}'] [--method PATCH] [--expr …]
//   module <MODULO> on|off | url | reload | select (…selector…) --value <texto o value> · los diálogos de la app son role=alertdialog: clic en su botón
//   api-get/api-post --open "d => d.url" abre esa URL sin imprimirla · --as plataforma pasa el TOTP con .verify-run/platform.json
// Todo lo que imprime pasa por `mask` (sin tokens ni enlaces firmados) y queda en .verify-run/evidencia/control-salon/transcript.log.
import { spawn } from "node:child_process";
import { createHmac } from "node:crypto";
import { appendFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../../..");
const RUN = resolve(ROOT, ".verify-run");
const EVID = resolve(RUN, "evidencia/control-salon");
const require = createRequire(resolve(ROOT, "apps/web/package.json"));
const { chromium } = require("playwright");

const WEB = "http://localhost:3011", API = "http://127.0.0.1:8011", CDP_PORT = 9333;
const PASSWORD = "salon2026"; // contraseña de desarrollo del seed (services/core-api/app/seed.py), no es un secreto
const USERS = {
  mariana: "mariana@salon-studio.example", carlos: "carlos@salon-studio.example",
  admin2: "admin@hacienda-demo.example", plataforma: "plataforma@salon-studio.example",
};
const SIGNED = /(\/(?:anfitrion\/acceso|propuesta|rsvp|pase)\/)[A-Za-z0-9._~-]{8,}/g;
const mask = (s) => String(s).replace(SIGNED, "$1•••").replace(/("(?:access_token|mfa_token|secret)"\s*:\s*")[^"]+/g, "$1•••")
  .replace(/eyJ[\w-]+\.[\w-]+\.[\w-]+/g, "•••"); // JWT suelto (p. ej. un mfa_token que imprimió --expr)

mkdirSync(EVID, { recursive: true });
// Git Bash convierte "/crm" en "C:/Program Files/Git/crm" (conversión de rutas de MSYS): se deshace aquí
const MSYS = /^[A-Za-z]:[\\/]Program Files[\\/]Git(?=[\\/])/;
const argv = process.argv.slice(2).map((a) => (MSYS.test(a) ? a.replace(MSYS, "").replaceAll("\\", "/") : a));
const [cmd, ...rest] = argv;
const flags = {}, pos = [];
for (let i = 0; i < rest.length; i++) {
  if (rest[i].startsWith("--")) {
    const k = rest[i].slice(2), v = rest[i + 1];
    if (v === undefined || v.startsWith("--")) flags[k] = true; else { flags[k] = v; i++; }
  } else pos.push(rest[i]);
}
const lines = [];
const out = (...a) => { const s = mask(a.join(" ")); lines.push(s); console.log(s); };
const fail = (msg) => { throw new Error(msg); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const readJson = (f, d = null) => (existsSync(f) ? JSON.parse(readFileSync(f, "utf8")) : d);

// ---------- credenciales y API ----------
function credentials(who) {
  if (who === "host") {
    const h = readJson(resolve(RUN, "host.json")) ?? fail("sin anfitrión guardado: usa login host --email E --password P");
    return [h.email, h.password];
  }
  return [USERS[who] ?? fail(`usuario desconocido: ${who} (mariana|carlos|admin2|plataforma|host)`), PASSWORD];
}

function totp(secret, at = Date.now()) { // RFC 6238 (SHA-1, 6 dígitos, 30 s), igual que apps/web/e2e/helpers.ts
  const abc = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const bits = secret.replace(/=+$/, "").toUpperCase().split("").map((c) => abc.indexOf(c).toString(2).padStart(5, "0")).join("");
  const key = Buffer.from(bits.match(/.{8}/g).map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(at / 30_000)));
  const h = createHmac("sha1", key).update(counter).digest();
  const o = h[h.length - 1] & 0xf;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

// El servidor no acepta el mismo código dos veces en su ventana de 30 s: se anota la ventana usada en platform.json
// y, si ya se usó, se espera a la siguiente. Así `login plataforma`, `--as plataforma` y `module` pueden ir seguidos.
async function freshTotp() {
  const store = resolve(RUN, "platform.json");
  const saved = readJson(store) ?? fail("sin secreto TOTP del dueño en .verify-run/platform.json");
  if (Math.floor(Date.now() / 30_000) <= (saved.last ?? -1)) await sleep(30_000 - (Date.now() % 30_000) + 500);
  writeFileSync(store, JSON.stringify({ ...saved, last: Math.floor(Date.now() / 30_000) }));
  return totp(saved.secret);
}

async function call(method, path, { token, body } = {}) {
  const r = await fetch(`${API}/api/v1${path}`, {
    method, headers: { "Content-Type": "application/json", "X-Client-Type": "native", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await r.text();
  let json = null;
  try { json = JSON.parse(text); } catch { /* respuesta sin JSON */ }
  return { status: r.status, json, text };
}

async function bearer(who) {
  if (who === "plataforma") return platformToken();
  const [email, password] = credentials(who);
  const r = await call("POST", "/auth/login", { body: { email, password } });
  if (r.status !== 200) fail(`login ${who}: ${r.status} ${mask(r.text)}`);
  return r.json.access_token;
}

async function platformToken() { // el dueño de la plataforma exige TOTP: se activa la primera vez en cada `up` (la base es nueva)
  const store = resolve(RUN, "platform.json");
  const r = await call("POST", "/auth/login", { body: { email: USERS.plataforma, password: PASSWORD } });
  if (r.status !== 200) fail(`login plataforma: ${r.status}`);
  if (r.json.mfa_required) {
    if (!existsSync(store)) fail("el dueño ya tiene TOTP y no hay secreto guardado: corre verify.sh down y up");
    const t = await call("POST", "/auth/login/totp", { body: { mfa_token: r.json.mfa_token, code: await freshTotp() } });
    if (t.status !== 200) fail(`TOTP del dueño: ${t.status}`);
    return t.json.access_token;
  }
  const setup = await call("POST", "/auth/totp/setup", { token: r.json.access_token });
  if (setup.status !== 200) fail(`alta de TOTP: ${setup.status}`);
  const en = await call("POST", "/auth/totp/enable", { token: r.json.access_token, body: { code: totp(setup.json.secret) } });
  if (en.status !== 200) fail(`activar TOTP: ${en.status}`);
  writeFileSync(store, JSON.stringify({ secret: setup.json.secret, last: Math.floor(Date.now() / 30_000) })); // .verify-run/ no entra en git
  return en.json.access_token;
}

// ---------- navegador vivo ----------
async function start() {
  const state = resolve(RUN, "browser.json");
  if (readJson(state)) { out("el navegador ya está arriba"); return; }
  // En este equipo el spawn directo de chrome.exe falla (spawn UNKNOWN); chromium.launch de Playwright sí funciona,
  // así que un Node desacoplado lo abre con CDP y se queda vivo hasta `stop`.
  const child = spawn(process.execPath, [fileURLToPath(import.meta.url), "__daemon"], { detached: true, stdio: "ignore", cwd: ROOT });
  child.unref();
  for (let i = 0; i < 120; i++) {
    try { if ((await fetch(`http://127.0.0.1:${CDP_PORT}/json/version`)).ok) break; } catch { /* aún no escucha */ }
    await sleep(500);
  }
  writeFileSync(state, JSON.stringify({ pid: child.pid, port: CDP_PORT }));
  out(`navegador arriba (PID ${child.pid}, CDP ${CDP_PORT})`);
}

async function daemon() {
  const browser = await chromium.launch({
    executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined, // verify.sh lo pone si no se pudo descargar
    args: [`--remote-debugging-port=${CDP_PORT}`],
  });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  await ctx.newPage();
  browser.on("disconnected", () => process.exit(0));
  await new Promise(() => {}); // vive hasta que `stop` lo mate
}

async function stop() {
  const state = resolve(RUN, "browser.json");
  const st = readJson(state);
  if (!st) { out("no hay navegador"); return; }
  try {
    const b = await chromium.connectOverCDP(`http://127.0.0.1:${st.port}`);
    await (await b.newBrowserCDPSession()).send("Browser.close").catch(() => {});
  } catch { /* ya no responde: se mata por PID */ }
  try { process.kill(st.pid); } catch { /* ya terminó */ }
  writeFileSync(state, "null");
  out(`navegador cerrado (PID ${st.pid})`);
}

async function page() {
  const st = readJson(resolve(RUN, "browser.json")) ?? fail("no hay navegador: corre verify.sh up (o control-salon start)");
  const browser = await chromium.connectOverCDP(`http://127.0.0.1:${st.port}`);
  const ctx = browser.contexts()[0];
  const p = ctx.pages().find((x) => x.url() !== "about:blank") ?? ctx.pages()[0] ?? (await ctx.newPage());
  await p.setViewportSize({ width: Number(flags.width ?? 1280), height: 900 }).catch(() => {});
  return { browser, ctx, p };
}

function locate(p) {
  const scope = flags.within ? p.locator(`[aria-label="${flags.within}"]`).first() : p;
  let loc;
  if (flags.role) loc = scope.getByRole(flags.role, flags.name ? { name: flags.name, exact: !!flags.exact } : {});
  else if (flags.text) loc = scope.getByText(flags.text, { exact: !!flags.exact });
  else if (flags.label) loc = scope.getByLabel(flags.label, { exact: !!flags.exact });
  else if (flags.title) loc = scope.getByTitle(flags.title);
  else if (flags.css) loc = scope.locator(flags.css);
  else fail("falta el selector: --role/--name, --text, --label, --title o --css");
  return flags.last ? loc.last() : flags.nth ? loc.nth(Number(flags.nth)) : loc.first();
}

async function maskPage(p) {
  await p.evaluate(() => {
    const re = /(\/(?:anfitrion\/acceso|propuesta|rsvp|pase)\/)[A-Za-z0-9._~-]{8,}/g;
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) n.nodeValue = n.nodeValue.replace(re, "$1•••");
  });
}

const outPath = (f) => { const full = resolve(ROOT, f); mkdirSync(dirname(full), { recursive: true }); return full; };

// --open "d => d.url": abre en el navegador (sin sesión) la URL que trae la respuesta, sin imprimirla
// --expr "d => …": imprime solo ese valor (para usarlo en el siguiente comando); falla si la API no dio 2xx
async function printApi(r) {
  if (flags.open) {
    if (r.status >= 300) fail(`${r.status} ${mask(r.text)}`);
    const u = new URL(String((0, eval)(flags.open)(r.json)));
    const { ctx, p } = await page();
    if (!flags.keep) await ctx.clearCookies();
    await p.goto(`${WEB}${u.pathname}${u.search}`); // la URL pública apunta a WEB_PUBLIC_URL: se abre en esta instancia
    await p.waitForLoadState("networkidle").catch(() => {});
    out(`${r.status} · abierto ${mask(u.pathname)} (sin sesión) · ${await p.title()}`);
    return;
  }
  if (!flags.expr) { out(`${r.status} ${r.json ? JSON.stringify(r.json, null, 1) : r.text}`); return; }
  if (r.status >= 300) fail(`${r.status} ${mask(r.text)}`);
  const v = (0, eval)(flags.expr)(r.json); // herramienta local de verificación: la expresión la escribe quien verifica
  out(typeof v === "string" ? v : JSON.stringify(v));
}

function printMessages(msgs) {
  for (const m of msgs) {
    const b = m.body ?? {};
    // Sprint 11: la plantilla invitacion_evento con sus variables y sus botones (payload rsvp:si/no), y la ubicación del pase
    const tpl = b.template ? `${b.template.name}: ${(b.template.components?.find((c) => c.type === "body")?.parameters ?? []).map((p) => p.text).join(" | ")}` : "";
    const text = b.text?.body ?? b.text ?? b.interactive?.body?.text ?? b.document?.caption ?? b.image?.caption ?? (tpl || b.location?.name) ?? "";
    const a = b.interactive?.action ?? {};
    const tplButtons = (b.template?.components ?? []).filter((c) => c.type === "button")
      .map((c, i) => ({ id: c.parameters?.[0]?.payload, title: (b.template.name === "encuesta_evento" ? ["5 · Excelente", "4 · Muy bien", "1 a 3"] : ["Confirmar asistencia", "No podré asistir"])[i] ?? "Responder" }));
    const opts = [...(a.buttons ?? []).map((x) => x.reply), ...(a.sections ?? []).flatMap((s) => s.rows), ...tplButtons].map((o) => `[${o.id} · ${o.title}]`);
    out(`${m.direction === "IN" ? "→" : "←"} ${m.sender ?? ""} ${String(text).replace(/\n+/g, " ⏎ ")} ${opts.join(" ")}`.trim());
  }
}

// ---------- comandos ----------
const COMMANDS = {
  start, stop, __daemon: daemon,
  async doctor() {
    let ok = true;
    for (const u of [`${API}/health`, `${WEB}/login`]) {
      const s = await fetch(u).then((r) => r.status).catch(() => 0);
      out(`${s === 200 ? "OK" : "FALLA"} ${u} (${s})`); ok &&= s === 200;
    }
    try { const { p } = await page(); out(`OK navegador en ${p.url()}`); } catch (e) { out(`FALLA navegador: ${e.message}`); ok = false; }
    if (!ok) fail("doctor falló");
  },
  async login() {
    const who = pos[0] ?? fail("login <mariana|carlos|admin2|host>");
    if (who === "host" && flags.email) writeFileSync(resolve(RUN, "host.json"), JSON.stringify({ email: flags.email, password: flags.password }));
    const [email, password] = credentials(who);
    const { ctx, p } = await page();
    await ctx.clearCookies();
    await p.goto(`${WEB}/login`);
    await p.locator('input[name="email"]').fill(email);
    await p.locator('input[name="password"]').fill(password);
    await p.getByRole("button", { name: "Entrar" }).click();
    if (who === "plataforma") { // segundo paso, si el dueño ya tiene TOTP: el código del secreto que guardó `module` o la receta de acceso
      const code = p.getByLabel("Código de verificación");
      const left = p.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 60_000 }).then(() => false, () => false);
      if (await Promise.race([code.waitFor({ timeout: 60_000 }).then(() => true, () => false), left])) {
        await code.fill(await freshTotp());
        await p.getByRole("button", { name: "Verificar" }).click();
      }
    }
    await p.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 60_000 });
    await p.waitForLoadState("networkidle").catch(() => {});
    out(`sesión de ${who} · ${new URL(p.url()).pathname}`);
  },
  async logout() { const { ctx } = await page(); await ctx.clearCookies(); out("sin sesión"); },
  async goto() {
    const { p } = await page();
    const target = (pos[0] ?? "/").startsWith("http") ? pos[0] : `${WEB}${pos[0] ?? "/"}`;
    await p.goto(target);
    await p.waitForLoadState("networkidle").catch(() => {});
    out(`en ${new URL(p.url()).pathname} · ${await p.title()}`);
  },
  async url() { const { p } = await page(); out(p.url()); },
  async reload() { // recarga la página actual (p. ej. un enlace de un solo uso ya usado) sin imprimir su URL
    const { p } = await page();
    await p.reload();
    await p.waitForLoadState("networkidle").catch(() => {});
    out(`recargada ${mask(new URL(p.url()).pathname)}`);
  },
  async click() {
    const { p } = await page();
    if (flags["accept-dialog"]) fail("la app ya no usa confirm(): haz clic en el botón del diálogo (--within \"<título>\")");
    await locate(p).click({ timeout: Number(flags.timeout ?? 15) * 1000 });
    out("clic");
  },
  async upload() {
    const { p } = await page();
    await locate(p).setInputFiles(resolve(ROOT, flags.file ?? fail("falta --file")));
    out(`archivo elegido: ${flags.file}`);
  },
  async "open-link"() { // abre el último enlace firmado que recibió el teléfono simulado, sin imprimirlo
    const [tel, kind] = pos;
    const path = { propuesta: "propuesta", anfitrion: "anfitrion/acceso", rsvp: "rsvp", pase: "pase" }[kind] ?? fail("open-link <tel> <propuesta|anfitrion|rsvp|pase>");
    const token = await bearer("mariana");
    const re = new RegExp(`/${path}/[A-Za-z0-9._~-]{8,}`);
    for (let i = 0; i < Number(flags.timeout ?? 60); i++) {
      const msgs = (await call("GET", `/whatsapp/simulator/messages?phone=${tel}`, { token })).json?.messages ?? [];
      const hit = msgs.map((m) => JSON.stringify(m.body).match(re)?.[0]).filter(Boolean).pop();
      if (hit) {
        const { ctx, p } = await page();
        if (!flags.keep) await ctx.clearCookies(); // un enlace público se abre sin sesión
        await p.goto(`${WEB}${hit}`);
        await p.waitForLoadState("networkidle").catch(() => {});
        out(`en /${path}/••• (sin sesión) · ${await p.title()}`);
        return;
      }
      await sleep(1000);
    }
    fail(`el teléfono ${tel} no recibió un enlace de ${kind}`);
  },
  async check() { const { p } = await page(); await locate(p).check(); out("marcado"); },
  async select() { // <select> nativo: elige por texto visible o por value
    const { p } = await page();
    const v = String(flags.value ?? fail("falta --value"));
    const got = await locate(p).selectOption([{ label: v }]).catch(() => locate(p).selectOption(v));
    out(`elegido: ${got.join(", ")}`);
  },
  async fill() {
    const { p } = await page();
    if (flags.value === undefined) fail("falta --value");
    await locate(p).fill(flags.value === true ? "" : String(flags.value));
    out("escrito");
  },
  async press() { const { p } = await page(); await p.keyboard.press(pos[0] ?? fail("press <tecla>")); out(`tecla ${pos[0]}`); },
  async "wait-text"() {
    const { p } = await page();
    // solo lo visible: una <option> oculta con el mismo texto no cuenta
    await p.getByText(pos[0] ?? fail("wait-text <texto>")).filter({ visible: true }).first().waitFor({ timeout: Number(flags.timeout ?? 30) * 1000 });
    out(`visible: ${pos[0]}`);
  },
  async "wait-settle"() {
    const { p } = await page();
    await p.waitForLoadState("networkidle", { timeout: 15_000 }).catch(() => {});
    await sleep(300);
    out(`quieto en ${new URL(p.url()).pathname}`);
  },
  async snapshot() {
    const { p } = await page();
    const snap = mask(await p.locator(flags.within ? `[aria-label="${flags.within}"]` : "body").first().ariaSnapshot());
    if (flags.path) { writeFileSync(outPath(flags.path), snap); out(`snapshot → ${flags.path} (${snap.split("\n").length} líneas)`); }
    else out(snap);
  },
  async screenshot() {
    const { p } = await page();
    await maskPage(p);
    await p.screenshot({ path: outPath(flags.path ?? fail("falta --path")), fullPage: flags.full !== "false" });
    out(`captura → ${flags.path}`);
  },
  async "sim-send"() {
    const [tel, text] = pos;
    if (!tel || (!text && !flags["reply-id"])) fail('sim-send <tel> "<texto>" | sim-send <tel> --reply-id ID --reply-title T');
    const token = await bearer("mariana");
    const before = (await call("GET", `/whatsapp/simulator/messages?phone=${tel}`, { token })).json?.messages?.length ?? 0;
    const body = flags["reply-id"] ? { phone: tel, reply: { id: flags["reply-id"], title: flags["reply-title"] ?? flags["reply-id"] } } : { phone: tel, text };
    const r = await call("POST", "/whatsapp/simulator/messages", { token, body });
    if (r.status !== 200) fail(`sim-send: ${r.status} ${mask(r.text)}`);
    for (let i = 0; i < Number(flags.timeout ?? 90); i++) {
      const msgs = (await call("GET", `/whatsapp/simulator/messages?phone=${tel}`, { token })).json?.messages ?? [];
      const fresh = msgs.slice(before).filter((m) => m.direction === "OUT");
      if (fresh.length) { printMessages(fresh); return; }
      await sleep(1000);
    }
    out("(sin respuesta del bot: ¿la conversación la atiende un asesor?)");
  },
  async "sim-read"() {
    const token = await bearer("mariana");
    const conv = (await call("GET", `/whatsapp/simulator/messages?phone=${pos[0] ?? fail("sim-read <tel>")}`, { token })).json;
    out(`modo: ${conv.mode}`);
    printMessages(conv.messages.slice(-Number(flags.last ?? 6)));
  },
  async "api-get"() { await printApi(await call("GET", pos[0] ?? fail("api-get <ruta> --as <usuario>"), { token: await bearer(flags.as ?? "mariana") })); },
  async "api-post"() {
    const body = flags.json ? JSON.parse(flags.json) : undefined;
    await printApi(await call(flags.method ?? "POST", pos[0] ?? fail("api-post <ruta> --as <usuario>"), { token: await bearer(flags.as ?? "mariana"), body }));
  },
  async module() {
    const [mod, state] = pos;
    if (!mod || !["on", "off"].includes(state)) fail("module <MODULO> on|off");
    const me = (await call("GET", "/auth/me", { token: await bearer(flags.as ?? "mariana") })).json;
    const token = await platformToken();
    const tenant = (await call("GET", "/platform/tenants", { token })).json.find((t) => t.id === me.tenant.id) ?? fail("tenant no encontrado");
    const set = new Set(tenant.contracted_modules ?? tenant.modules);
    if (state === "on") set.add(mod); else set.delete(mod);
    const r = await call("PATCH", `/platform/tenants/${tenant.id}`, { token, body: { modules: [...set] } });
    if (r.status !== 200) fail(`module: ${r.status} ${mask(r.text)}`);
    out(`${mod} ${state} en ${tenant.name} · efectivos: ${r.json.modules.join(", ")}`);
  },
};

let code = 0;
try {
  if (!COMMANDS[cmd]) fail(`comando desconocido: ${cmd ?? "(ninguno)"}`);
  if (cmd === "__daemon") await daemon(); // nunca regresa
  await COMMANDS[cmd]();
} catch (e) {
  out(`ERROR ${e.message.split("\n")[0]}`);
  code = 1;
} finally {
  const shown = argv.map((a) => (/\s/.test(a) ? JSON.stringify(a) : a)).join(" ").replace(/(--password )\S+/, "$1•••")
    .replace(/((?:password|confirm|contrase|c[oó]digo de (?:verif|6)).*?--value )\S+/i, "$1•••")
    .replace(/(\\?"code\\?"\s*:\s*\\?")[^"\\]+/g, "$1•••"); // contraseñas y códigos de prueba: nunca al transcript
  appendFileSync(resolve(EVID, "transcript.log"), `$ control-salon ${mask(shown)}\n${lines.join("\n")}\n[exit ${code}]\n\n`);
  process.exit(code);
}
