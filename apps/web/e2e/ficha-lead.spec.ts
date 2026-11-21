// A03 · Ficha del lead · citas (Operativo §2.1), bitácora, E.164 + duplicados y archivado (DEC)
import { expect, test } from "@playwright/test";
import { ADMIN, API, leadByPhone, loginAs, openSimulator, uniq } from "./helpers";

test("ficha: agendar cita, cambiar etapa, editar con aviso de duplicado y archivar", async ({ page }) => {
  const t = await loginAs(page, ADMIN);
  const id = uniq();
  const headers = { Authorization: `Bearer ${t}` };
  const lead = await (
    await page.request.post(`${API}/api/v1/crm/leads`, {
      headers,
      data: { first_name: `Prueba E2E ${id}`, phone: `81 7${id}`, event_type: "ANIVERSARIO", source: "MANUAL", guest_count: 120 },
    })
  ).json();
  const otherPhone = `33 5${id}`;
  const other = await (await page.request.post(`${API}/api/v1/crm/leads`, { headers, data: { first_name: `Otro E2E ${id}`, phone: otherPhone } })).json();
  expect(lead.phone).toBe(`+52817${id}`); // normalizado a E.164

  await page.goto(`/crm/${lead.id}`);
  await expect(page.getByRole("heading", { level: 1, name: `Prueba E2E ${id}` })).toBeVisible();

  // agendar cita
  const citas = page.getByRole("region", { name: "Citas y degustaciones" });
  await citas.getByRole("button", { name: "+ Agendar" }).click();
  await citas.getByLabel("Título *").fill("Recorrido de salón");
  await citas.getByLabel("Fecha y hora *").fill("2027-01-15T12:00");
  await citas.getByLabel("Recinto").selectOption({ label: "Salón Gran Imperial" });
  await citas.getByRole("button", { name: "Agendar cita" }).click();
  await expect(citas.getByText("Recorrido de salón")).toBeVisible();
  await citas.getByLabel("Estado de Recorrido de salón").selectOption("CONFIRMED");
  await expect(citas.locator("li span", { hasText: /^Confirmada$/ })).toBeVisible();

  // bitácora
  const bitacora = page.getByRole("region", { name: "Bitácora de actividad" });
  await expect(bitacora).toContainText("Agendó «Recorrido de salón»");
  await expect(bitacora).toContainText("Registró el lead en el CRM");

  // cambiar etapa
  await page.getByLabel("Etapa:").selectOption("CONTACTED");
  await expect(bitacora).toContainText("Movió de Nuevo a Contactado");

  // editar con el teléfono del otro lead: se guarda y avisa
  await page.getByRole("button", { name: "Editar datos" }).click();
  await page.getByRole("region", { name: "Expediente" }).getByLabel("Teléfono (WhatsApp) *").fill(otherPhone);
  await page.getByRole("button", { name: "Guardar cambios" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "este teléfono ya está en otro lead" })).toBeVisible();
  await expect(page.getByRole("link", { name: `Otro E2E ${id}` })).toBeVisible();
  await expect(page.getByText(other.phone, { exact: true })).toBeVisible();

  // archivar (solo ADMIN): sale del Kanban
  await page.getByRole("button", { name: "Archivar" }).click();
  await page.getByRole("alertdialog", { name: "Archivar lead" }).getByRole("button", { name: "Archivar" }).click();
  await expect(page).toHaveURL(/\/crm$/);
  await expect(page.getByRole("heading", { name: "CRM de Leads" })).toBeVisible();
  await expect(page.getByText(`Prueba E2E ${id}`)).toHaveCount(0);

  // la ficha archivada se sigue consultando
  await page.goto(`/crm/${lead.id}`);
  await expect(page.getByRole("status").filter({ hasText: "Lead archivado" })).toBeVisible();
  await page.request.delete(`${API}/api/v1/crm/leads/${other.id}`, { headers });
});

test("kanban: próxima cita en la tarjeta, filtro por recinto activo y enlace a la ficha", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.goto("/crm");
  await expect(page.locator("article", { hasText: "Lucía Canales" })).toContainText("Recorrido con montaje muestra");

  const venue = page.getByRole("combobox").first(); // recinto activo de la barra superior
  await venue.selectOption({ label: "Jardín Principal" });
  await expect(page.locator("article", { hasText: "Ana Paula Santos" })).toBeVisible();
  await expect(page.locator("article", { hasText: "Lucía Canales" })).toHaveCount(0);
  await venue.selectOption({ label: "Todos los recintos" });

  await page.getByRole("link", { name: "Lucía Canales & Andrés Clariond" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Lucía Canales & Andrés Clariond" })).toBeVisible();
});

test("A03: tomar conversación, escribir y el mensaje llega al simulador", async ({ page, context }) => {
  // PLAN_FASE3 §6.5 y §10 Sprint 10: en HUMAN el bot calla y el vendedor escribe desde A03
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const id = uniq();
  const phone = `81 2${id}`;
  const { say, conversation } = await openSimulator(page, phone, `Ana A03 ${id}`);
  await say("Hola");
  await expect(conversation).toContainText("Soy el asistente virtual", { timeout: 20_000 });
  const lead = await leadByPhone(page, headers, phone);

  await page.goto(`/crm/${lead.id}`);
  const conv = page.getByRole("region", { name: "Conversación de WhatsApp" });
  await conv.getByRole("button", { name: "Tomar conversación" }).click();
  await expect(conv).toContainText("Atiende: humano");
  const text = `Hola, soy Mariana de Salón Studio ${id}`;
  await conv.getByLabel("Mensaje para el cliente").fill(text);
  await conv.getByRole("button", { name: "Enviar", exact: true }).click();
  await expect(conv.locator('[data-sender="AGENT"]').filter({ hasText: text })).toBeVisible({ timeout: 15_000 });

  const phonePage = await context.newPage();
  const sim = await openSimulator(phonePage, phone);
  await expect(sim.conversation).toContainText(text, { timeout: 20_000 }); // llegó al teléfono
  await sim.say("Gracias");
  type SimMsg = { direction: string; status: string; body: { text?: string } };
  const read = async (): Promise<SimMsg[]> =>
    (await (await page.request.get(`${API}/api/v1/whatsapp/simulator/messages?phone=${encodeURIComponent(phone)}`, { headers })).json()).messages;
  await expect.poll(async () => (await read()).find((m) => m.direction === "IN" && m.body.text === "Gracias")?.status, { timeout: 20_000 }).toBe("DONE");
  expect((await read()).at(-1)).toMatchObject({ direction: "IN", body: { text: "Gracias" } }); // el bot no contestó

  await conv.getByRole("button", { name: "Devolver al bot" }).click();
  await expect(conv).toContainText("Atiende: bot");
  const mode = (await (await page.request.get(`${API}/api/v1/whatsapp/leads/${lead.id}/conversation`, { headers })).json()).mode;
  expect(mode).toBe("BOT");
});
