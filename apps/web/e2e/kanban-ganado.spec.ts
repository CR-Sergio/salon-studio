// A02 · un lead Ganado no sale de Ganado (DEC P-6, Operativo §2.3): su tarjeta no ofrece mover de etapa
import { expect, test } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

test("la tarjeta de un lead Ganado no ofrece mover a otra etapa", async ({ page }) => {
  const t = await loginAs(page, ADMIN);
  const id = uniq();
  const lead = await (
    await page.request.post(`${API}/api/v1/crm/leads`, {
      headers: { Authorization: `Bearer ${t}` },
      data: { first_name: `Ganado E2E ${id}`, phone: `81 6${id}` },
    })
  ).json();

  await page.route("**/api/v1/crm/leads", async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const response = await route.fetch();
    const leads: { id: string; stage: string }[] = await response.json();
    await route.fulfill({ response, json: leads.map((l) => (l.id === lead.id ? { ...l, stage: "WON" } : l)) });
  });

  await page.goto("/crm");
  const ganado = page.getByRole("region", { name: "Ganado" });
  await expect(ganado).toContainText(`Ganado E2E ${id}`);
  await expect(ganado.getByLabel(`Mover Ganado E2E ${id} a otra etapa`)).toHaveCount(0);

  const nuevo = page.getByRole("region", { name: "Nuevo" });
  await expect(page.getByLabel(/^Mover .* a otra etapa$/).first()).toBeAttached();
  await expect(nuevo.getByLabel(/^Mover .* a otra etapa$/).first()).toBeAttached();
});
