import { expect, test } from "@playwright/test";
import { ADMIN, loginAs } from "./helpers";

// #138: «Tu sesión venció» solo sale cuando de verdad venció
test("cerrar sesión con una consulta en camino no dice que venció", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.route("**/api/v1/crm/leads*", async (route) => {
    await new Promise((done) => setTimeout(done, 2000));
    await route.continue();
  });
  await page.goto("/crm");
  await expect(page.getByRole("button", { name: "Cerrar sesión" })).toBeVisible();
  const late = page.waitForResponse((r) => r.url().includes("/crm/leads") && r.status() === 401);
  const reloaded = page.waitForEvent("load"); // la respuesta tardía vuelve a cargar /login
  await page.getByRole("button", { name: "Cerrar sesión" }).click();
  await late;
  await reloaded;
  await expect(page.getByRole("heading", { name: "Iniciar sesión" })).toBeVisible();
  await page.waitForLoadState("networkidle");
  await expect(page.getByRole("status")).toHaveCount(0);
});

test("después de entrar en otra pestaña, salir no muestra el aviso viejo", async ({ page, context }) => {
  await loginAs(page, ADMIN);
  await context.addCookies((await context.cookies()).filter((c) => c.name === "salon_session").map((c) => ({ ...c, value: "vencida" })));
  await page.goto("/crm");
  await expect(page.getByRole("status")).toHaveText(/Tu sesión venció/);
  await loginAs(page, ADMIN); // otra pestaña del mismo navegador
  await page.goto("/crm");
  await page.getByRole("button", { name: "Cerrar sesión" }).click();
  await page.waitForURL("**/login");
  await page.waitForLoadState("networkidle");
  await expect(page.getByRole("status")).toHaveCount(0);
});

// DEC 06/11/2026: «Probar conexión» no se queda en «Probando…» si ai-pipeline no contesta
test("la prueba de conexión avisa a los 3 minutos", async ({ page }) => {
  await loginAs(page, ADMIN);
  const job = { id: "1", status: "QUEUED" };
  const overview = {
    active_provider: "LOCAL", fallback_enabled: false, preview_target_ms: 4000, metrics: [], history: [],
    llm: { provider: "LOCAL", cloud_url: null, cloud_model: null, credentials_hint: null, last_test_ok: null, last_test_detail: null },
    providers: [{ name: "LOCAL", requires_credentials: false, configured: true, credentials_hint: null, tested: false, last_test: { at: null, ok: null, detail: null } }],
  };
  const replies: [RegExp, unknown][] = [
    [/\/auth\/me$/, { id: "1", tenant_id: null, email: "d@p.example", full_name: "Dueño", role: "PLATFORM_OWNER", totp_enabled: true }],
    [/\/platform\/ai\/status$/, { providers: [] }],
    [/\/platform\/ai\/providers\/LOCAL\/test$/, job],
    [/\/platform\/ai\/jobs\/1$/, job],
    [/\/platform\/ai$/, overview],
  ];
  for (const [url, json] of replies) await page.route(url, (route) => route.fulfill({ json }));
  await page.clock.install();
  await page.goto("/plataforma/ia");
  const polled = page.waitForResponse(/\/platform\/ai\/jobs\/1$/);
  await page.getByRole("button", { name: "Probar conexión" }).click();
  await polled;
  await page.clock.fastForward("03:05");
  await expect(page.getByRole("status").filter({ hasText: "3 minutos" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Probar conexión" })).toBeEnabled();
});
