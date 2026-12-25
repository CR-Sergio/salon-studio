import { expect, test } from "@playwright/test";

// #127 · P-43: el anfitrión vuelve a tocar el enlace de WhatsApp cuando ya creó su cuenta
test("la pantalla de un enlace que ya no sirve deja entrar con la cuenta", async ({
  page,
}) => {
  await page.goto("/anfitrion/acceso/enlace-ya-usado");
  await expect(page.getByRole("main").getByRole("alert")).toHaveText(
    "El enlace ya se usó o venció. Pide uno nuevo a tu asesor.",
  );
  await page.getByRole("link", { name: "Ya tengo mi cuenta: entrar" }).click();
  await expect(page).toHaveURL(/\/login/);
});
