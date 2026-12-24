import fs from "node:fs";
import path from "node:path";
import { defineConfig } from "@playwright/test";
import { DOOR, SERVER_LOGS } from "./e2e/helpers";

// Pruebas de interfaz con base propia (DEC): Playwright levanta una API de pruebas (puerto 8001) que
// recrea la base `salon_e2e` con migraciones + seed, y una web de pruebas (puerto 3001) apuntando a ella.
// Solo necesita el contenedor de PostgreSQL arriba: docker compose up -d db
const API_PORT = 8001;
const WEB_PORT = 3001;
const BROKER_PORT = 8004; // whatsapp-broker de pruebas (P-38/P-39): mismo webhook firmado, LLM falso
const coreApi = path.resolve(__dirname, "../../services/core-api");
const python = path.join(coreApi, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
// Lo que escriben los tres servidores (access logs incluidos) queda en apps/web/.e2e-logs/: enlaces-firmados.spec.ts lo revisa
fs.mkdirSync(SERVER_LOGS, { recursive: true });
const log = (name: string) => `> "${path.join(SERVER_LOGS, `${name}.log`)}" 2>&1`;

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  use: {
    baseURL: `http://localhost:${WEB_PORT}`, viewport: { width: 1600, height: 1000 }, locale: "es-MX",
    // scripts/check.sh lo pone cuando la red no deja descargar el Chromium de Playwright (VM de Claude)
    launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined },
  },
  webServer: [
    {
      command: `"${python}" scripts/e2e_server.py ${log("api")}`,
      cwd: coreApi,
      url: `http://127.0.0.1:${API_PORT}/health`,
      reuseExistingServer: false, // siempre base nueva
      timeout: 120_000,
      env: {
        E2E_API_PORT: String(API_PORT), CORS_ORIGINS: `http://localhost:${WEB_PORT},${DOOR}`, E2E_FAKE_RENDER: "1", COOKIE_SECURE: "0", // A05: pipeline falso; cookie por http
        // Fase 3 · Sprint 9: simulador de WhatsApp contra el broker de pruebas; el módulo comercial se prueba encendido
        WHATSAPP_SIMULATOR: "1", WHATSAPP_BROKER_URL: `http://127.0.0.1:${BROKER_PORT}`, FEATURES_DISABLED: "",
        PYTHONIOENCODING: "utf-8", // el log en archivo va en UTF-8 (en Windows saldría en cp1252)
      },
    },
    {
      command: `"${python}" scripts/e2e_server.py ${log("broker")}`,
      cwd: path.resolve(__dirname, "../../services/whatsapp-broker"),
      url: `http://127.0.0.1:${BROKER_PORT}/health`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: { E2E_BROKER_PORT: String(BROKER_PORT), E2E_CORE_API_URL: `http://127.0.0.1:${API_PORT}`, PYTHONIOENCODING: "utf-8" },
    },
    {
      command: `npx next dev -p ${WEB_PORT} ${log("web")}`,
      url: `http://localhost:${WEB_PORT}/login`,
      reuseExistingServer: false,
      timeout: 180_000,
      // carpeta de build aparte para no chocar con `npm run dev` (puerto 3000)
      env: { CORE_API_URL: `http://127.0.0.1:${API_PORT}`, NEXT_DIST_DIR: ".next-e2e" }, // proxy /api/v1 (DEC 12/11/2026)
    },
    {
      // Fase 4: apps/mobile en su versión web; misma lógica y pantallas que en el teléfono (sprint12.spec.ts)
      command: `npx expo export --platform web --output-dir .expo/e2e ${log("door-build")} && "${python}" -m http.server ${new URL(DOOR).port} --directory .expo/e2e ${log("door")}`,
      cwd: path.resolve(__dirname, "../mobile"),
      url: DOOR,
      reuseExistingServer: false,
      timeout: 180_000,
      env: { EXPO_PUBLIC_API_URL: `http://127.0.0.1:${API_PORT}`, EXPO_NO_TELEMETRY: "1", EXPO_OFFLINE: "1" },
    },
  ],
});
