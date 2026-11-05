// Recintos · SRS §4 LOCATIONS (PostGIS)
import { expect, test } from "@playwright/test";
import { ADMIN, loginAs } from "./helpers";

// La API no borra recintos (no está en el plan), así que la prueba reutiliza siempre el mismo
const NAME = "Terraza E2E";

test("el administrador registra o edita un recinto con coordenadas", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.goto("/recintos");
  await expect(page.getByRole("heading", { name: "Recintos y zonas" })).toBeVisible();
  const lat = (25 + Math.random()).toFixed(4);
  const card = page.locator("article", { hasText: NAME });
  const dialog = page.getByRole("dialog");

  await page.waitForLoadState("networkidle");
  if (await card.count()) {
    await card.getByRole("button", { name: `Editar ${NAME}` }).click();
  } else {
    await page.getByRole("button", { name: "Registrar espacio" }).click();
    await dialog.getByLabel("Nombre *").fill(NAME);
  }
  await dialog.getByLabel("Latitud").fill(lat);
  await dialog.getByLabel("Longitud").fill("-100.3161");
  // DEC: aforos y medidas (Operativo §1.1, §2.4, §3.1)
  await dialog.getByLabel("Aforo de banquete (personas)").fill("180");
  await dialog.getByLabel("Aforo de cóctel (personas)").fill("250");
  await dialog.getByLabel("Superficie (m²)").fill("210");
  await dialog.getByLabel("Largo (m)").fill("15");
  await dialog.getByLabel("Ancho (m)").fill("14");
  await dialog.getByRole("button", { name: "Guardar" }).click();
  await expect(card).toContainText(`${lat}, -100.3161`);
  await expect(card).toContainText("210 m²");
  await expect(card).toContainText("15 m × 14 m");
  await expect(card).toContainText("180 banq · 250 cóctel");
  await expect(page.getByRole("combobox").first().locator("option", { hasText: NAME })).toHaveCount(1); // selector de recinto activo
});
