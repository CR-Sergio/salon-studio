// Detalles de pantallas: centavos (#59), lead Ganado (#60), horas de apartado (#61), módulo apagado (#88) y foco, marca y avisos (#89)
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

type Json = Record<string, unknown>;

/** Cambia lo que contesta una ruta de la API, sobre la respuesta real. */
async function edit(page: Page, url: string, change: (json: never) => unknown) {
  await page.route(url, async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const response = await route.fetch();
    await route.fulfill({ response, json: change((await response.json()) as never) });
  });
}

// una petición interceptada que sigue en vuelo al terminar la prueba tumbaba a la siguiente
test.afterEach(({ page }) => page.unrouteAll({ behavior: "ignoreErrors" }));

test("la lista de cotizaciones y las alertas de pago llevan centavos", async ({ page }) => {
  await loginAs(page, ADMIN);
  await edit(page, "**/api/v1/quotations", (rows: Json[]) => rows.map((q, i) => (i ? q : { ...q, total: "478685.60" })));
  await page.goto("/cotizador");
  await expect(page.getByRole("table")).toContainText("$478,685.60 MXN");
  await edit(page, "**/api/v1/dashboard**", (d: Json) => ({
    ...d, payment_alerts: [{ quotation_id: "x", installment: 1, event_title: "Boda Centavos", amount_due: "178621.44", overdue: true, due_date: "2026-12-20" }],
  }));
  await page.goto("/dashboard");
  await expect(page.getByRole("region", { name: "Pagos vencidos o próximos" })).toContainText("$178,621.44 MXN");
});

test("un lead Ganado no ofrece cambiar de etapa, y soltar una tarjeta en Ganado explica por qué no entra", async ({ page }) => {
  const t = await loginAs(page, ADMIN);
  const id = uniq();
  const lead = await (await page.request.post(`${API}/api/v1/crm/leads`, {
    headers: { Authorization: `Bearer ${t}` }, data: { first_name: `Etapa E2E ${id}`, phone: `81 6${id}` },
  })).json();

  await page.goto("/crm");
  const card = page.locator("article", { hasText: `Etapa E2E ${id}` });
  await card.dragTo(page.getByRole("region", { name: "Ganado" }));
  await expect(page.getByRole("status").filter({ hasText: "al registrar su anticipo" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Nuevo" }).locator("article", { hasText: `Etapa E2E ${id}` })).toHaveCount(1);

  await edit(page, `**/api/v1/crm/leads/${lead.id}`, (l: Json) => ({ ...l, stage: "WON" }));
  await page.goto(`/crm/${lead.id}`);
  await expect(page.getByLabel("Etapa:")).toBeDisabled();
});

test("la leyenda del calendario dice las horas de apartado de las reglas", async ({ page }) => {
  await loginAs(page, ADMIN);
  await edit(page, "**/api/v1/calendar?**", (c: Json) => ({ ...c, hold_hours: 24 }));
  await page.goto("/calendario");
  await expect(page.getByText("con límite 24 h")).toBeVisible();
});

test("la pantalla de un módulo apagado dice por qué no abre", async ({ page }) => {
  await loginAs(page, ADMIN);
  let contracted = true;
  await edit(page, "**/api/v1/auth/me", (me: { tenant: { modules: string[]; contracted_modules: string[] } }) => {
    const off = (list: string[]) => list.filter((m) => m !== "AMBIENTACION_IA");
    return { ...me, tenant: { ...me.tenant, modules: off(me.tenant.modules), contracted_modules: contracted ? me.tenant.contracted_modules : off(me.tenant.contracted_modules) } };
  });
  await page.goto("/ambientacion");
  await expect(page.getByRole("heading", { name: "Ambientación IA" })).toBeVisible();
  await expect(page.getByText("todavía está en desarrollo")).toBeVisible();
  contracted = false;
  await page.reload();
  await expect(page.getByText("no está incluida en tu plan")).toBeVisible();
});

test("el menú del teléfono toma el foco, se cierra con Escape y lo devuelve", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await loginAs(page, ADMIN);
  await page.goto("/dashboard");
  const button = page.getByRole("button", { name: "Abrir menú" });
  await button.click();
  const menu = page.locator("#menu");
  await expect(menu.locator(":focus")).toHaveCount(1);
  for (let i = 0; i < 25; i++) {
    await page.keyboard.press("Tab");
    expect(await page.evaluate(() => !document.activeElement?.closest("header, main"))).toBe(true); // lo de atrás no recibe el foco
  }
  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();
  await expect(button).toBeFocused();
});

test("un portal abierto toma la marca nueva al volver a él", async ({ page }) => {
  await loginAs(page, ADMIN);
  let name = "";
  await edit(page, "**/api/v1/auth/me", (me: { tenant: { brand: Json } }) => (name ? { ...me, tenant: { ...me.tenant, brand: { ...me.tenant.brand, name } } } : me));
  await page.goto("/dashboard");
  await expect(page.locator("#menu")).toBeVisible();
  name = "Marca Nueva E2E";
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.locator("#menu")).toContainText("Marca Nueva E2E");
});

test("el cambio de sesión se avisa una sola vez", async ({ page }) => {
  await loginAs(page, ADMIN);
  let other = false, asked = 0;
  await edit(page, "**/api/v1/auth/me", (me: Json) => { asked += other ? 1 : 0; return other ? { ...me, id: "00000000-0000-0000-0000-000000000000" } : me; });
  await page.goto("/dashboard");
  await expect(page.locator("#menu")).toBeVisible();
  await page.evaluate(() => { // como si hubiera cambios sin guardar y la persona se quedara
    window.addEventListener("beforeunload", (e) => e.preventDefault());
  });
  let dialogs = 0;
  page.on("dialog", (d) => { dialogs += 1; void d.dismiss(); });
  await page.locator("#menu a").first().focus();
  await page.mouse.click(5, 400); // el navegador solo pregunta si hubo interacción
  other = true;
  for (let i = 0; i < 3; i++) {
    await page.evaluate(() => { document.dispatchEvent(new Event("visibilitychange")); window.dispatchEvent(new Event("focus")); });
    await page.waitForTimeout(400);
  }
  expect(asked).toBeGreaterThan(1);
  expect(dialogs).toBe(1);
});

test("un error de un campo sin nombre propio no muestra el nombre técnico", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.route("**/api/v1/quotations", (route) => route.fulfill({ status: 422, json: { detail: [{ loc: ["body", "max_uses_internal"], msg: "x" }] } }));
  await page.goto("/cotizador");
  await expect(page.getByText("Revisa los datos")).toBeVisible();
  await expect(page.getByText("max_uses_internal")).toHaveCount(0);
});
