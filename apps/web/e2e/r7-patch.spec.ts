// A08 y A09 · editar guarda solo lo que se cambió: lo que otra persona guardó mientras tanto se conserva (issue #100)
import { expect, test } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

test("editar el nombre de un insumo no regresa el precio que otra persona cambió", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const url = `${API}/api/v1/catalog/items`;
  const sku = `R7-${uniq()}`;
  const data = { category: "VAJILLA_CRISTALERIA", item_name: `Plato ${sku}`, sku, unit_price: "800", charge_unit: "POR_PIEZA" };
  const item = await (await page.request.post(url, { headers, data })).json();

  await page.goto("/catalogo");
  await page.getByRole("button", { name: `Ver detalle de ${item.item_name}` }).click();
  await page.getByRole("button", { name: "Editar insumo" }).click();
  await page.request.patch(`${url}/${item.id}`, { headers, data: { unit_price: "1200" } });
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Nombre *").fill(`Plato base ${sku}`);
  await dialog.getByRole("button", { name: "Guardar" }).click();
  await expect(dialog).toBeHidden();

  const saved = await (await page.request.get(`${url}/${item.id}`, { headers })).json();
  expect(saved).toMatchObject({ item_name: `Plato base ${sku}`, unit_price: "1200.00" });
});

test("editar la dirección de un recinto no regresa el aforo que otra persona cambió", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const url = `${API}/api/v1/locations`;
  const data = { name: `Patio ${uniq()}`, lat: 25.6866, lng: -100.3161, banquet_capacity: 200, area_m2: "210" };
  const place = await (await page.request.post(url, { headers, data })).json();

  await page.goto("/recintos");
  await page.getByRole("button", { name: `Editar ${place.name}` }).click();
  await page.request.patch(`${url}/${place.id}`, { headers, data: { banquet_capacity: 350 } });
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Dirección").fill("Calle Nueva 5");
  await dialog.getByRole("button", { name: "Guardar" }).click();
  await expect(dialog).toBeHidden();

  const saved = await (await page.request.get(`${url}/${place.id}`, { headers })).json();
  expect(saved).toMatchObject({ address: "Calle Nueva 5", banquet_capacity: 350, lat: 25.6866, lng: -100.3161 });
});
