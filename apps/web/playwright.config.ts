import path from "node:path";
import { defineConfig } from "@playwright/test";

// Pruebas de interfaz con base propia (DEC): Playwright levanta una API de pruebas (puerto 8001) que
// recrea la base `salon_e2e` con migraciones + seed, y una web de pruebas (puerto 3001) apuntando a ella.
// Solo necesita el contenedor de PostgreSQL arriba: docker compose up -d db
const API_PORT = 8001;
const WEB_PORT = 3001;
const coreApi = path.resolve(__dirname, "../../services/core-api");
const python = path.join(coreApi, ".venv", "Scripts", process.platform === "win32" ? "python.exe" : "python");

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  use: { baseURL: `http://localhost:${WEB_PORT}`, viewport: { width: 1600, height: 1000 }, locale: "es-MX" },
  webServer: [
    {
      command: `"${python}" scripts/e2e_server.py`,
      cwd: coreApi,
      url: `http://127.0.0.1:${API_PORT}/health`,
      reuseExistingServer: false, // siempre base nueva
      timeout: 120_000,
      env: { E2E_API_PORT: String(API_PORT), CORS_ORIGINS: `http://localhost:${WEB_PORT}`, E2E_FAKE_RENDER: "1" }, // A05: pipeline falso
    },
    {
      command: `npx next dev -p ${WEB_PORT}`,
      url: `http://localhost:${WEB_PORT}/login`,
      reuseExistingServer: false,
      timeout: 180_000,
      // carpeta de build aparte para no chocar con `npm run dev` (puerto 3000)
      env: { NEXT_PUBLIC_API_URL: `http://127.0.0.1:${API_PORT}`, NEXT_DIST_DIR: ".next-e2e" },
    },
  ],
});
