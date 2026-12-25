// Issue #122 (Op §2.4, Q6): B03 dice cómo se llaman las columnas y cuál no entendió.
import path from "node:path";
import { expect, test } from "@playwright/test";
import { ADMIN, confirmedEvent, loginAs, salonDay } from "./helpers";

test("B03: muestra los nombres de columna y nombra la que no entiende", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const ev = await confirmedEvent(page, headers, salonDay(210));
  await page.goto(`/eventos/${ev.id}/invitados`);
  await expect(page.getByText("Columnas: Nombre, Teléfono, Grupo, Mesa y Pases.")).toBeVisible();
  await page.getByLabel("Importar Excel (.xlsx)").setInputFiles(path.join(__dirname, "fixtures", "invitados-r7-columnas.xlsx"));
  await expect(page.getByRole("region", { name: "Errores del archivo" })).toContainText("Mesa asignada: columna que no entiendo");
  await expect(page.getByTestId("guest-row")).toHaveCount(0);
});
