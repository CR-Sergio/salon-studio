// Centro de configuración por empresa (DEC 23/12/2026): el PLATFORM_OWNER personaliza el programa de cada cliente.
import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { PLATFORM, enableTotp, loginAs, platformAuth, uniq } from "./helpers";

test.describe.configure({ mode: "serial" });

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
  const python = path.resolve(__dirname, "../../../services/core-api/.venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
  execFileSync(python, ["-c", `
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
