import type { APIRequestContext, Page } from "@playwright/test";

export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
// Usuarios del seed de desarrollo (services/core-api/app/seed.py)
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
