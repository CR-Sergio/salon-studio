import { expect, test } from "@playwright/test";

test("el enlace que recibe el anfitrión que ya tiene cuenta lo lleva a entrar a su panel", async ({
  page,
}) => {
  await page.goto("/anfitrion");
  await expect(page).toHaveURL(/\/login/);
  await expect(page.getByLabel("Contraseña", { exact: true })).toBeVisible();
});
