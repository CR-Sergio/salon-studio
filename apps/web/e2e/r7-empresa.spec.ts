// Ronda 7, issue 113: el aviso de un guardado rechazado nombra el renglón y lleva a él (DEC 23/12/2026).
import { expect, test, type Page } from "@playwright/test";
import { API, PLATFORM, enableTotp, loginAs, uniq } from "./helpers";

async function newCompany(page: Page) {
  const auth = { Authorization: `Bearer ${await loginAs(page, PLATFORM)}` };
  const headers = { Authorization: `Bearer ${await enableTotp(page, auth)}`, "X-Client-Type": "native" };
  const r = await page.request.post(`${API}/api/v1/platform/tenants`, {
    headers,
    data: { name: `R7 ${uniq()}`, template: "BODAS_GALAS", admin: { email: `r7${uniq()}@empresa.example`, full_name: "Gerente", password: "segura1234" } },
  });
  expect(r.ok(), await r.text()).toBeTruthy();
  return { id: (await r.json()).id as string, headers };
}

test("un guardado rechazado nombra el renglón y lleva a su campo", async ({ page }) => {
  const { id, headers } = await newCompany(page);
  const alert = page.getByRole("alert").filter({ hasText: /\S/ });
  const save = page.getByRole("button", { name: "Guardar cambios" });
  await loginAs(page, PLATFORM); // con la verificación en dos pasos ya activa
  await page.goto(`/plataforma/empresas/${id}?seccion=catalogo`);
  await page.getByRole("button", { name: "Editar conceptos" }).click();
  const last = page.locator("li[data-sku]").last();
  const name = await last.getByLabel("Concepto").inputValue();
  const sku = last.getByLabel("Clave");
  const before = await sku.inputValue();
  await sku.fill("X".repeat(80));
  await page.getByRole("button", { name: "Capturar precios" }).click();
  await save.click();
  await expect(alert).toHaveText(`Concepto «${name}», Clave: máximo 50 caracteres.`);
  await expect(page.locator("li[data-sku]", { has: page.locator(`input[value="${name}"]`) }).getByLabel("Clave")).toBeFocused();

  // otra persona agrega un concepto con la clave que la pantalla le puso al mío
  await page.getByLabel("Clave").last().fill(before);
  await page.getByRole("button", { name: "+ Agregar concepto" }).click();
  const mine = page.locator('li[data-sku="NVO-1"]');
  await mine.getByRole("textbox", { name: "Concepto" }).fill("Mi concepto");
  const other = { category: "BANQUETE", item_name: "El de otra persona", sku: "NVO-1", charge_unit: "POR_EVENTO", unit_price: "0", available_in_quoter: false };
  expect((await page.request.patch(`${API}/api/v1/platform/tenants/${id}/config`, { headers, data: { catalog: [other] } })).ok()).toBeTruthy();
  await save.click();
  await expect(alert).toHaveText("Concepto «Mi concepto»: la clave «NVO-1» ya la usa «El de otra persona». Ponle otra clave.");
  await expect(mine.getByLabel("Clave")).toBeFocused();

  await page.getByRole("button", { name: "Descartar" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Descartar" }).click();
  await page.getByRole("navigation", { name: "Secciones" }).getByRole("button", { name: /Recintos/ }).click();
  for (const place of ["Jardín", "Terraza"]) {
    await page.getByRole("button", { name: "+ Agregar recinto" }).click();
    await page.getByLabel("Nombre del recinto").last().fill(place);
  }
  await page.getByLabel("Sentados").last().fill("-5");
  await save.click();
  await expect(alert).toHaveText("Recinto «Terraza», Sentados: el mínimo es 0.");
  await expect(page.getByRole("group", { name: "Terraza" }).getByLabel("Sentados")).toBeFocused();

  await page.getByLabel("Sentados").last().fill("50");
  await page.getByRole("navigation", { name: "Secciones" }).getByRole("button", { name: /Módulos y plan/ }).click();
  await page.getByLabel("Usuarios", { exact: true }).fill("0");
  await save.click();
  await expect(alert).toHaveText("Límite de usuarios: el mínimo es 1.");
});
