// R7 #106: «Aplicar cambios al presupuesto» (A05) cobraba doble con doble clic o al reintentar tras un corte.
// SRS §2.4 (impacto en la cotización) · Operativo §2.2
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

/** Cotización en borrador de 100 invitados con mantel y silla ya elegidos en Ambientación. */
async function chooseTwoItems(page: Page) {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const post = async (path: string, data: object) => (await page.request.post(`${API}/api/v1${path}`, { headers, data })).json();
  const locations: { id: string }[] = await (await page.request.get(`${API}/api/v1/locations`, { headers })).json();
  const lead = await post("/crm/leads", { first_name: `Doble ${uniq()}`, phone: `81${uniq()}1`, guest_count: 100, preferred_location_id: locations[0].id });
  const q = await post("/quotations", { lead_id: lead.id });
  await page.goto(`/ambientacion?cotizacion=${q.id}`);
  const layers = page.getByRole("complementary", { name: /Capas de la zona/ });
  await layers.getByRole("button", { name: /Mantel Velvet Terracota/ }).click();
  await layers.getByRole("button", { name: /Silla Crossback/ }).click();
  await expect(layers.getByText("Decoración seleccionada:")).toBeVisible();
  const names = async () => ((await (await page.request.get(`${API}/api/v1/quotations/${q.id}`, { headers })).json()).items as { item_name: string }[])
    .map((i) => i.item_name).sort();
  return { apply: page.getByRole("button", { name: "Aplicar cambios al presupuesto" }), names };
}

const ONCE = [expect.stringContaining("Mantel Velvet"), expect.stringContaining("Silla Crossback")];
const ITEMS = "**/api/v1/quotations/*/items";

test("un doble clic con la red lenta agrega cada concepto una sola vez", async ({ page }) => {
  const { apply, names } = await chooseTwoItems(page);
  await page.route(ITEMS, async (route) => {
    await new Promise((ok) => setTimeout(ok, 800));
    await route.continue();
  });
  await apply.dblclick();
  await expect(page.getByRole("status")).toContainText("Cambios aplicados");
  await page.waitForLoadState("networkidle");
  expect(await names()).toEqual(ONCE);
});

test("al reintentar tras un corte a la mitad no vuelve a mandar lo ya guardado", async ({ page }) => {
  const { apply, names } = await chooseTwoItems(page);
  let posts = 0;
  let offline = false;
  await page.route(ITEMS, async (route) => {
    offline ||= ++posts === 2;
    await (offline ? route.abort() : route.continue());
  });
  // mientras dura el corte tampoco se puede releer la cotización
  await page.route(/\/api\/v1\/quotations\/[^/]+$/, (route) => (offline ? route.abort() : route.continue()));
  await apply.click();
  await expect(page.getByRole("status")).not.toContainText("Cambios aplicados");
  await expect(apply).toBeEnabled();
  expect(await names()).toHaveLength(1);

  offline = false;
  await apply.click();
  await expect(page.getByRole("status")).toContainText("Cambios aplicados");
  expect(await names()).toEqual(ONCE);
  expect(posts).toBe(3); // el guardado, el que se cortó y su reintento
});
