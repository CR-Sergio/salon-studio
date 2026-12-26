// Ronda 7, issue 114: vista previa con un nombre largo y buscador de ajustes (DEC 23/12/2026).
import { expect, test } from "@playwright/test";
import { API, PLATFORM, enableTotp, loginAs, uniq } from "./helpers";

test("un nombre comercial largo no esconde la vigencia y «días festivos» encuentra los ajustes", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const auth = { Authorization: `Bearer ${await loginAs(page, PLATFORM)}` };
  const headers = { Authorization: `Bearer ${await enableTotp(page, auth)}`, "X-Client-Type": "native" };
  const r = await page.request.post(`${API}/api/v1/platform/tenants`, {
    headers,
    data: { name: `R7 ${uniq()}`, template: "BODAS_GALAS", admin: { email: `r7${uniq()}@empresa.example`, full_name: "Gerente", password: "segura1234" } },
  });
  expect(r.ok(), await r.text()).toBeTruthy();
  await loginAs(page, PLATFORM); // con la verificación en dos pasos ya activa
  await page.goto(`/plataforma/empresas/${(await r.json()).id}?seccion=marca`);

  await page.getByLabel("Nombre comercial").fill("Supercalifragilísticoexpialidoso Gran Jardín Imperial");
  const preview = page.getByRole("region", { name: "Vista previa" });
  await preview.getByRole("button", { name: "Propuesta" }).click();
  await expect(preview.getByText(/^Vigente/)).toBeInViewport({ ratio: 1 });

  const search = page.getByRole("combobox", { name: "Buscar un ajuste" });
  await search.fill("días festivos");
  for (const setting of ["Recargo en día festivo", "Fechas especiales propias", "Festivos de ley que no aplican"])
    await expect(page.getByRole("option", { name: new RegExp(setting) })).toBeVisible();
});
