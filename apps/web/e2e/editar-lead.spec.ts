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

test("las listas no pierden su valor si el lead se recarga o si las listas llegan tarde", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const url = `${API}/api/v1/crm/leads`;
  const [place] = await (await page.request.get(`${API}/api/v1/locations`, { headers })).json();
  const [seller] = await (await page.request.get(`${API}/api/v1/users`, { headers })).json();
  const picked = { event_type: "BODA", source: "REDES_SOCIALES", preferred_location_id: place.id, assigned_user_id: seller.id };
  const lead = await (await page.request.post(url, { headers, data: { first_name: "Listas tarde", phone: `81 6${uniq()}`, ...picked } })).json();
  for (const list of ["users", "locations"])
    await page.route(`**/api/v1/${list}`, async (route) => {
      await new Promise((done) => setTimeout(done, 1500));
      await route.continue();
    });

  await page.goto(`/crm/${lead.id}`);
  await page.getByRole("button", { name: "Editar datos" }).click();
  const form = page.getByRole("region", { name: "Expediente" });
  await expect(form.getByLabel("Responsable").getByRole("option", { name: seller.full_name })).toHaveCount(1);
  await expect(form.getByLabel("Recinto preferido").getByRole("option", { name: place.name })).toHaveCount(1);
  await expect(form.getByLabel("Responsable")).toHaveValue(seller.id);
  await expect(form.getByLabel("Recinto preferido")).toHaveValue(place.id);

  await form.getByLabel("Tipo de evento").selectOption("XV_ANOS");
  const reloaded = page.waitForResponse((r) => r.url().endsWith(`/crm/leads/${lead.id}`) && r.request().method() === "GET");
  await page.getByLabel("Etapa:").selectOption("CONTACTED"); // recarga el lead con el formulario abierto
  await reloaded;
  await expect(form.getByLabel("Tipo de evento")).toHaveValue("XV_ANOS");
  await expect(form.getByLabel("Canal de origen")).toHaveValue("REDES_SOCIALES");
  await page.getByRole("button", { name: "Guardar cambios" }).click();
  await expect(page.getByRole("button", { name: "Guardar cambios" })).toHaveCount(0);
  const saved = await (await page.request.get(`${url}/${lead.id}`, { headers })).json();
  expect(saved).toMatchObject({ ...picked, event_type: "XV_ANOS", stage: "CONTACTED" });
});

test("en el celular el detalle del catálogo se ve al tocar un insumo", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/catalogo");
  await page.getByRole("button", { name: /^Ver detalle de/ }).first().click();
  await expect(page.getByRole("complementary", { name: "Detalle del insumo" })).toBeInViewport({ ratio: 0.9 });
});
