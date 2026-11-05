import type { APIRequestContext, Page } from "@playwright/test";

// API de pruebas que levanta playwright.config.ts (base salon_e2e)
export const API = "http://127.0.0.1:8001";
// Usuarios del seed (la base E2E se siembra en cada corrida) (services/core-api/app/seed.py)
export const ADMIN = "mariana@salon-studio.example";
export const SALES = "carlos@salon-studio.example";
const DEV_PASSWORD = "salon2026";

export async function token(request: APIRequestContext, email: string) {
  const r = await request.post(`${API}/api/v1/auth/login`, { data: { email, password: DEV_PASSWORD } });
  return (await r.json()).access_token as string;
}

/** Inicia sesión dejando el token donde lo guarda la web (lib/api.ts). */
export async function loginAs(page: Page, email: string) {
  const t = await token(page.request, email);
  await page.addInitScript((value) => localStorage.setItem("salon.token", value), t);
  return t;
}

export const uniq = () => Date.now().toString().slice(-7);
export const HACIENDA_ADMIN = "admin@hacienda-demo.example"; // tenant 2 del seed
export const PLATFORM = "plataforma@salon-studio.example"; // PLATFORM_OWNER (DEC 06/11/2026)
export const PASSWORD = DEV_PASSWORD;
