// Recintos · SRS §4 LOCATIONS (PostGIS) + aforos y medidas (DEC, A09)
import { expect, test } from "@playwright/test";
import { ADMIN, loginAs } from "./helpers";

test("el administrador registra y edita un recinto con coordenadas, aforos y medidas", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.goto("/recintos");
  await expect(page.getByRole("heading", { name: "Recintos y zonas" })).toBeVisible();
  const name = "Terraza Los Arcos";
  const dialog = page.getByRole("dialog");

  await page.getByRole("button", { name: "Registrar espacio" }).click();
  await dialog.getByLabel("Nombre *").fill(name);
  await dialog.getByLabel("Latitud").fill("25.6866");
  await dialog.getByLabel("Longitud").fill("-100.3161");
  await dialog.getByLabel("Aforo de banquete (personas)").fill("180");
  await dialog.getByLabel("Aforo de cóctel (personas)").fill("250");
  await dialog.getByLabel("Superficie (m²)").fill("210");
  await dialog.getByLabel("Largo (m)").fill("15");
  await dialog.getByLabel("Ancho (m)").fill("14");
  await dialog.getByRole("button", { name: "Guardar" }).click();

  const card = page.locator("article", { hasText: name });
  await expect(card).toContainText("25.6866, -100.3161");
  await expect(card).toContainText("210 m²");
  await expect(card).toContainText("15 m × 14 m");
  await expect(card).toContainText("180 banq · 250 cóctel");
  await expect(page.getByRole("combobox").first().locator("option", { hasText: name })).toHaveCount(1); // recinto activo

  await card.getByRole("button", { name: `Editar ${name}` }).click();
  await dialog.getByLabel("Aforo de banquete (personas)").fill("200");
  await dialog.getByRole("button", { name: "Guardar" }).click();
  await expect(card).toContainText("200 banq · 250 cóctel");
});
