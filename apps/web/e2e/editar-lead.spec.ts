// A03 · «Editar datos» guarda solo lo que se cambió: mientras el formulario está abierto, el bot sigue capturando datos (Operativo §2.1)
import { expect, test } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

test("editar no borra lo que el bot capturó con el formulario abierto y el error se quita al guardar", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const url = `${API}/api/v1/crm/leads`;
  const lead = await (await page.request.post(url, { headers, data: { first_name: "Formulario abierto", phone: `81 6${uniq()}` } })).json();

  await page.goto(`/crm/${lead.id}`);
  await page.getByRole("button", { name: "Editar datos" }).click();
  const form = page.getByRole("region", { name: "Expediente" });
  await page.request.patch(`${url}/${lead.id}`, { headers, data: { guest_count: 90, budget: "400000", tentative_date: "2027-11-20" } });

  await form.getByLabel("Próxima acción").fill("Mandar menú");
  await form.getByLabel("Teléfono (WhatsApp) *").fill("1234567");
  await page.getByRole("button", { name: "Guardar cambios" }).click();
  const error = page.getByText("teléfono", { exact: false }).filter({ hasText: "Revisa" });
  await expect(error).toBeVisible();

  await form.getByLabel("Teléfono (WhatsApp) *").fill(lead.phone);
  await page.getByRole("button", { name: "Guardar cambios" }).click();
  await expect(page.getByRole("button", { name: "Guardar cambios" })).toHaveCount(0);
  await expect(error).toHaveCount(0);
  const saved = await (await page.request.get(`${url}/${lead.id}`, { headers })).json();
  expect(saved).toMatchObject({ guest_count: 90, budget: "400000.00", tentative_date: "2027-11-20", next_action: "Mandar menú", phone: lead.phone });
});
