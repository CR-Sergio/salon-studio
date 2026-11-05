// A06 · Cotizador (SRS §4 QUOTATIONS · Operativo §2.2 · DEC P-11, P-13). Usa COT-0001 del seed (conceptos de A06).
import { expect, test } from "@playwright/test";
import { ADMIN, loginAs } from "./helpers";

test("cotización: reglas automáticas, cupón, conceptos del catálogo y aforo", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.goto("/cotizador");
  await page.getByRole("link", { name: "COT-0001" }).click();
  await expect(page.getByRole("heading", { name: "Cotización COT-0001" })).toBeVisible();
  const total = page.getByTestId("quotation-total");
  const rules = page.getByRole("region", { name: "Reglas aplicadas" });

  // $428,500 − volumen 8% sobre banquete y bebidas ($15,840, P-21) + IVA 16% = $478,685.60
  await expect(total).toHaveText("$478,685.60 MXN");
  await expect(rules).toContainText("−8% sobre $198,000.00 MXN = −$15,840.00 MXN");

  // cupón 10% ($42,850) > volumen ($15,840): gana el cupón (P-13) → (428,500 − 42,850) × 1.16 = $447,354.00
  await rules.getByLabel("Código de cupón").fill("boda-otono26");
  await rules.getByRole("button", { name: "Aplicar" }).click();
  await expect(total).toHaveText("$447,354.00 MXN");
  await expect(rules).toContainText("Cupón BODA-OTONO26");
  await rules.getByRole("button", { name: "Quitar cupón" }).click();
  await expect(total).toHaveText("$478,685.60 MXN");

  // cupón inexistente: mensaje claro
  await rules.getByLabel("Código de cupón").fill("NOEXISTE");
  await rules.getByRole("button", { name: "Aplicar" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Cupón no válido" })).toBeVisible();

  // agregar concepto del catálogo (hora extra, POR_HORA): cantidad sugerida 1
  const desglose = page.getByRole("region", { name: "Desglose de conceptos" });
  await desglose.getByRole("button", { name: "Agregar concepto del catálogo" }).click();
  await desglose.getByLabel("Insumo del catálogo").selectOption({ label: "Hora extra de salón (planta de luz y staff) · $12,500.00 MXN h" });
  await expect(desglose.getByRole("spinbutton", { name: "Cantidad (h)" })).toHaveValue("1");
  await desglose.getByRole("button", { name: "Agregar", exact: true }).click();
  await expect(desglose).toContainText("$441,000.00 MXN"); // 428,500 + 12,500

  // cambiar la cantidad y quitarlo
  const qty = desglose.getByLabel("Cantidad de Hora extra de salón (planta de luz y staff)");
  await qty.fill("3");
  await qty.blur();
  await expect(desglose).toContainText("$466,000.00 MXN");
  await desglose.getByRole("button", { name: "Quitar Hora extra de salón (planta de luz y staff)" }).click();
  await expect(desglose).toContainText("$428,500.00 MXN");

  // con 140 invitados no alcanza el tramo de volumen (150+)
  const guests = page.getByRole("region", { name: "Datos de la cotización" }).getByLabel("Invitados");
  await guests.fill("140");
  await guests.blur();
  await expect(rules).toContainText("No alcanza ningún tramo");
  await guests.fill("220");
  await guests.blur();
  await expect(total).toHaveText("$478,685.60 MXN");

  // esquema de pagos 30/40/30 (Operativo §3.1)
  await expect(page.getByRole("region", { name: "Esquema de pagos" })).toContainText("Anticipo (30%)$143,605.68 MXN");
});

test("desde la ficha del lead se crea una cotización nueva", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.goto("/crm");
  await page.getByRole("link", { name: "Camila Herrera & Andrés Mora" }).click();
  const linked = page.getByRole("region", { name: "Cotizaciones vinculadas" });
  await expect(linked.getByRole("link", { name: "COT-0001" })).toBeVisible();
  await linked.getByRole("button", { name: "+ Nueva cotización" }).click();
  await expect(page.getByRole("heading", { name: /^Cotización COT-\d{4}$/ })).toBeVisible();
  await expect(page.getByTestId("quotation-total")).toHaveText("$0.00 MXN");
  await expect(page.getByRole("region", { name: "Datos de la cotización" }).getByLabel("Invitados")).toHaveValue("220"); // copia los datos del lead
});
