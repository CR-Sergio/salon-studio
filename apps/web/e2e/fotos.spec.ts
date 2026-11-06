// Fotos base por zona (Plan Fase 2 Sprint 5 · SRS §5 POST /locations/{id}/photos · A09)
import path from "node:path";
import { expect, test } from "@playwright/test";
import { ADMIN, loginAs } from "./helpers";

const fixture = (name: string) => path.join(__dirname, "fixtures", name);

test("el administrador sube una foto por zona y ve su profundidad y máscaras", async ({ page, request }) => {
  await loginAs(page, ADMIN);
  await page.goto("/recintos");
  const bank = page.getByRole("region", { name: "Fotos base para ambientación con IA" });
  const upload = bank.locator("form");

  await upload.getByLabel("Foto").setInputFiles(fixture("foto-chica.jpg"));
  await upload.getByRole("button", { name: "Subir foto" }).click();
  await expect(upload.getByRole("alert")).toContainText("el lado corto debe medir al menos 1024 px"); // P-30

  await upload.getByLabel("Zona").selectOption("PISTA");
  await upload.getByLabel("Nombre de la toma (opcional)").fill("Frente a escenario E2E");
  await upload.getByLabel("Foto").setInputFiles(fixture("salon-vacio.jpg"));
  await upload.getByRole("button", { name: "Subir foto" }).click();
  const card = bank.locator("article", { hasText: "Frente a escenario E2E" });
  await expect(card).toContainText("Pista y escenario");

  // Con el stack de IA arriba (docker compose: storage, redis, ai-pipeline) la foto termina READY en la GPU.
  const pipeline = await request.get("http://127.0.0.1:8002/health").catch(() => null);
  test.skip(!pipeline?.ok(), "ai-pipeline no está arriba: se probó la subida y la validación");
  await expect(card).toContainText("Lista", { timeout: 120_000 }); // la pantalla consulta sola, sin bloquearse
  await card.getByRole("tab", { name: "Profundidad" }).click();
  await expect(card.getByRole("img")).toHaveAttribute("src", /depth_preview\.png/);
  // DEC 06/11/2026: leyenda con confianza, interruptor por clase y "fondo" protegido
  await card.getByRole("tab", { name: "Máscaras" }).click();
  const legend = card.getByRole("list", { name: "Clases detectadas" });
  await expect(legend.getByRole("button").first()).toContainText(/\d+%/);
  await expect(card.getByRole("img", { name: /^Máscaras:/ })).toBeVisible();
  const first = legend.getByRole("button").first();
  await first.click();
  await expect(first).toHaveAttribute("aria-pressed", "false");

  // corrección manual del ADMIN: apaga "Piso" y vuelve a procesar
  await card.getByRole("button", { name: "Corregir clases" }).click();
  await card.getByRole("checkbox", { name: "Piso" }).uncheck();
  await card.getByRole("button", { name: "Volver a procesar" }).click();
  await expect(card).toContainText("Procesando…");
  await expect(card).toContainText("Lista", { timeout: 120_000 });
  await expect(card).toContainText("Apagadas a mano: Piso");
});
