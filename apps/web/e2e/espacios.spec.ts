// IDENTIDAD_VISUAL.md: nada se parte, se encima ni se sale de la pantalla, de celular a escritorio
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, loginAs } from "./helpers";

const WIDTHS = [390, 768, 1024, 1230, 1440];
const SCREENS = ["/dashboard", "/crm", "/cotizador", "/calendario", "/catalogo", "/recintos", "/reglas", "/ambientacion", "/simulador-whatsapp", "/eventos"];

async function open(page: Page, path: string) {
  await page.goto(path);
  await expect(page.locator("h1").first()).toBeVisible();
  // sin la fuente, cada ícono se pinta como texto y todo mide distinto
  await page.evaluate(() => document.fonts.load('24px "Material Symbols Outlined"', "add"));
  await expect(page.getByText(/^Cargando/)).toHaveCount(0);
}

test("barra superior: cada control en una línea y sin tocar al de junto", async ({ page }) => {
  await loginAs(page, ADMIN);
  await open(page, "/dashboard");
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 });
    const problems = await page.getByRole("banner").evaluate((bar) => {
      const box = bar.getBoundingClientRect();
      const out: string[] = [];
      const controls = [...bar.querySelectorAll("button, input, label")].filter((e) => e.checkVisibility()).map((e) => ({ name: e.getAttribute("aria-label") ?? e.textContent, r: e.getBoundingClientRect() }));
      for (const [i, { name, r }] of controls.entries()) {
        if (r.top < box.top || r.bottom > box.bottom || r.left < box.left || r.right > box.right) out.push(`${name} se sale de la barra`);
        const next = controls[i + 1];
        if (next && next.r.left - r.right < 8) out.push(`${name} pegado a ${next.name}`);
      }
      for (const text of bar.querySelectorAll("button, p")) {
        const range = document.createRange();
        range.selectNodeContents(text);
        const lineHeight = parseFloat(getComputedStyle(text).lineHeight);
        if (text.checkVisibility() && range.getBoundingClientRect().height > lineHeight * 1.8) out.push(`${text.textContent} en varias líneas`);
      }
      return out;
    });
    expect(problems, `a ${width} px`).toEqual([]);
  }
});

test("ninguna pantalla se desborda a lo ancho", async ({ page }) => {
  test.setTimeout(180_000);
  await loginAs(page, ADMIN);
  const firstId = async (path: string) => (await (await page.request.get(`/api/v1${path}`)).json())[0].id as string;
  const event = await firstId("/events");
  const details = [`/crm/${await firstId("/crm/leads")}`, `/cotizador/${await firstId("/quotations")}`, `/eventos/${event}`, `/eventos/${event}/invitados`, `/eventos/${event}/croquis`];
  for (const path of [...SCREENS, ...details]) {
    await open(page, path);
    for (const width of WIDTHS) {
      await page.setViewportSize({ width, height: 900 });
      const outside = await page.evaluate(() => {
        // tablas, tablero y pestañas se desplazan por su cuenta; el contenedor de la pantalla (el que trae el título) no cuenta
        const scrolls = (e: Element) => {
          for (let a = e.parentElement; a; a = a.parentElement) {
            if (/auto|scroll/.test(getComputedStyle(a).overflowX) && !a.querySelector("h1")) return true;
          }
          return false;
        };
        return [...document.querySelectorAll("body *")]
          .filter((e) => e.children.length === 0 && e.checkVisibility() && !e.closest(".sr-only, nextjs-portal") && e.getBoundingClientRect().right > innerWidth + 1 && !scrolls(e))
          .map((e) => (e.textContent || e.tagName).slice(0, 40));
      });
      expect(outside, `${path} a ${width} px`).toEqual([]);
    }
  }
});

test("los íconos respetan el tamaño que pide cada pantalla", async ({ page }) => {
  await page.route("https://fonts.googleapis.com/**", (r) => r.fulfill({ contentType: "text/css", body: ".material-symbols-outlined{font-size:24px}" }));
  await loginAs(page, ADMIN);
  await page.goto("/dashboard");
  const icon = page.getByRole("banner").getByRole("button", { name: "Nuevo lead" }).locator(".material-symbols-outlined");
  await expect(icon).toHaveCSS("font-size", "16px");
});

test("abrir y cerrar el detalle de un día del calendario no rompe la pantalla", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await loginAs(page, ADMIN);
  await page.goto("/calendario");
  await expect(page.getByRole("table", { name: /Disponibilidad por recinto/ })).toBeVisible();
  await page.getByRole("button", { name: "Hoy" }).click();
  await expect(page.getByRole("complementary", { name: "Detalle del día" })).toBeInViewport();
  await page.getByRole("button", { name: "Cerrar detalle" }).click();
  await expect(page.getByRole("complementary", { name: "Detalle del día" })).toHaveCount(0);
  expect(errors).toEqual([]);
});
