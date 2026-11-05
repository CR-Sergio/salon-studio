import { defineConfig } from "@playwright/test";

// Pruebas de interfaz (PLAN_FASE1 · Sprint 2). Requieren el core-api con datos demo:
//   docker compose up -d  &&  docker compose exec core-api python -m app.seed
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  use: { baseURL: "http://localhost:3000", viewport: { width: 1600, height: 1000 }, locale: "es-MX" },
  webServer: { command: "npm run dev", url: "http://localhost:3000/login", reuseExistingServer: true, timeout: 120_000 },
});
