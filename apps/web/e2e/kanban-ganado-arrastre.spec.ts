// A02 · un lead Ganado no sale de Ganado (DEC P-6, Operativo §2.3): su tarjeta tampoco se arrastra
import { expect, test } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

test("la tarjeta de un lead Ganado no se puede arrastrar", async ({ page }) => {
  const t = await loginAs(page, ADMIN);
  const id = uniq();
  const lead = await (
    await page.request.post(`${API}/api/v1/crm/leads`, {
      headers: { Authorization: `Bearer ${t}` },
      data: { first_name: `Arrastre E2E ${id}`, phone: `81 7${id}` },
    })
  ).json();

  await page.route("**/api/v1/crm/leads", async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const response = await route.fetch();
    const leads: { id: string; stage: string }[] = await response.json();
    await route.fulfill({
      response,
      json: leads.map((l) => (l.id === lead.id ? { ...l, stage: "WON" } : l)),
    });
  });

  await page.goto("/crm");
  const ganado = page.getByRole("region", { name: "Ganado" });
  const tarjeta = ganado.locator("article", { hasText: `Arrastre E2E ${id}` });
  await expect(tarjeta).toHaveCount(1);
  await expect(tarjeta).not.toHaveAttribute("draggable", "true");

  const otra = page
    .getByRole("region", { name: "Nuevo" })
    .locator("article")
    .first();
  await expect(otra).toHaveAttribute("draggable", "true");
});
