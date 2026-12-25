// A04 · issue #105: una cita agendada sin recinto se ve en el calendario como "Sin recinto" (Operativo §1.1, §2.1).
import { expect, test } from "@playwright/test";
import { ADMIN, API, loginAs, salonDay, uniq } from "./helpers";

test("A04: la cita sin recinto aparece en las dos vistas y en el detalle del día", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const id = uniq();
  const lead = await (await page.request.post(`${API}/api/v1/crm/leads`, { headers, data: { first_name: `Sin Recinto ${id}`, phone: `81 2${id}` } })).json();
  const title = `Degustación ${id}`;
  const created = await page.request.post(`${API}/api/v1/crm/leads/${lead.id}/appointments`, {
    headers, data: { title, scheduled_at: `${salonDay()}T17:00:00-06:00` },
  });
  expect(created.ok(), await created.text()).toBeTruthy();

  await page.goto("/calendario");
  const row = page.getByRole("row", { name: /^Sin recinto/ });
  await row.getByRole("button", { name: "Cita 17:00" }).first().click();
  const card = page.getByRole("complementary", { name: "Detalle del día" }).getByRole("article", { name: "Sin recinto" });
  await expect(card).toContainText(`17:00 · ${title}`);
  await expect(card).not.toContainText("Disponible");
  await page.getByRole("tab", { name: "Vista mes" }).click();
  await expect(page.getByRole("grid").getByRole("button", { name: "Cita 17:00 · Sin recinto" }).first()).toBeVisible();
});
