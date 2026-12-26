import { execFileSync } from "node:child_process";
import { createHmac } from "node:crypto";
import path from "node:path";
import { expect, type APIRequestContext, type Browser, type Page } from "@playwright/test";

// API de pruebas que levanta playwright.config.ts (base salon_e2e)
export const API = "http://127.0.0.1:8001";
export const DOOR = "http://localhost:3002"; // app de recepción (apps/mobile) en su versión web
// Salida de los tres servidores de pruebas (api.log, broker.log, web.log); *.log no entra en git
export const SERVER_LOGS = path.resolve(__dirname, "../.e2e-logs");
// Usuarios del seed (la base E2E se siembra en cada corrida) (services/core-api/app/seed.py)
export const ADMIN = "mariana@salon-studio.example";
export const SALES = "carlos@salon-studio.example";
const DEV_PASSWORD = "salon2026";
// El core-api solo entrega el JWT en el cuerpo a clientes "native" (la web usa la cookie): las pruebas lo piden para la API directa
const NATIVE = { "X-Client-Type": "native" };

export async function token(request: APIRequestContext, email: string) {
  const r = await request.post(`${API}/api/v1/auth/login`, { data: { email, password: DEV_PASSWORD }, headers: NATIVE });
  return (await r.json()).access_token as string;
}

/** Inicia sesión por el proxy de la web: la cookie httpOnly queda en el contexto del navegador (DEC 12/11/2026).
 * Devuelve el token Bearer para las llamadas directas a la API de pruebas. */
export async function loginAs(page: Page, email: string) {
  const r = await page.request.post("/api/v1/auth/login", { data: { email, password: DEV_PASSWORD }, headers: NATIVE });
  const body = await r.json();
  if (!body.mfa_required) return body.access_token as string;
  // PLATFORM_OWNER con TOTP: un código de respaldo de los que guardó la prueba que lo activó (de un solo uso)
  if (platformAuth.backup.length < 2) {
    // siempre queda uno: así se sabe que está activo. Se acabaron, o Playwright reinició el proceso tras una falla y se perdieron: se activa de nuevo
    resetTotp();
    await enableTotp(page, { Authorization: `Bearer ${await loginAs(page, email)}` });
    return loginAs(page, email);
  }
  const code = platformAuth.backup.shift();
  const r2 = await page.request.post("/api/v1/auth/login/totp", { data: { mfa_token: body.mfa_token, code }, headers: NATIVE });
  return (await r2.json()).access_token as string;
}

/** Lo que dejó la activación del TOTP del PLATFORM_OWNER en esta corrida (la base E2E es nueva en cada corrida). */
export const platformAuth: { secret: string; backup: string[] } = { secret: "", backup: [] };

/** Deja al dueño sin TOTP, como recién sembrado: plataforma.spec.ts lo activa desde la pantalla. */
export function resetTotp() {
  const coreApi = path.resolve(__dirname, "../../../services/core-api");
  execFileSync(path.join(coreApi, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python"), ["-c", `
import sys, sqlalchemy as sa
with sa.create_engine("postgresql+psycopg://salon:salon@127.0.0.1:5433/salon_e2e").begin() as c:
    c.execute(sa.text("UPDATE users SET totp_enabled = false, totp_secret_enc = NULL, totp_backup_hashes = '[]', totp_last_step = NULL WHERE email = :e"), {"e": sys.argv[1]})
`, PLATFORM]);
  Object.assign(platformAuth, { secret: "", backup: [] });
}

/** Código TOTP (RFC 6238, SHA-1, 6 dígitos, 30 s) para la clave base32 que muestra la web al activarlo. */
export function totpCode(secret: string, at = Date.now()): string {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const bits = secret.replace(/=+$/, "").toUpperCase().split("").map((c) => alphabet.indexOf(c).toString(2).padStart(5, "0")).join("");
  const key = Buffer.from(bits.match(/.{8}/g)!.map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(at / 30_000)));
  const h = createHmac("sha1", key).update(counter).digest();
  const o = h[h.length - 1] & 0xf;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

export const uniq = () => Date.now().toString().slice(-7);
export const HACIENDA_ADMIN = "admin@hacienda-demo.example"; // tenant 2 del seed
export const PLATFORM = "plataforma@salon-studio.example"; // PLATFORM_OWNER (DEC 06/11/2026)
export const PASSWORD = DEV_PASSWORD;

/** Abre el simulador con un teléfono (y nombre de perfil) y regresa cómo escribir y dónde leer la conversación. */
export async function openSimulator(page: Page, phone: string, name?: string) {
  await page.goto("/simulador-whatsapp");
  if (name) await page.getByLabel("Nombre en WhatsApp").fill(name);
  await page.getByLabel("Teléfono del cliente").fill(phone);
  const sim = page.getByRole("region", { name: "Teléfono simulado" });
  const say = async (text: string) => {
    await sim.getByRole("textbox", { name: "Mensaje" }).fill(text);
    await sim.getByRole("button", { name: "Enviar" }).click();
  };
  return { sim, say, conversation: sim.getByRole("list", { name: "Conversación" }) };
}

type LeadRow = { id: string; phone: string | null; first_name: string; stage: string; event_type: string | null; guest_count: number | null;
  budget: string | number | null; source: string };

/** El lead que creó el bot para un teléfono (por sus últimos 7 dígitos). */
export async function leadByPhone(page: Page, headers: Record<string, string>, phone: string): Promise<LeadRow> {
  const d = await (await page.request.get(`${API}/api/v1/crm/leads`, { headers })).json();
  const digits = phone.replace(/\D/g, "").slice(-7);
  const lead = ((d.items ?? d) as LeadRow[]).find((l) => l.phone?.endsWith(digits));
  if (!lead) throw new Error(`Sin lead para el teléfono …${digits}`);
  return lead;
}

const SALON = "Salón Studio · Banquetería & Galas";
type TenantRow = { id: string; name: string; max_whatsapp_month: number | null; usage_month: Record<string, number> };

/** Activa por API el TOTP del dueño, como lo hace plataforma.spec.ts por la pantalla. Devuelve el token nuevo, o el mismo si ya estaba activo. */
export async function enableTotp(page: Page, auth: { Authorization: string }): Promise<string> {
  if (platformAuth.backup.length) return auth.Authorization.replace("Bearer ", "");
  const headers = { ...auth, ...NATIVE };
  const setup = await (await page.request.post(`${API}/api/v1/auth/totp/setup`, { headers })).json();
  const enabled = await (await page.request.post(`${API}/api/v1/auth/totp/enable`, { headers, data: { code: totpCode(setup.secret) } })).json();
  Object.assign(platformAuth, { secret: setup.secret, backup: enabled.backup_codes });
  return enabled.access_token as string;
}

/** El dueño de la plataforma en su propia página: consumo y límite de WhatsApp del salón demo. */
export async function owner(browser: Browser) {
  const page = await browser.newPage();
  let headers = { Authorization: `Bearer ${await loginAs(page, PLATFORM)}` };
  if ((await page.request.get(`${API}/api/v1/platform/tenants`, { headers })).status() === 403) {
    // El panel pide TOTP y esta corrida no pasó por plataforma.spec.ts: se activa por API, como lo haría esa prueba
    headers = { Authorization: `Bearer ${await enableTotp(page, headers)}` };
  }
  const salon = async (): Promise<TenantRow> =>
    ((await (await page.request.get(`${API}/api/v1/platform/tenants`, { headers })).json()) as TenantRow[]).find((t) => t.name === SALON)!;
  const setLimit = async (limit: number | null) =>
    expect((await page.request.patch(`${API}/api/v1/platform/tenants/${(await salon()).id}`, { headers, data: { max_whatsapp_month: limit } })).ok()).toBeTruthy();
  return { salon, setLimit, used: async () => (await salon()).usage_month.WHATSAPP_MESSAGE ?? 0 };
}

/** El día de hoy (más `plus`) en la zona de los salones del seed. */
export const salonDay = (plus = 0) => new Intl.DateTimeFormat("en-CA", { timeZone: "America/Mexico_City" }).format(new Date(Date.now() + plus * 86_400_000));

/** Cotización de 100 personas con el anticipo pagado → evento confirmado, por la misma API que usa A06. */
export async function confirmedEvent(page: Page, headers: Record<string, string>, day: string, place = "Jardín Principal") {
  const post = async (path: string, data: object = {}) => {
    const r = await page.request.post(`${API}/api/v1${path}`, { headers, data });
    expect(r.ok(), `${path}: ${await r.text()}`).toBeTruthy();
    return r.json();
  };
  const get = async (path: string) => (await page.request.get(`${API}/api/v1${path}`, { headers })).json();
  const phone = `811${uniq()}`;
  const lead = await post("/crm/leads", { first_name: `Cierre ${uniq()}`, phone });
  const location = (await get("/locations")).find((l: { name: string }) => l.name === place);
  const item = (await get("/catalog/items")).find((c: { item_name: string }) => c.item_name.startsWith("Menú Gala 4 tiempos"));
  const q = await post("/quotations", { lead_id: lead.id });
  expect((await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: day, location_id: location.id, guest_count: 100 } })).ok()).toBeTruthy();
  await post(`/quotations/${q.id}/items`, { catalog_item_id: item.id, quantity: 100 });
  await post(`/quotations/${q.id}/send`);
  const accepted = await post(`/quotations/${q.id}/accept`);
  const paid = await post(`/quotations/${q.id}/payments`, { kind: "DEPOSIT", amount: accepted.breakdown.payments[0].amount });
  return { id: paid.event_id as string, quotation: q.id as string, phone, lead: lead.first_name as string };
}
