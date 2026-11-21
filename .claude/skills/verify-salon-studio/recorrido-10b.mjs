// Recorrido de cierre del Sprint 10 (10b) contra la instancia de verify.sh (web 3011, API 8011):
// simulador C01 → apartado → render adjunto → B04 → aceptar → anticipo → enlace del anfitrión en el teléfono simulado
// → crear acceso → login del anfitrión. Uso (desde la raíz, con `verify.sh up` arriba):
//   node .claude/skills/verify-salon-studio/recorrido-10b.mjs [carpeta-de-capturas]
// Nunca imprime tokens ni enlaces firmados completos.
import { createRequire } from "node:module";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

const require = createRequire(resolve("apps/web/package.json"));
const { chromium } = require("playwright");

const WEB = "http://localhost:3011", API = "http://127.0.0.1:8011";
const OUT = resolve(process.argv[2] ?? "docs/capturas/sprint10b");
mkdirSync(OUT, { recursive: true });
const PHONE = "814" + String(Date.now()).slice(-7);
const HOST_EMAIL = `anfitrion${PHONE}@example.com`, HOST_PASS = "Fiesta-demo-2027";
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
const mask = (s) => String(s).replace(/(\/(?:anfitrion\/acceso|propuesta)\/)[A-Za-z0-9._~-]+/g, "$1•••");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function bearer(email, password = "salon2026") {
  const r = await fetch(`${API}/api/v1/auth/login`, {
    method: "POST", headers: { "Content-Type": "application/json", "X-Client-Type": "native" }, body: JSON.stringify({ email, password }),
  });
  if (!r.ok) throw new Error(`login ${email}: ${r.status}`);
  return (await r.json()).access_token;
}

async function api(tok, path, init = {}) {
  const r = await fetch(`${API}/api/v1${path}`, {
    ...init, headers: { Authorization: `Bearer ${tok}`, "Content-Type": "application/json", ...(init.headers ?? {}) },
  });
  const body = await r.json().catch(() => null);
  if (!r.ok) throw new Error(`${init.method ?? "GET"} ${path}: ${r.status} ${mask(JSON.stringify(body))}`);
  return body;
}

async function shot(page, name) { // ninguna captura lleva tokens: se enmascaran los enlaces firmados en todo el texto visible
  await page.evaluate(() => {
    const re = /(\/(?:anfitrion\/acceso|propuesta)\/)[A-Za-z0-9._~-]{8,}/g;
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) n.nodeValue = n.nodeValue.replace(re, "$1•••");
  });
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true });
}

async function simText(tok, re) { // el último mensaje del teléfono simulado que cumple `re`
  for (let i = 0; i < 60; i++) {
    const conv = await api(tok, `/whatsapp/simulator/messages?phone=${PHONE}`);
    const hit = conv.messages.map((m) => JSON.stringify(m.body)).reverse().find((t) => re.test(t));
    if (hit) return hit;
    await sleep(1000);
  }
  throw new Error(`el teléfono simulado no recibió ${re}`);
}

const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
const page = await ctx.newPage();
const result = { phone: PHONE };
try {
  // 1. Mariana entra por la web
  await page.goto(`${WEB}/login`);
  await page.locator('input[name="email"]').fill("mariana@salon-studio.example");
  await page.locator('input[name="password"]').fill("salon2026");
  await page.getByRole("button", { name: "Entrar" }).click();
  await page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 60_000 });
  const tok = await bearer("mariana@salon-studio.example");
  log("login de Mariana OK");

  // 2. Simulador: C01 → apartado. "Apartar Salón Gran Imperial" no cabe en 20 caracteres: llega como lista
  await page.goto(`${WEB}/simulador-whatsapp`);
  await page.getByLabel("Teléfono del cliente").fill(PHONE);
  const conv = page.getByRole("list", { name: "Conversación" });
  const say = async (text, expect) => {
    await page.locator("#sim-msg").fill(text);
    await page.getByRole("button", { name: "Enviar", exact: true }).click();
    await conv.getByText(expect).last().waitFor({ timeout: 90_000 });
  };
  await say("Hola", "asistente virtual");
  await say("Hola, queremos una boda de 250 personas el 20 de marzo 2027, presupuesto 400 mil", "¡Buenas noticias!");
  // En una base recién sembrada es "Apartar Salón Gran Imperial" (lista); si una corrida previa ya lo confirmó, queda el Jardín
  const offer = conv.getByRole("button", { name: /^Apartar / }).first();
  result.offered = await offer.innerText();
  await offer.click();
  await conv.getByText(/Te aparté/).waitFor({ timeout: 90_000 });
  await shot(page, "01-simulador-c01-apartado");
  log("C01 → apartado OK");

  const lead = (await api(tok, "/crm/leads")).find((l) => l.phone.endsWith(PHONE));
  const qid = (await api(tok, `/quotations?lead_id=${lead.id}`))[0].id;
  result.lead_id = lead.id;

  // 3. Render adjunto (render falso: E2E_FAKE_RENDER) con la foto sembrada "Cámara E2E · Mesas" del Jardín Principal
  const jardin = (await api(tok, "/locations")).find((l) => l.name === "Jardín Principal");
  const photo = (await api(tok, `/locations/${jardin.id}/photos`)).find((p) => p.status === "READY");
  const items = (await api(tok, "/catalog/items")).filter((i) => i.available_in_quoter);
  let render = await api(tok, "/ai/render-decoration", {
    method: "POST",
    body: JSON.stringify({ location_photo_id: photo.id, selected_decoration_ids: items.slice(0, 2).map((i) => i.id), lighting_preset: "WARM", quotation_id: qid }),
  });
  for (let i = 0; i < 90 && !["READY", "DONE", "COMPLETED", "FAILED"].includes(render.status); i++) {
    await sleep(1000);
    render = await api(tok, `/ai/renders/${render.id}`);
  }
  await api(tok, `/quotations/${qid}/renders/${render.id}`, { method: "POST" });
  log("render adjunto", render.status);

  // 4. A06: un concepto, "Enviar propuesta" y "Enviar por WhatsApp" (PDF con el enlace de B04)
  await api(tok, `/quotations/${qid}/items`, { method: "POST", body: JSON.stringify({ catalog_item_id: items[0].id, quantity: "250" }) });
  await page.goto(`${WEB}/cotizador/${qid}`);
  await page.getByTitle(/Congela los precios/).click();
  await page.getByText("Enviada").first().waitFor();
  await page.getByTitle(/Manda el PDF como documento/).click();
  await page.getByText("Cotización enviada por WhatsApp.").waitFor({ timeout: 60_000 });
  const docMsg = await simText(tok, /\/propuesta\//);
  const b04 = new URL(docMsg.match(/https?:\/\/[^\s"\\]+\/propuesta\/[A-Za-z0-9._~-]+/)[0]);
  b04.protocol = "http:"; b04.host = "localhost:3011";
  log("propuesta enviada por WhatsApp", mask(b04.pathname));

  // 5. B04 sin sesión: "Ambientación del Salón" con el render, y aceptar
  const anon = await browser.newContext({ viewport: { width: 420, height: 900 }, userAgent: "Mozilla/5.0 (iPhone) Recorrido-10b" });
  const pub = await anon.newPage();
  await pub.goto(b04.toString());
  await pub.getByRole("heading", { name: "Ambientación del Salón" }).waitFor();
  await pub.getByRole("img", { name: "Ambientación propuesta 1" }).waitFor();
  await shot(pub, "02-b04-ambientacion");
  await pub.getByRole("checkbox").first().check();
  await pub.getByRole("button", { name: /Aceptar propuesta y apartar la fecha/ }).click();
  await pub.getByText(/aceptad/i).first().waitFor({ timeout: 30_000 });
  await shot(pub, "03-b04-aceptada");
  log("B04 aceptada OK");

  // 6. A06: registrar el anticipo por la web (el monto ya trae el anticipo)
  await page.goto(`${WEB}/cotizador/${qid}`);
  await page.getByRole("form", { name: "Registrar pago" }).getByRole("button", { name: "Registrar", exact: true }).click();
  await page.getByText(/Evento confirmado/).first().waitFor({ timeout: 60_000 });
  await shot(page, "04-a06-anticipo");
  log("anticipo OK");

  // 7. Teléfono simulado: llega el enlace COMPLETO del anfitrión (solo con el simulador)
  const hostText = await simText(tok, /\/anfitrion\/acceso\/[A-Za-z0-9_-]{8,}/);
  const token = hostText.match(/\/anfitrion\/acceso\/([A-Za-z0-9_-]{8,})/)[1];
  await page.goto(`${WEB}/simulador-whatsapp`);
  await page.getByLabel("Teléfono del cliente").fill(PHONE);
  await conv.getByText(/\/anfitrion\/acceso\//).last().waitFor({ timeout: 30_000 });
  await shot(page, "05-simulador-enlace-anfitrion");
  log("enlace completo del anfitrión en el teléfono simulado OK");

  // 8. El anfitrión crea su acceso y entra
  const host = await (await browser.newContext({ viewport: { width: 420, height: 900 } })).newPage();
  await host.goto(`${WEB}/anfitrion/acceso/${token}`);
  await host.getByRole("heading", { name: "Tu panel de anfitrión" }).waitFor();
  if (await host.locator('input[name="email"]').count()) await host.locator('input[name="email"]').fill(HOST_EMAIL);
  await host.locator('input[name="password"]').fill(HOST_PASS);
  await host.locator('input[name="confirm"]').fill(HOST_PASS);
  await host.getByRole("button", { name: "Crear mi acceso" }).click();
  const done = host.getByText(/Listo\. Entra con/).first();
  await done.waitFor({ timeout: 30_000 });
  const email = (await done.innerText()).match(/Entra con ([^\s…]+@[^\s…]+?)[.…,]?(\s|$)/)?.[1] ?? HOST_EMAIL;
  await shot(host, "06-anfitrion-acceso-creado");
  await host.goto(`${WEB}/login`);
  await host.locator('input[name="email"]').fill(email);
  await host.locator('input[name="password"]').fill(HOST_PASS);
  await host.getByRole("button", { name: "Entrar" }).click();
  await host.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 60_000 });
  await shot(host, "07-anfitrion-dentro");
  result.host_login = (await bearer(email, HOST_PASS)) ? "OK" : "FALLA";
  result.host_landing = new URL(host.url()).pathname;
  log("login del anfitrión OK →", result.host_landing);

  // 9. Lado del dato
  const q = await api(tok, `/quotations/${qid}`);
  const l = await api(tok, `/crm/leads/${lead.id}`);
  const act = await api(tok, `/crm/leads/${lead.id}/activity`);
  Object.assign(result, {
    quotation: q.quote_number, quotation_status: q.status, lead_stage: l.stage, acceptance: q.acceptance,
    renders: (await api(tok, `/quotations/${qid}/renders`)).length,
    bot_rows: act.filter((a) => a.description.startsWith("Bot de WhatsApp:")).map((a) => [a.user_id, a.description]),
    b04_rows: act.filter((a) => a.description.startsWith("Cliente en línea (B04):")).map((a) => [a.user_id, a.description]),
    user_rows_by_bot: act.filter((a) => a.user_id && /Apartó el 20\/03\/2027|Creó la cotización/.test(a.description)).length,
  });
  await page.goto(`${WEB}/crm/${lead.id}`);
  await page.getByTestId("quotation-acceptance").waitFor();
  await shot(page, "08-a03-bitacora-y-aceptacion");
  result.PASS = q.status === "ACCEPTED" && l.stage === "WON" && result.renders === 1 && result.host_login === "OK"
    && result.bot_rows.length > 0 && result.bot_rows.every(([u]) => u === null) && result.b04_rows.every(([u]) => u === null)
    && result.user_rows_by_bot === 0 && q.acceptance?.by === "ONLINE";
} catch (e) {
  result.PASS = false;
  result.error = mask(e.message).slice(0, 2000);
  await shot(page, "zz-error").catch(() => {});
} finally {
  writeFileSync(`${OUT}/resultado.json`, mask(JSON.stringify(result, null, 2)));
  console.log(mask(JSON.stringify(result, null, 2)));
  await browser.close();
  process.exit(result.PASS ? 0 : 1);
}
