// Fase 3 · Sprint 9 (PLAN_FASE3 §10): A04 Calendario y simulador de WhatsApp contra el broker real de pruebas
// (mismo webhook firmado, cola y RAG; solo el LLM y los embeddings son falsos con E2E_FAKE_LLM).
import path from "node:path";
import { expect, test } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

const SHOTS = path.resolve(__dirname, "../../../docs/capturas/sprint9");

test("A04: el apartado de 48 h aparece por recinto, muestra el anticipo y se libera la fecha", async ({ page }) => {
  const t = await loginAs(page, ADMIN);
  const headers = { Authorization: `Bearer ${t}` };
  const id = uniq();
  const lead = await (await page.request.post(`${API}/api/v1/crm/leads`, {
    headers, data: { first_name: `Sofía E2E ${id}`, last_name: "Vivanco", phone: `81 6${id}`, event_type: "BODA", guest_count: 350 },
  })).json();
  const salon = (await (await page.request.get(`${API}/api/v1/locations`, { headers })).json()).find((l: { name: string }) => l.name === "Salón Gran Imperial");
  const q = await (await page.request.post(`${API}/api/v1/quotations`, { headers, data: { lead_id: lead.id } })).json();
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: "2027-02-20", location_id: salon.id, guest_count: 350 } });
  expect((await page.request.post(`${API}/api/v1/quotations/${q.id}/hold`, { headers })).ok()).toBeTruthy();

  await page.goto("/calendario");
  await expect(page.getByRole("heading", { name: "Disponibilidad de salones" })).toBeVisible();
  const nav = page.getByRole("button", { name: "Mes siguiente" });
  while (!(await page.getByText(/febrero 2027/i).isVisible())) await nav.click();
  const chip = page.getByRole("button", { name: `Sofía E2E ${id} Vivanco` });
  await expect(chip).toBeVisible();
  await chip.click();
  const detail = page.getByRole("complementary", { name: "Detalle del día" });
  await expect(detail.getByRole("heading", { name: "Sábado 20 de febrero de 2027" })).toBeVisible();
  const card = detail.getByRole("article", { name: "Salón Gran Imperial" });
  await expect(card).toContainText("Apartado tentativo");
  await expect(card).toContainText(/Faltan 4[78] h para expirar/);
  await expect(card).toContainText("Sin cotización todavía"); // MrM 14/11/2026: sin "$0 MXN"
  await expect(card).not.toContainText("$0 MXN");
  await chip.scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${SHOTS}/A04-calendario.png`, fullPage: true });

  await card.getByRole("button", { name: "Liberar fecha" }).click();
  await page.getByRole("alertdialog", { name: "Liberar fecha" }).getByRole("button", { name: "Liberar fecha" }).click();
  await expect(card).toContainText("Disponible");
  await expect(chip).toHaveCount(0);
  await page.getByRole("tab", { name: "Vista mes" }).click();
  await expect(page.getByRole("grid", { name: "Mes de febrero" })).toBeVisible();
});

test("A04: un apartado sin cotización abre A06 con \"Cotizar\" (lead, fecha y recinto del apartado)", async ({ page }) => {
  const t = await loginAs(page, ADMIN);
  const headers = { Authorization: `Bearer ${t}` };
  const id = uniq();
  const lead = await (await page.request.post(`${API}/api/v1/crm/leads`, { headers, data: { first_name: `Cotizar E2E ${id}`, phone: `81 5${id}` } })).json();
  const jardin = (await (await page.request.get(`${API}/api/v1/locations`, { headers })).json()).find((l: { name: string }) => l.name === "Jardín Principal");
  const q = await (await page.request.post(`${API}/api/v1/quotations`, { headers, data: { lead_id: lead.id } })).json();
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: "2027-03-13", location_id: jardin.id } });
  await page.request.post(`${API}/api/v1/quotations/${q.id}/hold`, { headers });
  await page.goto("/calendario");
  while (!(await page.getByText(/marzo 2027/i).isVisible())) await page.getByRole("button", { name: "Mes siguiente" }).click();
  await page.getByRole("button", { name: `Cotizar E2E ${id}` }).click();
  await page.getByRole("complementary", { name: "Detalle del día" }).getByRole("button", { name: "Cotizar" }).click();
  await expect(page).toHaveURL(new RegExp(`/cotizador/${q.id}$`));
});

test("simulador: el mensaje pasa por el webhook firmado y el bot contesta solo con datos del salón", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.goto("/simulador-whatsapp");
  await expect(page.getByRole("heading", { name: "Simulador de WhatsApp" })).toBeVisible();
  await page.getByLabel("Teléfono del cliente").fill(`81 4${uniq()}`);
  const phone = page.getByRole("region", { name: "Teléfono simulado" });
  const mensajes = phone.getByRole("list", { name: "Conversación" });

  // Sprint 10: el primer mensaje de un teléfono nuevo recibe el saludo comercial; la pregunta del salón va después
  await phone.getByRole("textbox", { name: "Mensaje" }).fill("Hola");
  await phone.getByRole("button", { name: "Enviar" }).click();
  await expect(mensajes).toContainText("Soy el asistente virtual", { timeout: 20_000 });

  await phone.getByRole("textbox", { name: "Mensaje" }).fill("¿Cuántas personas caben en el Salón Gran Imperial?");
  await phone.getByRole("button", { name: "Enviar" }).click();
  await expect(mensajes).toContainText("¿Cuántas personas caben en el Salón Gran Imperial?");
  await expect(mensajes).toContainText("Recinto: Salón Gran Imperial", { timeout: 20_000 }); // RAG del tenant

  await phone.getByRole("textbox", { name: "Mensaje" }).fill("¿Cuál es la capital de Francia?");
  await phone.getByRole("button", { name: "Enviar" }).click();
  await expect(mensajes).toContainText("No tengo ese dato", { timeout: 20_000 }); // guardarrail 1: ofrece a una persona
  await page.screenshot({ path: `${SHOTS}/simulador-whatsapp.png`, fullPage: true });
});
