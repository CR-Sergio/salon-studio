// Módulos contratables y panel del dueño de la plataforma (DEC 06/11/2026)
import { expect, test } from "@playwright/test";
import { API, HACIENDA_ADMIN, PASSWORD, PLATFORM, loginAs } from "./helpers";

test("el dueño de la plataforma entra a su panel, quita un módulo y el salón lo ve con candado", async ({ page, browser }) => {
  await page.goto("/login");
  await page.getByLabel("Correo electrónico").fill(PLATFORM);
  await page.getByLabel("Contraseña").fill(PASSWORD);
  await page.getByRole("button", { name: /Iniciar sesión|Entrar/ }).click();
  await expect(page).toHaveURL(/\/plataforma$/);
  await expect(page.getByRole("heading", { name: "Salones y planes" })).toBeVisible();

  const row = page.locator("tr", { hasText: "Hacienda Demo" });
  await expect(row).toContainText("Ambientación IA");
  await row.getByRole("button", { name: "Editar Hacienda Demo" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Ambientación IA").uncheck();
  await dialog.getByLabel("Renders al mes").fill("30");
  await dialog.getByRole("button", { name: "Guardar" }).click();
  await expect(row).not.toContainText("Ambientación IA");
  await expect(row).toContainText("0 / 30");

  // capa 2 (web): el salón ve el módulo con candado y el ADMIN no puede entrar al panel de la plataforma
  const salon = await browser.newPage();
  const t = await loginAs(salon, HACIENDA_ADMIN);
  await salon.request.post(`${API}/api/v1/locations`, { data: { name: "Jardín Hacienda" }, headers: { Authorization: `Bearer ${t}` } });
  await salon.goto("/recintos");
  await expect(salon.getByTitle("Disponible en tu plan")).toContainText("Ambientación IA");
  await expect(salon.getByRole("region", { name: "Fotos base para ambientación con IA" })).toContainText("Disponible en tu plan");
  await salon.goto("/plataforma");
  await expect(salon).toHaveURL(/\/dashboard$/);
});

test("Procesamiento IA: no se activa la nube sin prueba y la llave nunca se muestra completa", async ({ page }) => {
  await loginAs(page, PLATFORM);
  await page.goto("/plataforma/ia");
  const cloud = page.locator("article", { hasText: "Nube (RunPod Serverless)" });
  await expect(cloud.getByRole("button", { name: "Activar" })).toBeDisabled();
  const key = "rpa_E2E_LLAVE_COMPLETA_0123456789";
  await cloud.getByLabel("API key de RunPod").fill(key);
  await cloud.getByLabel("Endpoint ID").fill("e2eendpoint");
  await cloud.getByRole("button", { name: "Guardar credenciales" }).click();
  await expect(cloud).toContainText("llave rpa…6789 · endpoint e2eendpoint");
  await expect(page.locator("body")).not.toContainText(key);
  await expect(cloud.getByRole("button", { name: "Activar" })).toBeDisabled();
  await expect(page.getByRole("row", { name: /CREDENTIALS:CLOUD_RUNPOD/ })).toBeVisible(); // historial
});
