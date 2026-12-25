import { expect, test } from "@playwright/test";
import { ADMIN, API, confirmedEvent, loginAs, salonDay, uniq } from "./helpers";

// Issue 99: lo que se confirma en A10 es lo que se guarda (Operativo §2.6, §3.1 · P-42)
test("Cancelar: si entra un pago con el diálogo abierto, muestra el reembolso nuevo y pide confirmar otra vez", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const ev = await confirmedEvent(page, headers, salonDay(60));
  await page.goto(`/eventos/${ev.id}/cierre`);
  await page.getByRole("button", { name: "Cancelar evento" }).click();
  const dialog = page.getByRole("dialog", { name: "Cancelar evento" });
  await expect(dialog.getByTestId("p42-reembolso")).toHaveText("$11,310.00 MXN");
  await dialog.getByLabel("Motivo de la cancelación").fill("Cambio de ciudad");
  const paid = await page.request.post(`${API}/api/v1/quotations/${ev.quotation}/payments`, { headers, data: { kind: "FINAL", amount: "1000" } });
  expect(paid.ok(), await paid.text()).toBeTruthy();

  await dialog.getByRole("button", { name: "Cancelar evento" }).click();
  await expect(dialog.getByRole("alert")).toContainText("cambió");
  await expect(dialog.getByTestId("p42-reembolso")).toHaveText("$11,810.00 MXN");
  await dialog.getByRole("button", { name: "Cancelar evento" }).click();
  await expect(page.getByTestId("a10-estado")).toHaveText("Cancelado");
});

test("Cerrar: si cambia un precio antes de confirmar, muestra el total nuevo y pide confirmar otra vez", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const place = `Terraza ${uniq()}`; // los recintos del seed quedan libres hoy para sprint11b
  expect((await page.request.post(`${API}/api/v1/locations`, { headers, data: { name: place, banquet_capacity: 120 } })).status()).toBe(201);
  const ev = await confirmedEvent(page, headers, salonDay(), place);
  const created = await page.request.post(`${API}/api/v1/catalog/items`, {
    headers, data: { category: "BEBIDAS", item_name: "Hora extra r7", sku: `R7-${Date.now()}`, charge_unit: "POR_HORA", unit_price: "1000" },
  });
  const item = await created.json();
  await page.goto(`/eventos/${ev.id}/cierre`);
  await page.getByLabel("Asistentes reales").fill("100");
  await page.getByLabel("Agregar consumo del catálogo").selectOption({ label: "Hora extra r7 · $1,000.00 MXN / h" });
  await expect(page.getByTestId("a10-total")).toHaveText("$1,160.00 MXN");
  expect((await page.request.patch(`${API}/api/v1/catalog/items/${item.id}`, { headers, data: { unit_price: "9000" } })).ok()).toBeTruthy();

  const close = page.getByRole("button", { name: "Cerrar evento" });
  const confirm = page.getByRole("alertdialog", { name: "Cerrar evento" }).getByRole("button", { name: "Cerrar evento" });
  await close.click();
  await confirm.click();
  await expect(page.getByRole("alert").filter({ hasText: "cambió" })).toBeVisible();
  await expect(page.getByTestId("a10-total")).toHaveText("$10,440.00 MXN");
  await close.click();
  await confirm.click();
  await expect(page.getByTestId("a10-estado")).toHaveText("Cerrado");
});
