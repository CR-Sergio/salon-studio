// Errores chicos del portal vistos al leer el código (ronda 7, "web-vecinos"), uno por pantalla.
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, API, PLATFORM, enableTotp, loginAs, salonDay, uniq } from "./helpers";

async function session(page: Page) {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const get = async (path: string) => (await page.request.get(`${API}/api/v1${path}`, { headers })).json();
  const post = async (path: string, data: object = {}) => {
    const r = await page.request.post(`${API}/api/v1${path}`, { headers, data });
    expect(r.ok(), `${path}: ${await r.text()}`).toBeTruthy();
    return r.json();
  };
  return { headers, get, post };
}

/** Lead con `n` cotizaciones enviadas para la misma fecha y recinto. */
async function proposals(page: Page, day: string, place: string, n: number) {
  const { headers, get, post } = await session(page);
  const name = `Vecinos ${uniq()}`;
  const lead = await post("/crm/leads", { first_name: name, phone: `811${uniq()}` });
  const location = (await get("/locations")).find((l: { name: string }) => l.name === place);
  const item = (await get("/catalog/items")).find((c: { item_name: string }) => c.item_name.startsWith("Menú Gala 4 tiempos"));
  const ids: string[] = [];
  for (let i = 0; i < n; i++) {
    const q = await post("/quotations", { lead_id: lead.id });
    expect((await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: day, location_id: location.id, guest_count: 100 } })).ok()).toBeTruthy();
    await post(`/quotations/${q.id}/items`, { catalog_item_id: item.id, quantity: 100 });
    await post(`/quotations/${q.id}/send`);
    ids.push(q.id);
  }
  return { ids, name, lead, post };
}

test("ambientación: un doble clic manda un solo render y cambiar de cámara no suelta los botones", async ({ page }) => {
  const { headers, get, post } = await session(page);
  let locationId = "";
  let photos: { id: string; label: string | null }[] = [];
  for (const l of await get("/locations")) {
    const list = await get(`/locations/${l.id}/photos`);
    if (list.some((p: { label: string | null }) => p.label === "Cámara E2E · Mesas")) [locationId, photos] = [l.id, list];
  }
  const photo = photos.find((p) => p.label === "Cámara E2E · Mesas")!;
  await page.route(`**/api/v1/locations/${locationId}/photos`, (r) =>
    r.fulfill({ json: [photo, { ...photo, id: "00000000-0000-0000-0000-000000000701", label: "Otra toma" }] }));
  const running = { id: "00000000-0000-0000-0000-000000000702", status: "RUNNING", progress: 40, level: "HIGH", location_photo_id: photo.id, warnings: [] };
  let sent = 0;
  await page.route("**/api/v1/ai/render-decoration", async (r) => {
    sent++;
    await new Promise((ok) => setTimeout(ok, 800));
    await r.fulfill({ json: running });
  });
  await page.route("**/api/v1/ai/renders/*", (r) => r.fulfill({ json: running }));
  const lead = await post("/crm/leads", { first_name: `Vecinos ${uniq()}`, phone: `811${uniq()}` });
  const q = await post("/quotations", { lead_id: lead.id });
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { location_id: locationId } });
  await page.goto(`/ambientacion?cotizacion=${q.id}`);
  await page.getByRole("complementary", { name: /Capas de la zona/ }).getByRole("button", { name: /Mantel Velvet Terracota/ }).click();

  const high = page.getByRole("button", { name: "Generar render en alta calidad" });
  await high.dblclick();
  await expect(page.getByRole("progressbar")).toBeVisible();
  expect.soft(sent).toBe(1);

  await page.getByLabel("Cámara", { exact: true }).selectOption({ label: "Otra toma" });
  // sin reintentos a propósito: la consulta siguiente volvería a bloquearlos
  expect.soft(await high.isDisabled()).toBe(true);
  expect.soft(await page.getByRole("button", { name: "Vista previa rápida" }).isDisabled()).toBe(true);
});

test("ficha del lead: si las cotizaciones no cargan, lo dice y deja reintentar", async ({ page }) => {
  const { post } = await session(page);
  const lead = await post("/crm/leads", { first_name: `Vecinos ${uniq()}`, phone: `811${uniq()}` });
  const url = `**/api/v1/quotations?lead_id=${lead.id}`;
  await page.route(url, (r) => r.fulfill({ status: 500, json: {} }));
  await page.goto(`/crm/${lead.id}`);
  const box = page.getByRole("region", { name: "Cotizaciones vinculadas" });
  await expect(box.getByRole("alert")).toContainText("No se pudieron cargar las cotizaciones.", { timeout: 10_000 });
  await expect(box).not.toContainText("Sin cotizaciones todavía");
  await page.unroute(url);
  await box.getByRole("button", { name: "Reintentar" }).click();
  await expect(box).toContainText("Sin cotizaciones todavía");
});

test("anfitrión: una contraseña pegada demasiado larga se ve entera y avisa", async ({ page }) => {
  let posted = 0;
  await page.route("**/api/v1/public/host-invites/*", (r) => {
    if (r.request().method() === "POST") posted++;
    return r.fulfill({ json: { tenant: "Salón", brand: null, name: "Ana", needs_email: false } });
  });
  await page.goto("/anfitrion/acceso/enlace-de-prueba");
  const password = page.getByLabel(/^Contraseña/);
  const long = "a".repeat(80);
  await password.fill("");
  await password.focus();
  await page.keyboard.insertText(long); // como pegar: aquí sí aplica maxLength
  await expect.soft(password).toHaveValue(long, { timeout: 2_000 });
  await expect.soft(page.getByRole("alert").filter({ hasText: "demasiado larga" })).toBeVisible({ timeout: 2_000 });
  await page.getByLabel("Repite la contraseña").fill(long);
  await page.getByRole("button", { name: "Crear mi acceso" }).click();
  expect(posted).toBe(0);
});

test("A06: la cotización anterior aceptada ya no pide anticipo si el evento se confirmó con otra", async ({ page }) => {
  const { ids: [old, paid], post } = await proposals(page, salonDay(47), "Jardín Principal", 2);
  await post(`/quotations/${old}/accept`);
  const accepted = await post(`/quotations/${paid}/accept`);
  await post(`/quotations/${paid}/payments`, { kind: "DEPOSIT", amount: accepted.breakdown.payments[0].amount });
  await page.goto(`/cotizador/${old}`);
  await expect(page.getByText("La fecha ya está confirmada para este cliente con otra cotización.")).toBeVisible();
  await expect(page.getByRole("form", { name: "Registrar pago" })).toHaveCount(0);
});

test("A04: no ofrece anticipo sin aceptación y si el servidor falla deja de decir «Cargando…»", async ({ page }) => {
  const day = salonDay(48);
  const { ids: [id], name, post } = await proposals(page, day, "Salón Gran Imperial", 1);
  await post(`/quotations/${id}/hold`);
  await page.goto("/calendario");
  const month = new Intl.DateTimeFormat("es-MX", { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(`${day}T12:00:00Z`)).replace(" de ", " ");
  while (!(await page.getByText(new RegExp(`^${month}$`, "i")).isVisible())) await page.getByRole("button", { name: "Mes siguiente" }).click();
  await page.getByRole("button", { name }).click();
  const card = page.getByRole("complementary", { name: "Detalle del día" }).getByRole("article", { name: "Salón Gran Imperial" });
  await expect(card).toContainText("Anticipo requerido");
  await expect.soft(card.getByRole("link", { name: "Registrar anticipo y confirmar" })).toHaveCount(0, { timeout: 2_000 });
  await expect.soft(card.getByRole("link", { name: "Abrir la cotización" })).toBeVisible({ timeout: 2_000 });

  await page.route("**/api/v1/calendar?**", (r) => r.fulfill({ status: 500, json: {} }));
  await page.reload();
  await expect(page.getByRole("alert").filter({ hasText: /\S/ })).toBeVisible();
  await expect.soft(page.getByText("Cargando…")).toHaveCount(0, { timeout: 2_000 });
  await page.unroute("**/api/v1/calendar?**");
  await page.getByRole("button", { name: "Reintentar" }).click({ timeout: 5_000 });
  await expect(page.getByRole("table", { name: /Disponibilidad por recinto/ })).toBeVisible();
});

test("plataforma: el historial de IA habla en español y un tramo borrado se queda vacío", async ({ page }) => {
  const auth = { Authorization: `Bearer ${await loginAs(page, PLATFORM)}` };
  const headers = { Authorization: `Bearer ${await enableTotp(page, auth)}`, "X-Client-Type": "native" };
  const cloud = await page.request.put(`${API}/api/v1/platform/ai/llm/cloud`, {
    headers, data: { url: "https://llm.example/v1", model: "modelo-prueba", api_key: "k".repeat(30) },
  });
  expect(cloud.ok(), await cloud.text()).toBeTruthy();
  await loginAs(page, PLATFORM);
  await page.goto("/plataforma/ia");
  const history = page.getByRole("table").filter({ hasText: "Quién" });
  await expect(history).toBeVisible();
  await expect.soft(history).not.toContainText("CREDENTIALS", { timeout: 2_000 });
  await expect.soft(history).toContainText("Credenciales del modelo en la nube", { timeout: 2_000 });

  const tenant = await (await page.request.post(`${API}/api/v1/platform/tenants`, {
    headers,
    data: { name: `Vecinos ${uniq()}`, template: "BODAS_GALAS", admin: { email: `v${uniq()}@empresa.example`, full_name: "Gerente", password: "segura1234" } },
  })).json();
  await page.goto(`/plataforma/empresas/${tenant.id}?seccion=invitados`);
  await page.getByRole("button", { name: "+ Agregar tramo" }).click();
  const from = page.getByLabel(/^Desde \(invitados\)/).last();
  await from.fill("");
  await expect(from).toHaveValue("", { timeout: 2_000 });
});
