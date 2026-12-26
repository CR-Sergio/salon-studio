// Issue #112 · DEC 12/11/2026 (Paso 0): cambiar la verificación en dos pasos desde el panel y salir de un paso vencido.
import { expect, test } from "@playwright/test";
import { PASSWORD, PLATFORM, enableTotp, loginAs, platformAuth, resetTotp, totpCode } from "./helpers";

test("si la verificación venció, «Volver» regresa a correo y contraseña", async ({ page }) => {
  // el primer paso se simula; el rechazo del token vencido es del core-api
  await page.route("**/api/v1/auth/login", (route) => route.fulfill({ json: { mfa_required: true, mfa_token: "vencido" } }));
  await page.goto("/login");
  await page.getByLabel("Correo electrónico").fill(PLATFORM);
  await page.getByLabel("Contraseña").fill(PASSWORD);
  await page.getByRole("button", { name: "Entrar" }).click();
  await page.getByLabel("Código de verificación").fill("000000");
  await page.getByRole("button", { name: "Verificar" }).click();
  await expect(page.getByText("La verificación venció")).toBeVisible();
  await page.getByRole("button", { name: "Volver" }).click({ timeout: 5_000 });
  await expect(page.getByLabel("Correo electrónico")).toBeVisible();
  await expect(page.getByText("La verificación venció")).toBeHidden();
});

test("el dueño cambia de teléfono desde el panel con un código de respaldo", async ({ page }) => {
  resetTotp(); // códigos nuevos: otras pruebas ya gastaron los suyos
  const token = await loginAs(page, PLATFORM);
  await enableTotp(page, { Authorization: `Bearer ${token}` });
  await loginAs(page, PLATFORM); // activar invalida la sesión anterior
  await page.goto("/plataforma");
  await page.getByRole("button", { name: "Cambiar verificación" }).click({ timeout: 5_000 });
  await page.getByLabel("Código actual o de respaldo").fill(platformAuth.backup.shift()!);
  await page.getByRole("button", { name: "Generar código QR" }).click();
  const secret = (await page.getByTestId("totp-secret").textContent()) ?? "";
  expect(secret).not.toBe(platformAuth.secret);
  await page.getByLabel("Código de 6 dígitos").fill(totpCode(secret));
  await page.getByRole("button", { name: "Activar" }).click();
  await expect(page.getByRole("list", { name: "Códigos de respaldo" }).getByRole("listitem")).toHaveCount(10);
  await page.getByRole("button", { name: "Ya los guardé, continuar" }).click();
  await expect(page.getByRole("heading", { name: "Empresas" })).toBeVisible();
  resetTotp(); // los códigos de la pantalla nueva no quedan en platformAuth
});
