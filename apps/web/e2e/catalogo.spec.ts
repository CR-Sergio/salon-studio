// A08 · Catálogo (SRS §4 DECORATION_CATALOG, DEC P-7/P-8, permisos Operativo §1.1)
import { expect, test } from "@playwright/test";
import { ADMIN, loginAs, SALES, uniq } from "./helpers";

test("el administrador da de alta, edita, desactiva y archiva un insumo", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.goto("/catalogo");
  await expect(page.getByRole("heading", { name: "Catálogo de decoración" })).toBeVisible();

  const sku = `E2E-${uniq()}`;
  const name = `Copa labrada ${sku}`;
  const dialog = page.getByRole("dialog");
  const fill = async (n: string, s: string, price: string) => {
    await dialog.getByLabel("Nombre *").fill(n);
    await dialog.getByLabel("Categoría *").selectOption("VAJILLA_CRISTALERIA");
    await dialog.getByLabel("SKU *").fill(s);
    await dialog.getByLabel("Precio unitario (MXN) *").fill(price);
    await dialog.getByLabel("Unidad de cobro *").selectOption("POR_PIEZA");
    await dialog.getByRole("button", { name: "Guardar" }).click();
  };

  await page.getByRole("button", { name: "Nuevo insumo" }).click();
  await fill(name, sku, "38.50");

  // queda seleccionado en el panel de detalle
  const detail = page.getByRole("complementary", { name: "Detalle del insumo" });
  await expect(detail.getByRole("heading", { name })).toBeVisible();
  await expect(detail).toContainText("$39 MXN"); // 38.50 redondeado en pantalla

  // SKU repetido: 409 con mensaje claro
  await page.getByRole("button", { name: "Nuevo insumo" }).click();
  await fill("Duplicado", sku, "1");
  await expect(dialog.getByRole("alert")).toHaveText("Ya existe un insumo con ese SKU");
  await dialog.getByRole("button", { name: "Cancelar" }).click();

  // desactivar en cotizador desde la tarjeta
  const toggle = page.getByRole("switch", { name: `Disponible en cotizador: ${name}` });
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-checked", "false");
  await expect(detail).toContainText("No disponible en cotizador");

  // editar precio
  await detail.getByRole("button", { name: "Editar insumo" }).click();
  await dialog.getByLabel("Precio unitario (MXN) *").fill("45");
  await dialog.getByRole("button", { name: "Guardar" }).click();
  await expect(detail).toContainText("$45 MXN");

  // filtro por categoría y vista tabla
  await page.getByRole("button", { name: /^Vajilla y cristalería/ }).click();
  await page.getByRole("button", { name: "Tabla" }).click();
  await expect(page.getByRole("row", { name: new RegExp(sku) })).toBeVisible();

  // archivar (DEC: borrar = archivar)
  await detail.getByRole("button", { name: "Editar insumo" }).click();
  await dialog.getByRole("button", { name: "Archivar" }).click();
  await page.getByRole("alertdialog", { name: "Archivar insumo" }).getByRole("button", { name: "Archivar" }).click();
  await expect(page.getByText(name)).toHaveCount(0);
});

test("el ejecutivo de ventas consulta el catálogo pero no lo edita", async ({ page }) => {
  await loginAs(page, SALES);
  await page.goto("/catalogo");
  await expect(page.getByRole("heading", { name: "Catálogo de decoración" })).toBeVisible();
  await expect(page.getByText("Silla Crossback roble envejecido").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Nuevo insumo" })).toHaveCount(0);
  await expect(page.getByRole("switch").first()).toBeDisabled();
});
