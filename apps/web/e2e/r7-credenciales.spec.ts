// Issue #110: la pantalla dice cuándo unas claves están sin probar o un número quedó apagado (DEC 06/11/2026, P-39).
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

test("unas claves nuevas de RunPod se ven como sin probar", async ({ page }) => {
  await page.goto("/plataforma/ia");
  const card = page.getByRole("article").filter({ has: page.getByLabel("API key de RunPod") });
  await card.getByLabel("API key de RunPod").fill("rpa_llave_de_prueba_0000000000");
  await card.getByLabel("Endpoint ID").fill("abc123");
  await card.getByRole("button", { name: "Guardar credenciales" }).click();
  await expect(card.getByText("endpoint abc123")).toBeVisible();
  await expect(card.getByText("Sin probar")).toBeVisible();
});

test("si la prueba de Meta falla en un número apagado, la pantalla dice que está apagado", async ({ page }) => {
  await page.goto("/plataforma/whatsapp");
  const card = page.getByRole("article", { name: "WhatsApp de Salón Studio · Banquetería & Galas" });
  await card.getByRole("button", { name: /Conectar número de Meta|Cambiar credenciales/ }).click();
  await expect(card.getByText("deja de atender mensajes hasta que pase la prueba")).toBeVisible();
  await card.getByLabel("Phone number ID").fill("110110110110");
  await card.getByLabel("WhatsApp Business Account ID").fill("220220220220");
  await card.getByLabel("Token de acceso").fill("EAAG_TOKEN_DE_PRUEBA_0123456789");
  await card.getByLabel("App Secret").fill("secreto-de-prueba-0123456789");
  await card.getByLabel("Verify token").fill("verificacion-0123456789");
  await card.getByRole("button", { name: "Guardar credenciales" }).click();
  await expect(card.getByText("Sin probar")).toBeVisible();
  await card.getByRole("button", { name: "Probar conexión" }).click();
  await expect(card.getByText("Apagado · la prueba falló")).toBeVisible({ timeout: 60_000 });
  await expect(card.getByText("No se reciben ni se mandan mensajes por este número.")).toBeVisible();
});
