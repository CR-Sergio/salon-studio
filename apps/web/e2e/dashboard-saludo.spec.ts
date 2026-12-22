// A01 · Dashboard: el saludo sale de la hora del salón, no de la del navegador (CLAUDE.md: fechas y horas en la zona del salón; #30)
import { expect, test } from "@playwright/test";
import { ADMIN, loginAs } from "./helpers";

test.use({ timezoneId: "UTC" });

test("a las 10:05 en el salón el saludo es de la mañana aunque el navegador esté en UTC", async ({ page }) => {
  await page.clock.setFixedTime(new Date("2026-12-21T16:05:00Z")); // 10:05 en México, 16:05 en UTC
  await loginAs(page, ADMIN);
  await page.goto("/dashboard");

  await expect(page.getByRole("heading", { name: "Buenos días, Mariana." })).toBeVisible();
});
