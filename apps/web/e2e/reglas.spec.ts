// A07 · Reglas de negocio (SRS §4 BUSINESS_RULES · Operativo §3.1 · DEC P-9) y permisos (Operativo §1.1)
import { expect, test } from "@playwright/test";
import { ADMIN, loginAs, SALES } from "./helpers";

test("el administrador cambia reglas, ve validaciones y crea un cupón", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.goto("/reglas");
  await expect(page.getByRole("heading", { name: "Reglas de negocio" })).toBeVisible();
  await expect(page.getByText("Suma total: 100% de la cotización")).toBeVisible();

  // pagos que no suman 100%: la API lo rechaza con un mensaje claro
  const pagos = page.getByRole("region", { name: "Esquema de pagos" });
  await pagos.getByLabel("Porcentaje").first().fill("20");
  await expect(page.getByText("Suma total: 90% de la cotización")).toBeVisible();
  await page.getByRole("button", { name: "Guardar cambios" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "deben sumar 100%" })).toBeVisible();
  await page.getByRole("button", { name: "Descartar" }).click();
  await expect(page.getByText("Tienes cambios sin guardar")).toHaveCount(0);

  // vigencia de 7 a 15 días: se guarda y persiste
  await page.getByRole("region", { name: "Vigencia de cotización" }).getByLabel("Días de validez").fill("15");
  await page.getByRole("button", { name: "Guardar cambios" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Reglas guardadas" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("region", { name: "Vigencia de cotización" }).getByLabel("Días de validez")).toHaveValue("15");

  // cancelación con los tramos del Operativo §3.1
  await page.getByRole("tab", { name: "Cancelación" }).click();
  await expect(page.getByLabel("Reembolso (%) (tramo 1)")).toHaveValue("80");

  // cupón nuevo
  await page.getByRole("tab", { name: "Descuentos y cupones" }).click();
  const cupones = page.getByRole("region", { name: "Cupones" });
  await cupones.getByLabel("Código *").fill("PRIMAVERA27");
  await cupones.getByLabel("Descuento (%) *").fill("7");
  await cupones.getByRole("button", { name: "+ Crear cupón" }).click();
  await expect(cupones).toContainText("PRIMAVERA27");
  await expect(cupones).toContainText("7% OFF");

  // horas extra viven en el catálogo (POR_HORA)
  await page.getByRole("tab", { name: "Aforo y extras" }).click();
  await expect(page.getByRole("region", { name: "Horas extra" })).toContainText("Hora extra de barra libre");
});

test("el ejecutivo de ventas ve las reglas pero no las edita", async ({ page }) => {
  await loginAs(page, SALES);
  await page.goto("/reglas");
  await expect(page.getByText("Solo el administrador las cambia.")).toBeVisible();
  await expect(page.getByRole("region", { name: "Vigencia de cotización" }).getByLabel("Días de validez")).toBeDisabled();
});
