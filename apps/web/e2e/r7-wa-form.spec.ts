// Issue #111: el panel de la plataforma dice qué dato de Meta está mal y no muestra textos de programador (DEC P-39).
import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { PLATFORM, enableTotp, loginAs, platformAuth } from "./helpers";

const CORE_API = path.resolve(__dirname, "../../../services/core-api");
const PYTHON = path.join(CORE_API, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
let activatedHere = false;

test.beforeEach(async ({ page }) => {
  const token = await loginAs(page, PLATFORM);
  if (platformAuth.backup.length || activatedHere) return;
  await enableTotp(page, { Authorization: `Bearer ${token}` });
  activatedHere = true;
  await loginAs(page, PLATFORM);
});

// plataforma.spec.ts activa el TOTP desde la pantalla: si lo activamos aquí, se quita
test.afterAll(() => {
  if (!activatedHere) return;
  execFileSync(PYTHON, ["-c", `
import sys, sqlalchemy as sa
with sa.create_engine("postgresql+psycopg://salon:salon@127.0.0.1:5433/salon_e2e").begin() as c:
    c.execute(sa.text("UPDATE users SET totp_enabled = false, totp_secret_enc = NULL, totp_backup_hashes = '[]', totp_last_step = NULL WHERE email = :e"), {"e": sys.argv[1]})
`, PLATFORM]);
  platformAuth.backup = [];
});

test("el formulario de Meta dice qué pide cada dato y cuál está mal", async ({ page }) => {
  await page.goto("/plataforma/whatsapp");
  await expect.soft(page.getByRole("main")).not.toContainText("docs/");
  const card = page.getByRole("article", { name: "WhatsApp de Salón Studio · Banquetería & Galas" });
  await card.getByRole("button", { name: /Conectar número de Meta|Cambiar credenciales/ }).click();
  const verify = card.getByLabel("Verify token");
  await expect.soft(verify).toHaveAccessibleDescription(/16 caracteres o más/);
  await expect.soft(card.getByLabel("Phone number ID")).toHaveAccessibleDescription(/Solo números/);
  await card.getByLabel("Phone number ID").fill(" 110110110110 "); // pegado con espacios: el servidor los quita
  await card.getByLabel("WhatsApp Business Account ID").fill("220220220220");
  await card.getByLabel("Token de acceso").fill("EAAG_TOKEN_DE_PRUEBA_0123456789");
  await card.getByLabel("App Secret").fill("secreto-de-prueba-0123456789");
  await verify.fill("miverify2026");
  await card.getByRole("button", { name: "Guardar credenciales" }).click();
  expect.soft(await verify.evaluate((i: HTMLInputElement) => i.validity.tooShort)).toBe(true);
  expect.soft(await card.getByLabel("Phone number ID").evaluate((i: HTMLInputElement) => i.validity.valid)).toBe(true);
  // Con espacios de relleno el navegador lo deja pasar y lo rechaza el servidor: también debe decir cuál es
  await verify.fill("miverify2026        ");
  await card.getByRole("button", { name: "Guardar credenciales" }).click();
  await expect(card.getByRole("alert")).toHaveText("Revisa el campo: Verify token");
});

test("los tiempos de la IA nombran en español la muestra de textura", async ({ page }) => {
  await page.route("**/api/v1/platform/ai", async (route) => {
    const response = await route.fetch();
    const metrics = [{ provider: "LOCAL", kind: "EMBED_ITEM", count: 1, avg_ms: 900, p50_ms: 900, p95_ms: 900 }];
    await route.fulfill({ response, json: { ...(await response.json()), metrics } });
  });
  await page.goto("/plataforma/ia");
  await expect(page.getByRole("cell", { name: "Muestra de textura del catálogo" })).toBeVisible();
});
