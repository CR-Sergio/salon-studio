// Centro de configuración por empresa (DEC 23/12/2026): el PLATFORM_OWNER personaliza el programa de cada cliente.
import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { API, PLATFORM, enableTotp, loginAs, platformAuth, uniq } from "./helpers";

test.describe.configure({ mode: "serial" });

const CORE_API = path.resolve(__dirname, "../../../services/core-api");
const PYTHON = path.join(CORE_API, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const NAME = `Quinta E2E ${uniq()}`;
const ADMIN_EMAIL = `gerencia${uniq()}@quinta-e2e.example`;
let companyPath = "";
let activatedHere = false;

// plataforma.spec.ts activa el TOTP del dueño desde la pantalla y corre después de este archivo: si lo activamos aquí, se quita
test.beforeAll(async ({ browser }) => {
  if (platformAuth.backup.length) return;
  const page = await browser.newPage();
  const token = await loginAs(page, PLATFORM);
  await enableTotp(page, { Authorization: `Bearer ${token}` });
  activatedHere = true;
  await page.close();
});

test.afterAll(() => {
  if (!activatedHere) return;
  execFileSync(PYTHON, ["-c", `
import sys, sqlalchemy as sa
with sa.create_engine("postgresql+psycopg://salon:salon@127.0.0.1:5433/salon_e2e").begin() as c:
    c.execute(sa.text("UPDATE users SET totp_enabled = false, totp_secret_enc = NULL, totp_backup_hashes = '[]', totp_last_step = NULL WHERE email = :e"), {"e": sys.argv[1]})
`, PLATFORM]);
  platformAuth.backup = [];
});

const section = (page: Page, name: string) => page.getByRole("navigation", { name: "Secciones" }).getByRole("button", { name: new RegExp(name) }).click();
const save = (page: Page) => page.getByRole("button", { name: "Guardar cambios" });
const missing = (page: Page) => page.getByRole("region", { name: "Falta para entregar" });

async function openCompany(page: Page) {
  await loginAs(page, PLATFORM);
  await page.goto(companyPath);
  await expect(page.getByRole("heading", { level: 1, name: NAME })).toBeVisible();
}

test("crea una empresa desde una plantilla y configura lo principal", async ({ page }) => {
  await loginAs(page, PLATFORM);
  await page.goto("/plataforma");
  await page.getByRole("button", { name: "Nueva empresa" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Nombre de la empresa").fill(NAME);
  await dialog.getByRole("radio", { name: /Jardín o hacienda/ }).check();
  await dialog.getByLabel("Nombre completo").fill("Laura Méndez");
  await dialog.getByLabel("Correo para entrar").fill(ADMIN_EMAIL);
  await dialog.getByLabel(/Contraseña inicial/).fill("olivos2026");
  await dialog.getByRole("button", { name: "Crear y configurar" }).click();
  await expect(page).toHaveURL(/\/plataforma\/empresas\//);
  companyPath = new URL(page.url()).pathname;

  await missing(page).getByRole("button", { name: /teléfono o el correo/ }).click();
  await expect(page.getByLabel("Teléfono de contacto")).toBeFocused();
  await page.getByLabel("Teléfono de contacto").fill("55 4821 7730");
  await section(page, "Módulos y plan");
  await expect(page.getByText("Con los valores de la plantilla.")).toBeVisible();
  await section(page, "Recintos");
  await page.getByRole("button", { name: "+ Agregar recinto" }).click();
  await page.getByLabel("Nombre del recinto").fill("Jardín Principal");
  await page.getByLabel("Sentados").fill("350");
  await save(page).click();
  await expect(page.getByText("Cambios guardados")).toBeVisible();

  // ya guardado, un solo «Atrás» sale de la empresa
  await page.goBack();
  await expect(page).toHaveURL(/\/plataforma$/);
  await page.getByRole("link", { name: `Configurar ${NAME}` }).click();

  await section(page, "Pagos y plazos");
  await page.getByRole("button", { name: "Están bien así" }).click();
  await expect(page.getByText(/Reglas revisadas/)).toBeVisible();
  await expect(missing(page)).not.toContainText(/teléfono|recinto|Reglas/);

  await page.reload();
  await section(page, "Recintos");
  await expect(page.getByLabel("Nombre del recinto")).toHaveValue("Jardín Principal");
});

test("el buscador lleva al ajuste con el teclado", async ({ page }) => {
  await openCompany(page);
  const search = page.getByRole("combobox", { name: "Buscar un ajuste" });
  await search.fill("anticipo");
  await expect(page.getByRole("option", { name: /Anticipo/ }).first()).toHaveAttribute("aria-selected", "true");
  await expect(search).toHaveAttribute("aria-activedescendant", "search-0");
  await search.press("Enter");
  await expect(page.getByRole("spinbutton", { name: "Anticipo", exact: true })).toBeFocused();
});

test("pega precios desde Excel: actualiza lo que ya existe y señala lo que no entiende", async ({ page }) => {
  await openCompany(page);
  await section(page, "Catálogo y precios");
  const prices = page.getByRole("spinbutton", { name: /^Precio de/ });
  const before = await prices.count();
  const existing = (await prices.first().getAttribute("aria-label"))!.replace("Precio de ", "");
  await page.getByRole("button", { name: "Pegar lista de Excel" }).click();
  await page.getByLabel(/Pega aquí las columnas/).fill(`Nombre\tPrecio\n${existing}\t$1,250.50\nFuente de chocolate\t900\nSin precio claro\tabc`);
  await expect(page.getByRole("list", { name: "Vista previa de la lista" })).toContainText("Renglón 4: No se entiende el precio «abc»");
  await page.getByRole("button", { name: "Agregar 2 renglones al borrador" }).click();
  await expect(prices).toHaveCount(before + 1);
  await save(page).click();
  await expect(page.getByText("Cambios guardados")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("spinbutton", { name: `Precio de ${existing}` })).toHaveValue("1250.5");
  await expect(page.getByRole("spinbutton", { name: "Precio de Fuente de chocolate" })).toHaveValue("900");
});

test("avisa de los cambios sin guardar antes de perderlos", async ({ page }) => {
  await openCompany(page);
  const website = page.getByLabel("Sitio web");
  await website.fill("quinta-e2e.example");
  await expect(page.getByText("1 cambio sin guardar")).toBeVisible();
  await page.getByRole("button", { name: "Ver cuáles" }).click();
  await expect(page.getByRole("list", { name: "Cambios sin guardar" })).toHaveText("Sitio web");

  const warning = page.getByRole("alertdialog", { name: "Hay cambios sin guardar" });
  const ways = [
    () => page.getByRole("link", { name: "Todas las empresas" }).click(),
    () => page.getByRole("button", { name: "Salir", exact: true }).click(),
    () => page.goBack(),
  ];
  for (const leave of ways) {
    await leave();
    await warning.getByRole("button", { name: "Cancelar" }).click();
    await expect(website).toHaveValue("quinta-e2e.example");
  }
  expect(await page.evaluate(() => !window.dispatchEvent(new Event("beforeunload", { cancelable: true })))).toBe(true);

  // «Atrás» dos veces seguidas: la pregunta sigue abierta y no se sale
  await page.goBack();
  await expect(warning).toBeVisible();
  await page.evaluate(() => window.history.back());
  await page.waitForTimeout(500);
  await expect(page).toHaveURL(new RegExp(companyPath));
  await warning.getByRole("button", { name: "Cancelar" }).click();
  await expect(website).toHaveValue("quinta-e2e.example");

  await page.getByRole("button", { name: "Descartar" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Descartar" }).click();
  await expect(website).toHaveValue("");
});

test("un error del servidor conserva lo escrito y lleva a su sección", async ({ page }) => {
  await openCompany(page);
  await section(page, "Usuarios");
  await page.getByRole("button", { name: "+ Agregar usuario" }).click();
  const row = page.getByRole("group", { name: "Usuario nuevo" });
  await row.getByLabel("Contraseña inicial").fill("olivos2026");
  await row.getByLabel("Correo").fill(ADMIN_EMAIL);
  await row.getByLabel("Nombre completo").fill("Repetido");
  await section(page, "Datos de la empresa");
  let saves = 0;
  page.on("request", (r) => { if (r.method() === "PATCH") saves++; });
  await save(page).dblclick();

  await expect(page.getByRole("alert").filter({ hasText: "Ya existe un usuario con ese correo" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "Usuarios" })).toBeVisible();
  await expect(page.getByRole("group", { name: "Repetido" }).getByLabel("Correo")).toHaveValue(ADMIN_EMAIL);
  expect(saves).toBe(1);
});

test("lo que otra persona cambió mientras tanto no se pisa, y 33.3 + 33.4 + 33.3 sí suma 100", async ({ page, browser }) => {
  await openCompany(page);
  await section(page, "Pagos y plazos");
  // el gerente de la empresa cambia sus reglas con esta pantalla ya abierta
  const salon = await (await browser.newContext()).newPage();
  const signIn = await salon.request.post("/api/v1/auth/login", { data: { email: ADMIN_EMAIL, password: "olivos2026" }, headers: { "X-Client-Type": "native" } });
  const headers = { Authorization: `Bearer ${(await signIn.json()).access_token}` };
  const rules = async () => (await salon.request.get(`${API}/api/v1/business-rules`, { headers })).json();
  const { updated_at: _, ...now } = await rules();
  expect((await salon.request.put(`${API}/api/v1/business-rules`, { headers, data: { ...now, tax_percentage: "8", extra_guest_price: "1500" } })).ok()).toBeTruthy();

  await page.getByRole("spinbutton", { name: "Anticipo", exact: true }).fill("33.3");
  await page.getByRole("spinbutton", { name: "Segundo pago", exact: true }).fill("33.4");
  await expect(page.getByText("Suman 100 %")).toBeVisible();
  await save(page).click();
  await expect(page.getByText("Cambios guardados")).toBeVisible();
  expect(await rules()).toMatchObject({ deposit_percentage: "33.30", tax_percentage: "8.00", extra_guest_price: "1500.00" });

  // los dos cambian lo mismo: no se pisa y se dice qué pasó
  const { updated_at: __, ...later } = await rules();
  expect((await salon.request.put(`${API}/api/v1/business-rules`, { headers, data: { ...later, deposit_percentage: "50", second_payment_percentage: "20", final_payment_percentage: "30" } })).ok()).toBeTruthy();
  await page.getByRole("spinbutton", { name: "Segundo pago", exact: true }).fill("50");
  await save(page).click();
  await expect(page.getByRole("alert").filter({ hasText: "Otra persona cambió las reglas" })).toContainText("Segundo pago");
  await expect(page.getByRole("spinbutton", { name: "Anticipo", exact: true })).toHaveValue("50");
  expect(await rules()).toMatchObject({ second_payment_percentage: "20.00" });

  // y al revés: el salón tiene /reglas abierta mientras la plataforma cambia lo mismo
  await salon.goto("/reglas");
  const days = salon.getByLabel(/Días de validez/);
  await days.fill("9");
  await page.getByRole("spinbutton", { name: "Vigencia de la cotización" }).fill("21");
  await save(page).click();
  await expect(page.getByText("Cambios guardados")).toBeVisible();
  await salon.getByRole("button", { name: "Guardar cambios" }).click();
  await expect(salon.getByRole("alert").filter({ hasText: "Otra persona cambió" })).toBeVisible();
  await expect(days).toHaveValue("21");
});

test("corregir el precio de un concepto oculto no lo mete al cotizador", async ({ page }) => {
  await openCompany(page);
  await section(page, "Catálogo y precios");
  const row = page.locator("li[data-sku]").filter({ hasText: "Se cotiza" }).first();
  const sku = await row.getAttribute("data-sku");
  await page.getByRole("button", { name: "Editar conceptos" }).click();
  await page.locator(`li[data-sku="${sku}"]`).getByRole("checkbox", { name: "Cotizar" }).uncheck();
  await page.getByRole("button", { name: "Capturar precios" }).click();
  const same = page.locator(`li[data-sku="${sku}"]`);
  await same.getByRole("spinbutton").fill("");
  await expect(same).toContainText("Sin precio");
  await same.getByRole("spinbutton").pressSequentially("90");
  await expect(same).toContainText("Oculto");
  // y uno que sí se cotiza no se oculta al corregirlo
  await page.getByRole("button", { name: "Editar conceptos" }).click();
  await page.locator(`li[data-sku="${sku}"]`).getByRole("checkbox", { name: "Cotizar" }).check();
  await page.getByRole("button", { name: "Capturar precios" }).click();
  await same.getByRole("spinbutton").fill("");
  await same.getByRole("spinbutton").pressSequentially("95");
  await expect(same).toContainText("Se cotiza");
});

test("el panel del dueño no parte textos ni se desborda, de celular a escritorio", async ({ page }) => {
  await openCompany(page);
  for (const path of ["/plataforma", companyPath, "/plataforma/ia", "/plataforma/whatsapp"]) {
    await page.goto(path);
    await expect(page.locator("h1").first()).toBeVisible();
    await expect(page.getByText(/^Cargando/)).toHaveCount(0);
    for (const width of [390, 768, 1024, 1230, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      const problems = await page.evaluate(() => {
        const out: string[] = [];
        const scrolls = (e: Element) => {
          for (let a = e.parentElement; a; a = a.parentElement) if (/auto|scroll/.test(getComputedStyle(a).overflowX)) return true;
          return false;
        };
        for (const e of document.querySelectorAll("body *"))
          if (!e.children.length && e.checkVisibility() && !e.closest(".sr-only, nextjs-portal") && e.getBoundingClientRect().right > innerWidth + 1 && !scrolls(e))
            out.push(`se sale: ${(e.textContent || e.tagName).slice(0, 40)}`);
        for (const e of document.querySelectorAll("header a, header button"))
          if (e.checkVisibility() && e.getBoundingClientRect().height > 44) out.push(`en varias líneas: ${e.textContent}`);
        return out;
      });
      expect.soft(problems, `${path} a ${width} px`).toEqual([]);
    }
  }
  await page.setViewportSize({ width: 390, height: 900 });
  await page.goto("/plataforma");
  await page.getByRole("button", { name: "Nueva empresa" }).click();
  const box = (await page.getByRole("dialog").boundingBox())!;
  expect(box.x).toBeGreaterThanOrEqual(12);
  expect(box.x + box.width).toBeLessThanOrEqual(378);
});

test("la marca y los nombres propios llegan al portal y a la propuesta de esa empresa, y a ninguna otra", async ({ page, browser }) => {
  await openCompany(page);
  await section(page, "Marca");
  await page.getByLabel("Nombre comercial").fill("Los Olivos");
  await page.getByRole("textbox", { name: "Color principal", exact: true }).fill("#0A7D5A");
  await section(page, "CRM");
  await page.getByLabel("Nombre del tipo XV_ANOS").fill("Quinceañera");
  await save(page).click();
  await expect(page.getByText("Cambios guardados")).toBeVisible();

  const portal = await (await browser.newContext()).newPage();
  const signIn = await portal.request.post("/api/v1/auth/login", { data: { email: ADMIN_EMAIL, password: "olivos2026" }, headers: { "X-Client-Type": "native" } });
  const headers = { Authorization: `Bearer ${(await signIn.json()).access_token}` };
  await portal.goto("/crm");
  await expect(portal.getByRole("complementary").getByText("Los Olivos")).toBeVisible();
  const gold = (p: Page) => p.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--c-gold").trim());
  expect(await gold(portal)).toBe("9 116 83"); // #0A7D5A un poco más oscuro, para leerse sobre el gris del portal
  // el título de la pestaña es el de la empresa también después de navegar; un doble espacio en él no congela la página
  await portal.route("**/api/v1/auth/me", async (route) => {
    const r = await route.fetch();
    const me = await r.json();
    me.tenant.brand.name = "Los  Olivos";
    await route.fulfill({ response: r, json: me });
  });
  await portal.goto("/dashboard");
  await portal.getByRole("link", { name: /CRM de Leads/ }).click();
  await expect(portal).toHaveURL(/crm/);
  await expect(portal).toHaveTitle("Los Olivos");
  await portal.unroute("**/api/v1/auth/me");
  await portal.reload();
  await portal.getByRole("button", { name: "Nuevo lead" }).first().click();
  await expect(portal.getByRole("dialog").getByRole("option", { name: "Quinceañera" })).toHaveCount(1);

  const post = async (url: string, data?: object) => {
    const r = await portal.request.post(`${API}/api/v1${url}`, { headers, data });
    expect(r.ok(), await r.text()).toBeTruthy();
    return r.json();
  };
  const get = async (url: string) => (await portal.request.get(`${API}/api/v1${url}`, { headers })).json();
  const date = new Date(Date.now() + 200 * 86_400_000).toISOString().slice(0, 10);
  const [place] = await get("/locations");
  const lead = await post("/crm/leads", { first_name: "Regina Soto", phone: "5512345670", event_type: "XV_ANOS", guest_count: 100, tentative_date: date, preferred_location_id: place.id });
  const item = (await get("/catalog/items")).find((i: { item_name: string }) => i.item_name === "Fuente de chocolate");
  const quote = await post("/quotations", { lead_id: lead.id });
  await post(`/quotations/${quote.id}/items`, { catalog_item_id: item.id, quantity: "1" });
  await post(`/quotations/${quote.id}/send`);
  // el enlace firmado sale por WhatsApp y esta empresa no lo tiene conectado: lo firma el mismo código del servidor
  const link = execFileSync(PYTHON, ["-c", "import sys, uuid\nfrom app.proposals import public_url\nprint(public_url(uuid.UUID(sys.argv[1])))", quote.id], 
    { cwd: CORE_API, encoding: "utf8", env: { ...process.env, JWT_SECRET: "clave-solo-para-pruebas-e2e-0123456789" } });
  const client = await (await browser.newContext()).newPage();
  await client.goto(new URL(link.trim()).pathname);
  await expect(client.locator("main > header")).toContainText("Los Olivos");
  await expect(client.getByText(/^Quinceañera: celebración/)).toBeVisible();
  expect(await gold(client)).toBe("9 116 83");

  await loginAs(portal, "mariana@salon-studio.example");
  await portal.goto("/dashboard");
  await expect(portal.getByRole("complementary").first()).not.toContainText("Los Olivos");
  expect(await gold(portal)).toBe("123 88 17");
});
