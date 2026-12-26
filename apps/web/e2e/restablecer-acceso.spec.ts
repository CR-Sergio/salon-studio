// #140 · P-43: el anfitrión olvidó su contraseña y Gerencia le manda un acceso nuevo desde la ficha (MrM, 26/12/2026)
import { expect, test } from "@playwright/test";
import { ADMIN, API, SALES, loginAs, uniq } from "./helpers";

test("A03: Gerencia restablece el acceso y ve antes a qué teléfono y correo va", async ({ page, browser }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const post = async (path: string, data: object = {}) => {
    const r = await page.request.post(`${API}/api/v1${path}`, { headers, data });
    expect(r.ok(), `${path}: ${await r.text()}`).toBeTruthy();
    return r.json();
  };
  const get = async (path: string) => (await page.request.get(`${API}/api/v1${path}`, { headers })).json();
  const location = (await get("/locations")).find((l: { name: string }) => l.name === "Jardín Principal");
  const item = (await get("/catalog/items")).find((c: { item_name: string }) => c.item_name.startsWith("Menú Gala 4 tiempos"));
  const id = uniq();
  const email = `olvido${id}@example.com`;
  const day = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Mexico_City" }).format(new Date(Date.now() + 431 * 86_400_000));
  const lead = await post("/crm/leads", { first_name: `Olvido ${id}`, phone: `813${id}`, email });
  await post("/whatsapp/simulator/messages", { phone: lead.phone, text: "Hola" }); // el primer mensaje enciende el número simulado del salón
  const q = await post("/quotations", { lead_id: lead.id });
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: day, location_id: location.id, guest_count: 100 } });
  await post(`/quotations/${q.id}/items`, { catalog_item_id: item.id, quantity: 100 });
  await post(`/quotations/${q.id}/send`);
  const accepted = await post(`/quotations/${q.id}/accept`);
  await post(`/quotations/${q.id}/payments`, { kind: "DEPOSIT", amount: accepted.breakdown.payments[0].amount });

  const newLink = async () => {
    let token = "";
    const { phone } = await get(`/crm/leads/${lead.id}`);
    await expect.poll(async () => {
      const { messages } = await get(`/whatsapp/simulator/messages?phone=${encodeURIComponent(phone)}`);
      const last = messages.map((m: object) => JSON.stringify(m).match(/\/anfitrion\/acceso\/([\w-]+)/)?.[1]).filter(Boolean).at(-1) ?? "";
      const open = last && (await page.request.get(`${API}/api/v1/public/host-invites/${last}`)).ok();
      if (open) token = last;
      return !!open;
    }, { timeout: 20_000 }).toBe(true);
    return token;
  };
  const first = await page.request.post(`${API}/api/v1/public/host-invites/${await newLink()}`, { data: { password: "la-que-olvido-1" } });
  expect(first.ok()).toBeTruthy();

  await page.goto(`/crm/${lead.id}`);
  await expect(page.getByRole("button", { name: "Reenviar acceso" })).toHaveCount(0);
  await page.getByRole("button", { name: "Restablecer acceso" }).click();
  const dialog = page.getByRole("alertdialog", { name: "Restablecer acceso" });
  await expect(dialog).toContainText(`813${id}`);
  await expect(dialog).toContainText(email);
  await dialog.getByRole("button", { name: "Restablecer y mandar" }).click();
  await expect(page.getByText("Se mandó el enlace nuevo", { exact: false }).first()).toBeVisible();

  const guest = await (await browser.newContext()).newPage();
  const login = (password: string) => guest.request.post(`${API}/api/v1/auth/login`, { data: { email, password } });
  expect((await login("la-que-olvido-1")).status()).toBe(401);
  await guest.goto(`/anfitrion/acceso/${await newLink()}`);
  await guest.getByLabel("Contraseña (mínimo 10 caracteres)").fill("la-nueva-clave-2");
  await guest.getByLabel("Repite la contraseña").fill("la-nueva-clave-2");
  await guest.getByRole("button", { name: "Crear mi acceso" }).click();
  await expect(guest.getByText(`Listo. Entra con ${email}`)).toBeVisible();
  expect((await login("la-nueva-clave-2")).status()).toBe(200);
});

test("A03: Ventas no ve «Restablecer acceso»", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, SALES)}` };
  const leads: { id: string; stage: string }[] = await (await page.request.get(`${API}/api/v1/crm/leads`, { headers })).json();
  const won = leads.find((l) => l.stage === "WON")!;
  await page.goto(`/crm/${won.id}`);
  await expect(page.getByRole("link", { name: "CRM de Leads" }).last()).toBeVisible();
  await expect(page.getByRole("button", { name: /acceso$/ })).toHaveCount(0);
  expect((await page.request.get(`${API}/api/v1/leads/${won.id}/host-access/reset`, { headers })).status()).toBe(403);
});
