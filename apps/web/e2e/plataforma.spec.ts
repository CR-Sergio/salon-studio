// Módulos contratables y panel del dueño de la plataforma (DEC 06/11/2026)
import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { ADMIN, API, HACIENDA_ADMIN, PASSWORD, PLATFORM, leadByPhone, loginAs, openSimulator, platformAuth, totpCode, uniq } from "./helpers";

// La segunda prueba entra con un código de respaldo que deja la primera (DEC 12/11/2026: TOTP del panel)
test.describe.configure({ mode: "serial" });

test("el dueño de la plataforma activa la verificación en dos pasos, quita un módulo y el salón lo ve con candado", async ({ page, browser }) => {
  await page.goto("/login");
  await page.getByLabel("Correo electrónico").fill(PLATFORM);
  await page.getByLabel("Contraseña").fill(PASSWORD);
  await page.getByRole("button", { name: /Iniciar sesión|Entrar/ }).click();
  await expect(page).toHaveURL(/\/plataforma$/);
  // DEC 12/11/2026: sin TOTP el panel no abre; se activa con la clave y se guardan los códigos de respaldo
  await expect(page.getByRole("heading", { name: "Verificación en dos pasos" })).toBeVisible();
  await page.getByRole("button", { name: "Generar código QR" }).click();
  platformAuth.secret = (await page.getByTestId("totp-secret").textContent()) ?? "";
  await page.getByLabel("Código de 6 dígitos").fill(totpCode(platformAuth.secret));
  await page.getByRole("button", { name: "Activar" }).click();
  const codes = page.getByRole("list", { name: "Códigos de respaldo" }).getByRole("listitem");
  await expect(codes).toHaveCount(10);
  platformAuth.backup = await codes.allTextContents();
  await page.getByRole("button", { name: "Ya los guardé, continuar" }).click();
  await expect(page.getByRole("heading", { name: "Salones y planes" })).toBeVisible();

  const row = page.locator("tr", { hasText: "Hacienda Demo" });
  await expect(row).toContainText("Ambientación IA");
  await row.getByRole("button", { name: "Editar Hacienda Demo" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Ambientación IA").uncheck();
  await dialog.getByLabel("Renders al mes").fill("30");
  await dialog.getByRole("button", { name: "Guardar" }).click();
  await expect(row).not.toContainText("Ambientación IA");
  await expect(row).toContainText("0 / 30");

  // capa 2 (web): el salón ve el módulo con candado y el ADMIN no puede entrar al panel de la plataforma
  const salon = await browser.newPage();
  const t = await loginAs(salon, HACIENDA_ADMIN);
  await salon.request.post(`${API}/api/v1/locations`, { data: { name: "Jardín Hacienda" }, headers: { Authorization: `Bearer ${t}` } });
  await salon.goto("/recintos");
  await expect(salon.getByTitle("Disponible en tu plan")).toContainText("Ambientación IA");
  await expect(salon.getByRole("region", { name: "Fotos base para ambientación con IA" })).toContainText("Disponible en tu plan");
  await salon.goto("/plataforma");
  await expect(salon).toHaveURL(/\/dashboard$/);
});

test("con TOTP, el login pide el código y un código de respaldo no sirve dos veces", async ({ page }) => {
  const code = platformAuth.backup[0];
  await page.goto("/login");
  await page.getByLabel("Correo electrónico").fill(PLATFORM);
  await page.getByLabel("Contraseña").fill(PASSWORD);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page.getByRole("heading", { name: "Verificación en dos pasos" })).toBeVisible();
  await page.getByLabel("Código de verificación").fill(code);
  await page.getByRole("button", { name: "Verificar" }).click();
  await expect(page.getByRole("heading", { name: "Salones y planes" })).toBeVisible();
  platformAuth.backup.shift();
  const again = await page.request.post("/api/v1/auth/login", { data: { email: PLATFORM, password: PASSWORD } });
  const r = await page.request.post("/api/v1/auth/login/totp", { data: { mfa_token: (await again.json()).mfa_token, code } });
  expect(r.status()).toBe(401);
});

test("Procesamiento IA: no se activa la nube sin prueba y la llave nunca se muestra completa", async ({ page }) => {
  await loginAs(page, PLATFORM);
  await page.goto("/plataforma/ia");
  const cloud = page.locator("article", { hasText: "Nube (RunPod Serverless)" });
  await expect(cloud.getByRole("button", { name: "Activar" })).toBeDisabled();
  const key = "rpa_E2E_LLAVE_COMPLETA_0123456789";
  await cloud.getByLabel("API key de RunPod").fill(key);
  await cloud.getByLabel("Endpoint ID").fill("e2eendpoint");
  await cloud.getByRole("button", { name: "Guardar credenciales" }).click();
  await expect(cloud).toContainText("llave …6789 · endpoint e2eendpoint");
  await expect(page.locator("body")).not.toContainText(key);
  await expect(cloud.getByRole("button", { name: "Activar" })).toBeDisabled();
  await expect(page.getByRole("row", { name: /CREDENTIALS:CLOUD_RUNPOD/ })).toBeVisible(); // historial
});

// Un mensaje que el bot no pudo procesar tras 5 intentos (lo que deja el worker del broker), directo en la base E2E:
// provocar 5 fallas reales tarda 30 s de esperas y el LLM falso nunca falla.
function seedDeadLetter(phone: string) {
  const python = path.resolve(__dirname, "../../../services/core-api/.venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
  const code = `
import sys, sqlalchemy as sa
e = sa.create_engine("postgresql+psycopg://salon:salon@127.0.0.1:5433/salon_e2e")
with e.begin() as c:
    t = c.execute(sa.text("SELECT tenant_id FROM users WHERE email = :e"), {"e": sys.argv[1]}).scalar()
    ch = c.execute(sa.text("INSERT INTO whatsapp.wa_channels (id, tenant_id, provider, phone_number_id, enabled) VALUES (gen_random_uuid(), :t, 'META_CLOUD', :p, false) RETURNING id"), {"t": t, "p": "e2e-dead-" + sys.argv[2][-7:]}).scalar()
    ct = c.execute(sa.text("INSERT INTO whatsapp.wa_contacts (id, tenant_id, channel_id, phone) VALUES (gen_random_uuid(), :t, :ch, :ph) RETURNING id"), {"t": t, "ch": ch, "ph": sys.argv[2]}).scalar()
    c.execute(sa.text("INSERT INTO whatsapp.wa_messages (id, tenant_id, channel_id, contact_id, direction, kind, sender, body, status, attempts, last_error) VALUES (gen_random_uuid(), :t, :ch, :ct, 'IN', 'text', 'CONTACT', CAST('{\\"text\\": \\"Hola\\"}' AS jsonb), 'DEAD', 5, 'RuntimeError: Ollama caído')"), {"t": t, "ch": ch, "ct": ct})
`;
  execFileSync(python, ["-c", code, ADMIN, phone]);
}

test("la cola de fallidos muestra el mensaje DEAD con el teléfono enmascarado", async ({ page }) => {
  const phone = `+52814${uniq()}`;
  seedDeadLetter(phone);
  await loginAs(page, PLATFORM);
  await page.goto("/plataforma/whatsapp");
  const queue = page.getByRole("region", { name: "Cola de fallidos" });
  const row = queue.getByRole("row", { name: /Ollama caído/ });
  await expect(row).toContainText("Salón Studio · Banquetería & Galas");
  await expect(row).toContainText(`${phone.slice(0, 4)}…${phone.slice(-2)}`);
  await expect(row.getByRole("cell").nth(3)).toHaveText("5");
  await expect(page.locator("body")).not.toContainText(phone.slice(4));
});

test("si falla la cola de fallidos no dice \"Sin mensajes fallidos\"", async ({ page }) => {
  await loginAs(page, PLATFORM);
  await page.route("**/api/v1/platform/whatsapp/dead-letters", (r) => r.fulfill({ status: 500, contentType: "application/json", body: '{"detail": "caído"}' }));
  await page.goto("/plataforma/whatsapp");
  const queue = page.getByRole("region", { name: "Cola de fallidos" });
  await expect(queue.getByRole("alert")).toContainText("No se pudo cargar la cola de fallidos");
  await expect(queue).not.toContainText("Sin mensajes fallidos");
});

const SALON = "Salón Studio · Banquetería & Galas";
type TenantRow = { id: string; name: string; max_whatsapp_month: number | null; usage_month: Record<string, number> };

/** El dueño de la plataforma en su propia página: consumo y límite de WhatsApp del salón demo. */
async function owner(browser: Browser) {
  const page = await browser.newPage();
  const headers = { Authorization: `Bearer ${await loginAs(page, PLATFORM)}` };
  const salon = async (): Promise<TenantRow> =>
    ((await (await page.request.get(`${API}/api/v1/platform/tenants`, { headers })).json()) as TenantRow[]).find((t) => t.name === SALON)!;
  const setLimit = async (limit: number | null) =>
    expect((await page.request.patch(`${API}/api/v1/platform/tenants/${(await salon()).id}`, { headers, data: { max_whatsapp_month: limit } })).ok()).toBeTruthy();
  return { salon, setLimit, used: async () => (await salon()).usage_month.WHATSAPP_MESSAGE ?? 0 };
}

/** Un lead nuevo que ya escribió por el simulador (ventana de 24 h abierta). */
async function leadFromSimulator(page: Page, prefix: string) {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const id = uniq();
  const phone = `81 ${prefix}${id}`;
  const { say, conversation } = await openSimulator(page, phone, `Ana ${prefix} ${id}`);
  await say("Hola");
  await expect(conversation).toContainText("Soy el asistente virtual", { timeout: 20_000 });
  return { headers, lead: await leadByPhone(page, headers, phone) };
}

test("en el límite mensual el portal muestra QUOTA_EXCEEDED al escribir desde A03", async ({ page, browser }) => {
  // PLAN_FASE3 §2 y §10 Sprint 9: 429 QUOTA_EXCEEDED en las 3 capas; aquí, la del portal
  const plan = await owner(browser);
  const original = (await plan.salon()).max_whatsapp_month;
  const { lead } = await leadFromSimulator(page, "6");
  await plan.setLimit(await plan.used());
  try {
    await page.goto(`/crm/${lead.id}`);
    const conv = page.getByRole("region", { name: "Conversación de WhatsApp" });
    await conv.getByRole("button", { name: "Tomar conversación" }).click();
    await expect(conv).toContainText("Atiende: humano");
    await conv.getByLabel("Mensaje para el cliente").fill("¿Te late el jueves?");
    await conv.getByRole("button", { name: "Enviar", exact: true }).click();
    await expect(conv.getByRole("alert")).toContainText(/Llegaste al límite de (\d+ )?mensajes de WhatsApp/);
    await expect(conv.locator('[data-sender="AGENT"]')).toHaveCount(0);
  } finally {
    await plan.setLimit(original);
  }
});

test("A05 manda el render como imagen y A06 el PDF como documento; cada uno cuenta 1 en el consumo", async ({ page, browser }) => {
  // PLAN_FASE3 §10 Sprint 10 (render como imagen, PDF como documento, +1 cada uno)
  const plan = await owner(browser);
  const { headers, lead } = await leadFromSimulator(page, "7");
  const locations: { id: string }[] = await (await page.request.get(`${API}/api/v1/locations`, { headers })).json();
  let locationId = "";
  for (const l of locations) {
    const photos: { label: string | null }[] = await (await page.request.get(`${API}/api/v1/locations/${l.id}/photos`, { headers })).json();
    if (photos.some((p) => p.label === "Cámara E2E · Mesas")) locationId = l.id;
  }
  const q = await (await page.request.post(`${API}/api/v1/quotations`, { headers, data: { lead_id: lead.id } })).json();
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { location_id: locationId, guest_count: 100, event_date: "2027-05-08" } });
  const before = await plan.used();

  await page.goto(`/ambientacion?cotizacion=${q.id}`);
  await page.getByRole("complementary", { name: /Capas de la zona/ }).getByRole("button", { name: /Silla Crossback/ }).click();
  await page.getByRole("button", { name: "Vista previa rápida" }).click();
  await expect(page.getByText(/Listo en \d+ s/)).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: "Enviar por WhatsApp" }).click();
  await expect(page.getByRole("status")).toContainText("Render enviado por WhatsApp");

  const items: { id: string }[] = await (await page.request.get(`${API}/api/v1/catalog/items`, { headers })).json();
  expect((await page.request.post(`${API}/api/v1/quotations/${q.id}/items`, { headers, data: { catalog_item_id: items[0].id, quantity: "1" } })).ok()).toBeTruthy();
  expect((await page.request.post(`${API}/api/v1/quotations/${q.id}/send`, { headers })).ok()).toBeTruthy();
  await page.goto(`/cotizador/${q.id}`);
  await page.getByRole("button", { name: "Enviar por WhatsApp" }).click();
  await expect(page.getByRole("status")).toContainText("Cotización enviada por WhatsApp.");
  expect(await plan.used()).toBe(before + 2);

  await page.goto(`/crm/${lead.id}`);
  const agent = page.getByRole("region", { name: "Conversación de WhatsApp" }).locator('[data-sender="AGENT"]');
  await expect(agent.filter({ hasText: "Representación ilustrativa generada con IA" })).toContainText("image");
  await expect(agent.filter({ hasText: `${q.quote_number}.pdf` })).toContainText("description");
});
