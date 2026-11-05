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
  await card.getByRole("tab", { name: "Máscaras" }).click();
  await expect(card.getByRole("img")).toHaveAttribute("src", /overlay\.jpg/);
  await expect(card).toContainText("Detectado:");
});
