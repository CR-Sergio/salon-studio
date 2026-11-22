// Enlaces firmados (B04 /propuesta/<token> y acceso del anfitrión /anfitrion/acceso/<token>, con sus rutas /api/v1/public):
// se abren de verdad, sin sesión, y su token no queda en ningún log de los tres servidores (core-api, broker y web);
// sus páginas mandan Referrer-Policy: no-referrer. Los logs los escribe playwright.config.ts en SERVER_LOGS.
import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, API, SERVER_LOGS, loginAs } from "./helpers";

type Lead = { id: string; first_name: string; phone: string };
type Msg = { direction: string; body: Record<string, unknown> };
const SIGNED = /\/(?:propuesta|anfitrion\/acceso|api\/v1\/public\/[a-z-]+)\/(?!•••)[^\s/?"'#]+/g;
const read = (name: string) => fs.readFileSync(path.join(SERVER_LOGS, `${name}.log`), "utf8");

async function linkSentTo(page: Page, headers: Record<string, string>, phone: string, prefix: string): Promise<string> {
  const re = new RegExp(`${prefix}([A-Za-z0-9._~-]+)`);
  let token = "";
  await expect.poll(async () => {
    const r = await page.request.get(`${API}/api/v1/whatsapp/simulator/messages?phone=${encodeURIComponent(phone)}`, { headers });
    const out = ((await r.json()).messages as Msg[]).filter((m) => m.direction === "OUT").map((m) => JSON.stringify(m.body).match(re)?.[1]);
    token = out.filter(Boolean).at(-1) ?? "";
    return token.length > 8;
  }, { timeout: 20_000 }).toBe(true);
  return token;
}

test("el token de los enlaces firmados no queda en ningún log y sus páginas no mandan Referer", async ({ page, browser }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const leads: Lead[] = await (await page.request.get(`${API}/api/v1/crm/leads`, { headers })).json();
  const lead = (name: string) => leads.find((l) => l.first_name === name)!;

  // B04: la propuesta enviada de Ana Paula (seed) sale por WhatsApp con su enlace; primero ella escribe (ventana de 24 h)
  const ana = lead("Ana Paula Santos");
  const [cot] = await (await page.request.get(`${API}/api/v1/quotations?lead_id=${ana.id}`, { headers })).json();
  const sim = await page.request.post(`${API}/api/v1/whatsapp/simulator/messages`, { headers, data: { phone: ana.phone, text: "Hola" } });
  expect(sim.ok()).toBeTruthy();
  const sent = await page.request.post(`${API}/api/v1/whatsapp/quotations/${cot.id}/send`, { headers });
  expect(sent.ok(), await sent.text()).toBeTruthy();
  const proposal = await linkSentTo(page, headers, ana.phone, "/propuesta/");

  // Acceso del anfitrión: Fernanda (seed, WON) recibe uno nuevo; si no sale por WhatsApp, la respuesta lo trae para copiarlo
  const fernanda = lead("Fernanda Garza");
  const resend = await (await page.request.post(`${API}/api/v1/leads/${fernanda.id}/host-access/resend`, { headers })).json();
  const host = resend.url?.split("/anfitrion/acceso/")[1] ?? (await linkSentTo(page, headers, fernanda.phone, "/anfitrion/acceso/"));

  // Sin sesión, como el cliente: cada página pide su ruta /api/v1/public por el proxy de la web
  const anon = await (await browser.newContext()).newPage();
  const b04 = await anon.goto(`/propuesta/${proposal}`);
  expect.soft(b04?.headers()["referrer-policy"]).toBe("no-referrer");
  await expect(anon.getByRole("heading", { name: /^Propuesta para / })).toBeVisible();
  expect((await anon.request.post(`/api/v1/public/proposals/${proposal}/accept`, { data: { accept_terms: false } })).status()).toBe(422);
  const access = await anon.goto(`/anfitrion/acceso/${host}`);
  expect.soft(access?.headers()["referrer-policy"]).toBe("no-referrer");
  await expect(anon.getByRole("heading", { name: "Tu panel de anfitrión" })).toBeVisible();

  // Cada servidor ya escribió su línea de acceso (con el token tapado); ninguno trae un token, ni de esta prueba ni de otra
  await expect.poll(() => read("web").includes("/anfitrion/acceso/") && read("api").includes("/api/v1/public/host-invites/"), { timeout: 15_000 })
    .toBe(true);
  for (const name of ["api", "broker", "web"]) {
    const text = read(name);
    for (const [what, token] of [["B04", proposal], ["anfitrión", host]])
      expect.soft(text.includes(token), `${name}.log trae el token de ${what}`).toBe(false);
    expect.soft(text.match(SIGNED)?.length ?? 0, `${name}.log trae enlaces firmados sin tapar`).toBe(0);
  }
  // con includes y no toContain: un fallo no imprime el log (que traería los tokens)
  expect(read("api").includes("/api/v1/public/proposals/•••/accept"), "api.log escribe la ruta con el token tapado").toBe(true);
  expect(read("web").includes("/propuesta/•••"), "web.log escribe la ruta con el token tapado").toBe(true);
});
