// SRS §5 POST /locations/{id}/photos · una foto de 31 MB se rechaza al instante en el portal, sin subirla (#43)
import { expect, test } from "@playwright/test";
import { ADMIN, loginAs } from "./helpers";

test("una foto de más de 25 MB se rechaza en el portal sin quedarse en 'Subiendo…'", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.goto("/recintos");
  let posted = false;
  page.on("request", (r) => { if (r.method() === "POST" && r.url().includes("/photos")) posted = true; });
  const upload = page.getByRole("region", { name: "Fotos base para ambientación con IA" }).locator("form");
  await upload.getByLabel("Foto").setInputFiles({ name: "enorme.jpg", mimeType: "image/jpeg", buffer: Buffer.alloc(31 * 2 ** 20, 1) });
  await upload.getByRole("button", { name: "Subir foto" }).click();
  await expect(upload.getByRole("alert")).toHaveText("La foto pesa más de 25 MB", { timeout: 3_000 });
  expect(posted).toBe(false);
});
