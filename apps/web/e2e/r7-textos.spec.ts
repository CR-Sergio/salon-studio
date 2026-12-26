// #138 · textos de desarrollo a la vista, fotos que no cargan, nombres muy largos, teléfono y sesión vencida.
// expect.soft: una corrida enseña todos los apartados que fallan.
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

const overflow = (page: Page, selector: string) => page.locator(selector).first().evaluate((el) => el.scrollWidth - el.clientWidth);

async function admin(page: Page) {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  return {
    get: async (path: string) => (await page.request.get(`${API}/api/v1${path}`, { headers })).json(),
    send: async (method: "post" | "patch", path: string, data: object) => {
      const r = await page.request[method](`${API}/api/v1${path}`, { headers, data });
      expect(r.ok(), `${path}: ${await r.text()}`).toBeTruthy();
      return r.json();
    },
  };
}

test("#138: sin textos de desarrollo, sin fotos rotas y sin cero delante", async ({ page }) => {
  await admin(page);

  await page.goto("/reglas");
  const hours = page.getByLabel("Mantener la fecha apartada");
  await hours.press("End");
  await hours.press("Backspace");
  await hours.press("Backspace");
  await expect.soft(hours).toHaveValue("");
  await hours.pressSequentially("72");
  await expect.soft(hours).toHaveValue("72");

  await page.getByRole("tab", { name: "Descuentos y cupones" }).click();
  await expect.soft(page.getByText("Por defecto, lo que se cobra por persona: banquete y bebidas.")).toBeVisible();
  const minGuests = page.getByLabel("Desde (invitados) (tramo 1)");
  await minGuests.fill("");
  await expect.soft(minGuests).toHaveValue("");

  await page.route((url) => url.hostname !== "localhost" && url.hostname !== "127.0.0.1", (route) =>
    route.request().resourceType() === "image" ? route.abort() : route.continue());
  await page.goto("/catalogo");
  await page.getByRole("button", { name: "Copa de cristal con filo de oro" }).first().click();
  await expect.soft(page.getByText("Se usa en los renders de Ambientación IA.")).toBeVisible();
  const broken = () => page.locator("main img").evaluateAll((imgs) => (imgs as HTMLImageElement[]).filter((i) => i.complete && !i.naturalWidth).length);
  await expect.soft.poll(broken, { timeout: 8_000 }).toBe(0);

  await page.route("**/api/v1/dashboard*", async (route) => {
    const data = await (await route.fetch()).json();
    const alert = { quotation_id: "x", installment: "Segundo pago", event_title: "Boda de prueba", quote_number: "COT-0001",
      amount_due: "100.00", due_date: "2030-01-10", days: 2, overdue: false };
    await route.fulfill({ json: { ...data, payment_alerts: [alert] } });
  });
  await page.goto("/dashboard");
  await expect.soft(page.getByRole("button", { name: "Enviar recordatorio" }).first()).toHaveAttribute("title", "Todavía no disponible");

  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: { id: "x", tenant_id: null, email: "p@salon-studio.example",
    full_name: "Plataforma", role: "PLATFORM_OWNER", totp_enabled: true } }));
  await page.route("**/api/v1/platform/**", (route) => route.fulfill({ json: [] }));
  await page.goto("/plataforma/whatsapp");
  await expect(page.getByRole("heading", { name: "WhatsApp", exact: true })).toBeVisible();
  await expect.soft(page.getByText("docs/")).toHaveCount(0);
});

test("#138: un nombre muy largo no descuadra y el botón no tapa la etiqueta de la foto", async ({ page }) => {
  const api = await admin(page);
  const long = `Maximiliano${"o".repeat(60)}${uniq()}`;
  const locations: { id: string }[] = await api.get("/locations");
  let locationId = "";
  for (const l of locations) {
    const photos: { label: string | null }[] = await api.get(`/locations/${l.id}/photos`);
    if (photos.some((p) => p.label === "Cámara E2E · Mesas")) locationId = l.id;
  }
  const lead = await api.send("post", "/crm/leads", { first_name: long, phone: `+52 81 ${uniq()}1` });
  const q = await api.send("post", "/quotations", { lead_id: lead.id });
  await api.send("patch", `/quotations/${q.id}`, { location_id: locationId, guest_count: 100 });

  await page.goto("/cotizador");
  await expect(page.getByRole("cell", { name: long })).toBeVisible();
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect.soft.poll(() => overflow(page, "div:has(> table)"), { message: "lista de cotizaciones" }).toBeLessThanOrEqual(0);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/crm/${lead.id}`);
  await expect(page.getByRole("heading", { level: 1, name: long })).toBeVisible();
  await expect.soft.poll(() => overflow(page, "main"), { message: "ficha" }).toBeLessThanOrEqual(0);
  await page.goto(`/cotizador/${q.id}`);
  await expect(page.getByRole("link", { name: long })).toBeVisible();
  await expect.soft.poll(() => overflow(page, "main"), { message: "cotizador" }).toBeLessThanOrEqual(0);

  await page.goto(`/ambientacion?cotizacion=${q.id}`);
  const label = await page.getByText("Foto real vacía (Espacio Base)").boundingBox();
  const button = await page.getByRole("button", { name: "Modo presentación" }).boundingBox();
  const apart = label!.x + label!.width <= button!.x || label!.y + label!.height <= button!.y || button!.y + button!.height <= label!.y;
  expect.soft(apart, "el botón no encima la etiqueta").toBeTruthy();

  await page.route("**/public/proposals/*", (route) => route.fulfill({ json: {
    tenant: "Salón Studio", timezone: "America/Mexico_City", folio: "COT-0009", status: "SENT", valid_until: "2030-01-10", client: long,
    brand: { name: "Salón Studio", tagline: null, palette: { primary: "#8a6d1d", soft: "#e9d9a8", ink: "#5c4811", dark: "#1b2338" },
      logo_url: null, contact_phone: null, contact_email: null, website: null, proposal_note: null },
    event_type: null, event_type_label: null, event_date: "2030-03-20", location: "Salón", guests: 100, executive: "Carlos", items: [],
    breakdown: { subtotal: "100.00", discount_amount: "0", discount_source: null, volume_discount: { percentage: "0", amount: "0" },
      coupon_discount: { percentage: "0", amount: "0" }, holiday_surcharge: { applies: false, name: null, percentage: "0", amount: "0" },
      tax: { percentage: "16", amount: "16.00" }, total: "116.00", payments: [] },
    accepted_at: null, hold_expires_at: null, hold_hours: 48, event_confirmed: false, event_cancelled: false, date_held_by_other: false,
    date_passed: false, unavailable: false, date_confirmed_elsewhere: false, whatsapp: true,
    cancellation_policy: [], renders: [], payment: { provider: "MANUAL", title: "Pago del anticipo", text: "Instrucciones." },
  } }));
  await page.goto("/propuesta/prueba");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(long);
  await expect.soft.poll(() => page.evaluate(() => document.documentElement.scrollWidth), { message: "propuesta" }).toBeLessThanOrEqual(390);
});

test("#138: si la sesión venció al guardar, avisa que no se guardó", async ({ page, context }) => {
  await admin(page);
  await page.goto("/crm");
  await page.getByRole("banner").getByRole("button", { name: "Nuevo lead" }).click();
  const dialog = page.getByRole("dialog", { name: "Nuevo lead" });
  await dialog.getByLabel(/^Nombre/).fill(`Sesión ${uniq()}`);
  await dialog.getByLabel(/Teléfono/).fill(`+52 81 ${uniq()}2`);
  await context.clearCookies();
  await dialog.getByRole("button", { name: "Guardar lead" }).click();
  await page.waitForURL("**/login");
  await expect(page.getByRole("status")).toHaveText("Tu sesión venció y lo último no se guardó. Entra de nuevo y vuelve a capturarlo.");
});
