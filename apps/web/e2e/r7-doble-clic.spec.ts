// Issues #134 y #107 · Operativo §2.1, §2.2 · mismo patrón que #67: dos clics mientras la petición va en camino crean una sola cosa.
import { expect, test, type Locator, type Page } from "@playwright/test";
import { ADMIN, API, loginAs, salonDay, uniq } from "./helpers";

/** Doble clic con el servidor lento; regresa cuántos POST salieron hacia `path`. */
async function doubleClick(page: Page, path: RegExp, button: Locator) {
  let posts = 0;
  await page.route(path, async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    posts++;
    await new Promise((ok) => setTimeout(ok, 800));
    await route.fallback();
  });
  const answered = page.waitForResponse((r) => r.request().method() === "POST" && path.test(r.url()));
  await button.dblclick();
  await answered;
  await page.unroute(path);
  return posts;
}

async function newLead(page: Page) {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const name = `Doble ${uniq()}`;
  const post = async (path: string, data: object) => {
    const r = await page.request.post(`${API}/api/v1${path}`, { headers, data });
    expect(r.ok(), `${path}: ${await r.text()}`).toBeTruthy();
    return r.json();
  };
  const lead = await post("/crm/leads", { first_name: name, phone: `81 3${uniq()}` });
  return { id: lead.id as string, name, post };
}

const QUOTATIONS = /\/api\/v1\/quotations$/;

test("ficha y cotizador: el doble clic crea una cita y una cotización", async ({ page }) => {
  const lead = await newLead(page);
  await page.goto(`/crm/${lead.id}`);
  const citas = page.getByRole("region", { name: "Citas y degustaciones" });
  await citas.getByRole("button", { name: "+ Agendar" }).click();
  await citas.getByLabel("Título").fill("Degustación");
  await citas.getByLabel("Fecha y hora").fill(`${salonDay(20)}T17:00`);
  expect.soft(await doubleClick(page, /\/appointments$/, citas.getByRole("button", { name: "Agendar cita" })), "citas").toBe(1);

  expect.soft(await doubleClick(page, QUOTATIONS, page.getByRole("button", { name: "+ Nueva cotización" })), "cotizaciones desde la ficha").toBe(1);
  await page.waitForURL(/\/cotizador\/.+/);

  await page.goto("/cotizador");
  await page.getByLabel("Nueva cotización para").selectOption(lead.id);
  expect.soft(await doubleClick(page, QUOTATIONS, page.getByRole("button", { name: "Crear" })), "cotizaciones desde Crear").toBe(1);
});

test("cupón y «Cotizar» del calendario: el doble clic crea uno solo, sin aviso de error", async ({ page }) => {
  const lead = await newLead(page);
  await page.goto("/reglas");
  await page.getByRole("tab", { name: "Descuentos y cupones" }).click();
  const cupones = page.getByRole("region", { name: "Cupones" });
  const code = `DOBLE${uniq()}`;
  await cupones.getByLabel("Código *").fill(code);
  await cupones.getByLabel("Descuento (%) *").fill("5");
  expect.soft(await doubleClick(page, /\/api\/v1\/coupons$/, cupones.getByRole("button", { name: "+ Crear cupón" })), "cupones").toBe(1);
  await expect(cupones.getByText(code)).toBeVisible();
  await expect.soft(page.getByText("Ya existe un cupón con ese código")).toHaveCount(0);

  // apartado sin cotización, como el de sprint9.spec.ts
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const jardin = (await (await page.request.get(`${API}/api/v1/locations`, { headers })).json()).find((l: { name: string }) => l.name === "Jardín Principal");
  const q = await lead.post("/quotations", { lead_id: lead.id });
  const day = salonDay(45);
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: day, location_id: jardin.id } });
  await lead.post(`/quotations/${q.id}/hold`, {});
  // el apartado sigue en su fecha y la cotización se va a otra: el calendario lo muestra «Sin cotización todavía»
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: salonDay(400) } });
  await page.goto("/calendario");
  const month = new Intl.DateTimeFormat("es-MX", { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(day)).replace(" de ", " ");
  while (!(await page.getByText(new RegExp(month, "i")).isVisible())) await page.getByRole("button", { name: "Mes siguiente" }).click();
  const chip = page.getByRole("button", { name: lead.name });
  await chip.first().click();
  const cotizar = page.getByRole("complementary", { name: "Detalle del día" }).getByRole("button", { name: "Cotizar" });
  expect.soft(await doubleClick(page, QUOTATIONS, cotizar), "cotizaciones desde el calendario").toBe(1);
});
