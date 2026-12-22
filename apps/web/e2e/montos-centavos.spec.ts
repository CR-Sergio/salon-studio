// A07 y A04 muestran los montos con centavos, como A06, A08 y B04 (DECISIONES "Cálculo": redondeo a centavos)
import { expect, test } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

test("A07: la hora extra se ve con centavos", async ({ page }) => {
  const t = await loginAs(page, ADMIN);
  const headers = { Authorization: `Bearer ${t}` };
  const id = uniq();
  const name = `Hora extra centavos ${id}`;
  expect((await page.request.post(`${API}/api/v1/catalog/items`, {
    headers, data: { item_name: name, category: "LOGISTICA_PERSONAL", sku: `E2E-H${id}`, unit_price: "1250.50", charge_unit: "POR_HORA" },
  })).ok()).toBeTruthy();

  await page.goto("/reglas");
  await page.getByRole("tab", { name: "Aforo y extras" }).click();
  const row = page.getByRole("region", { name: "Horas extra" }).getByRole("listitem").filter({ hasText: name });
  await expect(row).toContainText("$1,250.50 MXN");
  await expect(row).not.toContainText("$1,251 MXN");
});

test("A04: el anticipo y el total del apartado se ven con centavos", async ({ page }) => {
  const t = await loginAs(page, ADMIN);
  const headers = { Authorization: `Bearer ${t}` };
  const id = uniq();
  const item = await (await page.request.post(`${API}/api/v1/catalog/items`, {
    headers, data: { item_name: `Copa centavos ${id}`, category: "VAJILLA_CRISTALERIA", sku: `E2E-C${id}`, unit_price: "1000.55", charge_unit: "POR_PIEZA" },
  })).json();
  const lead = await (await page.request.post(`${API}/api/v1/crm/leads`, { headers, data: { first_name: `Centavos E2E ${id}`, phone: `81 4${id}` } })).json();
  const jardin = (await (await page.request.get(`${API}/api/v1/locations`, { headers })).json()).find((l: { name: string }) => l.name === "Jardín Principal");
  const q = await (await page.request.post(`${API}/api/v1/quotations`, { headers, data: { lead_id: lead.id } })).json();
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: "2027-06-19", location_id: jardin.id } });
  expect((await page.request.post(`${API}/api/v1/quotations/${q.id}/items`, { headers, data: { catalog_item_id: item.id, quantity: "1" } })).ok()).toBeTruthy();
  expect((await page.request.post(`${API}/api/v1/quotations/${q.id}/hold`, { headers })).ok()).toBeTruthy();

  await page.goto("/calendario");
  while (!(await page.getByText(/junio 2027/i).isVisible())) await page.getByRole("button", { name: "Mes siguiente" }).click();
  await page.getByRole("button", { name: `Centavos E2E ${id}` }).click();
  const card = page.getByRole("complementary", { name: "Detalle del día" }).getByRole("article", { name: "Jardín Principal" });
  await expect(card).toContainText(/Anticipo requerido \(\d+%\)\$[\d,]+\.\d{2} MXN/);
  await expect(card).toContainText(/Sobre total de \$[\d,]+\.\d{2} MXN/);
});
