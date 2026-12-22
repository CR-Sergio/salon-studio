// A08 · Catálogo: el precio unitario se ve exacto, con centavos (Operativo §2.2; el cotizador ya los muestra)
import { expect, test } from "@playwright/test";
import { ADMIN, loginAs, uniq } from "./helpers";

test("el catálogo muestra el precio unitario con centavos", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.goto("/catalogo");

  const sku = `E2E-${uniq()}`;
  const dialog = page.getByRole("dialog");
  await page.getByRole("button", { name: "Nuevo insumo" }).click();
  await dialog.getByLabel("Nombre *").fill(`Copa precio ${sku}`);
  await dialog.getByLabel("Categoría *").selectOption("VAJILLA_CRISTALERIA");
  await dialog.getByLabel("SKU *").fill(sku);
  await dialog.getByLabel("Precio unitario (MXN) *").fill("38.50");
  await dialog.getByLabel("Unidad de cobro *").selectOption("POR_PIEZA");
  await dialog.getByRole("button", { name: "Guardar" }).click();

  await expect(page.getByText("$38.50 MXN").first()).toBeVisible();
  await expect(page.getByText("$39 MXN")).toHaveCount(0);
});
