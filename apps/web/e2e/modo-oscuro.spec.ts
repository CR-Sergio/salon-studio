// Modo claro y oscuro (docs/IDENTIDAD_VISUAL.md, MrM 01/01/2027)
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, loginAs } from "./helpers";

const background = (page: Page) => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
const LIGHT = "rgb(245, 246, 254)";
const DARK = "rgb(12, 15, 32)";
const VELADA = "rgb(14, 13, 12)";

test("el botón cambia el modo y la elección se conserva al recargar y en otra pantalla", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.goto("/dashboard");
  expect(await background(page)).toBe(LIGHT);

  const toggle = page.getByRole("button", { name: "Modo oscuro" });
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-pressed", "true");
  expect(await background(page)).toBe(DARK);

  await page.reload();
  await expect(page.getByRole("button", { name: "Modo oscuro" })).toHaveAttribute("aria-pressed", "true");
  expect(await background(page)).toBe(DARK);
  await page.goto("/crm");
  expect(await background(page)).toBe(DARK);

  await page.getByRole("button", { name: "Modo oscuro" }).click();
  await expect(page.getByRole("button", { name: "Modo oscuro" })).toHaveAttribute("aria-pressed", "false");
  expect(await background(page)).toBe(LIGHT);
});

test.describe("con el dispositivo en modo oscuro", () => {
  test.use({ colorScheme: "dark" });

  test("el sistema abre en oscuro y la propuesta del cliente conserva su propio fondo", async ({ page }) => {
    await page.goto("/login");
    expect(await background(page)).toBe(DARK);
    await page.goto("/propuesta/prueba");
    expect(await background(page)).toBe(VELADA);
  });
});
