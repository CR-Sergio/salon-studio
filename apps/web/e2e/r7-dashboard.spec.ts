// Issue 101 · A01: el contador de "Próximos eventos" dice el total, no los 8 que caben en la lista
import { expect, test } from "@playwright/test";
import { ADMIN, loginAs } from "./helpers";

test("el Dashboard cuenta todos los eventos confirmados y avisa que solo lista los siguientes", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.route("**/api/v1/dashboard/summary*", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), upcoming_total: 12 } });
  });
  await page.goto("/dashboard");
  const section = page.getByRole("region", { name: "Próximos eventos" });
  await expect(section.getByRole("heading")).toContainText("12 confirmados");
  await expect(section).toContainText("Se muestran los siguientes");
});

test("los ingresos por anticipos caben en su tarjeta en una laptop, aunque pasen del millón", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.route("**/api/v1/dashboard/summary*", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), deposits_month: "1290984.00" } });
  });
  for (const width of [768, 1024, 1280, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/dashboard");
    const amount = page.getByRole("region", { name: "Ingresos por anticipos" }).getByText("$1,290,984");
    await expect(amount).toBeVisible();
    expect(await amount.evaluate((e) => e.scrollWidth - e.clientWidth), `a ${width} px`).toBeLessThanOrEqual(0);
  }
});
