import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, API, confirmedEvent, loginAs, salonDay } from "./helpers";

// #126 · Operativo §3.3: si cambian los pases de quien ya tiene su pase, B03 y B01 ofrecen reenviarlo
const MENU = [{ code: "RES", name: "Filete de res", button: "Res" }];
const PHONE = "81 5550 1001";

async function passesSent(page: Page, headers: Record<string, string>): Promise<number> {
  const r = await page.request.get(`${API}/api/v1/whatsapp/simulator/messages?phone=${encodeURIComponent(PHONE)}`, { headers });
  const { messages } = (await r.json()) as { messages: { direction: string; body: unknown }[] };
  return new Set(JSON.stringify(messages.filter((m) => m.direction === "OUT")).match(/https?:[^"]+passes[^"]+/g) ?? []).size;
}

test("cambiar los pases después del pase avisa en B03 y en B01, y reenviar quita el aviso", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  await page.goto("/simulador-whatsapp");
  await expect(page.getByRole("heading", { name: "Simulador de WhatsApp" })).toBeVisible();
  const ev = await confirmedEvent(page, headers, salonDay(186), "Salón Gran Imperial");
  const base = `${API}/api/v1/events/${ev.id}`;
  await page.request.put(`${base}/details`, { headers, data: { host_names: "Camila y Andrés", menu_options: MENU } });
  const file = { name: "invitados.xlsx", mimeType: "application/octet-stream", buffer: fs.readFileSync(path.join(__dirname, "fixtures/invitados-rsvp.xlsx")) };
  expect((await page.request.post(`${base}/guests/import`, { headers, multipart: { file } })).status()).toBe(201);
  const rows = (await (await page.request.get(`${base}/guests`, { headers })).json()) as { id: string; first_name: string; party_size: number }[];
  const lopez = rows.find((r) => r.first_name === "Familia López")!;
  const before = await passesSent(page, headers);
  expect((await page.request.post(`${base}/guests/${lopez.id}/rsvp`, { headers, data: { action: "CONFIRM", dish: "RES" } })).ok()).toBeTruthy();
  await expect.poll(() => passesSent(page, headers)).toBeGreaterThan(before);

  await page.goto(`/eventos/${ev.id}/invitados`);
  await page.getByRole("button", { name: "Editar a Familia López" }).click();
  await page.getByLabel("Pases", { exact: true }).fill("2");
  await page.getByRole("button", { name: "Guardar cambios" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Familia López ahora tiene 2 pases, pero su pase dice otra cantidad." })).toBeVisible();

  await page.goto(`/eventos/${ev.id}`);
  const row = page.getByTestId("b01-mesa-anterior");
  await expect(row).toContainText(`su pase dice ${lopez.party_size} pases, ahora son 2`);
  await expect(row).not.toContainText("mesa");
  await row.getByRole("button", { name: "Reenviar pase a Familia López" }).click();
  await expect(row).toHaveCount(0);
});
