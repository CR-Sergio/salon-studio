// Ronda 7, issue 128 · En el celular, B03 muestra estado y mesa sin deslizar la tabla (mockup B03) y el croquis de B02 se lee
// y se toca: escala mayor en pantallas angostas y letra de 12 como mínimo (IDENTIDAD_VISUAL).
import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { ADMIN, API, confirmedEvent, loginAs, salonDay } from "./helpers";

test("B03 en celular y tableta: estado y mesa a la vista bajo el nombre", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const ev = await confirmedEvent(page, headers, salonDay(77));
  const file = { name: "invitados.xlsx", mimeType: "application/octet-stream", buffer: fs.readFileSync(path.join(__dirname, "fixtures", "invitados-rsvp.xlsx")) };
  expect((await page.request.post(`${API}/api/v1/events/${ev.id}/guests/import`, { headers, multipart: { file } })).status()).toBe(201);

  await page.goto(`/eventos/${ev.id}/invitados`);
  const cell = page.getByTestId("guest-row").filter({ hasText: "Familia López" }).getByRole("cell").first();
  for (const width of [390, 820]) {
    await page.setViewportSize({ width, height: 900 });
    await cell.scrollIntoViewIfNeeded();
    await expect(cell.getByText("Pendiente"), `estado a ${width} px`).toBeInViewport({ ratio: 1 });
    await expect(cell.getByText("Mesa 8"), `mesa a ${width} px`).toBeInViewport({ ratio: 1 });
  }
  await page.setViewportSize({ width: 1600, height: 1000 });
  await expect(cell.getByText("Pendiente")).toBeHidden(); // en escritorio ya está en su columna
});

test("B02 en celular: mesas tocables y letra de 12 como mínimo", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const ev = await confirmedEvent(page, headers, salonDay(78), "Salón Gran Imperial");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/eventos/${ev.id}/croquis`);
  await page.getByRole("button", { name: "Agregar mesa: Redonda" }).click();
  const plan = page.getByTestId("b02-plano");
  await expect(plan.locator("canvas").first()).toBeVisible();
  expect(Number(await plan.getAttribute("data-px"))).toBeGreaterThanOrEqual(24);
  const sizes = await page.evaluate(() => {
    const { stages } = (window as unknown as { Konva: { stages: { find: (s: string) => { fontSize: () => number }[] }[] } }).Konva;
    return stages[0].find("Text").map((t) => t.fontSize());
  });
  expect(Math.min(...sizes)).toBeGreaterThanOrEqual(12);
});
