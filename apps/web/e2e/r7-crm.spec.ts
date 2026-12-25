// A02 · Kanban: buscar sin importar espacios ni acentos, y "Mover a:" con teclado solo mueve al confirmar (issue #135)
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

async function newLead(page: Page, first_name: string, phone: string) {
  const t = await loginAs(page, ADMIN);
  const r = await page.request.post(`${API}/api/v1/crm/leads`, {
    headers: { Authorization: `Bearer ${t}` },
    data: { first_name, phone },
  });
  expect(r.ok(), await r.text()).toBeTruthy();
}

test("el buscador encuentra el teléfono con espacios y el nombre sin acento", async ({ page }) => {
  const id = uniq();
  const phone = `81 5${id.slice(0, 3)} ${id.slice(3)}`;
  const name = `Lucía Pérez ${id}`;
  await newLead(page, name, phone);
  await page.goto("/crm");
  const card = page.locator("article", { hasText: name });
  await expect(card).toHaveCount(1);

  for (const term of [phone, `lucia perez ${id}`]) {
    await page.getByLabel("Buscar prospecto").fill(term);
    await expect(card, term).toHaveCount(1);
    await expect(page.locator("article"), term).toHaveCount(1);
  }
});

test("con teclado, recorrer las etapas no mueve el lead hasta confirmar y el foco sigue en la tarjeta", async ({ page }) => {
  const id = uniq();
  const name = `Teclado ${id}`;
  await newLead(page, name, `81 4${id}`);
  const moves: string[] = [];
  page.on("request", (r) => {
    if (r.method() === "PATCH") moves.push(r.postData() ?? "");
  });
  await page.goto("/crm");
  const column = (stage: string) => page.getByRole("region", { name: stage }).locator("article", { hasText: name });
  const stageSelect = page.getByLabel(`Mover ${name} a otra etapa`);

  await stageSelect.focus();
  for (let i = 0; i < 5; i++) await page.keyboard.press("ArrowDown");
  await expect(stageSelect).toHaveValue("LOST");
  await expect(column("Nuevo")).toHaveCount(1);
  expect(moves).toEqual([]);

  await page.keyboard.press("Enter");
  await expect(column("Perdido")).toHaveCount(1);
  await expect(stageSelect).toBeFocused();
  expect(moves).toEqual(['{"stage":"LOST"}']);

  await stageSelect.selectOption("CONTACTED");
  await page.getByRole("button", { name: `Mover ${name}`, exact: true }).click();
  await expect(column("Contactado")).toHaveCount(1);
  await expect(stageSelect).toBeFocused();
});
