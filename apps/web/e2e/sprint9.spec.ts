// Fase 3 · Sprint 9 (PLAN_FASE3 §10): A04 Calendario y simulador de WhatsApp contra el broker real de pruebas
// (mismo webhook firmado, cola y RAG; solo el LLM y los embeddings son falsos con E2E_FAKE_LLM).
import path from "node:path";
import { expect, test } from "@playwright/test";
import { ADMIN, API, leadByPhone, loginAs, openSimulator, uniq, salonDay } from "./helpers";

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
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: "2029-02-17", location_id: salon.id, guest_count: 350 } });
  expect((await page.request.post(`${API}/api/v1/quotations/${q.id}/hold`, { headers })).ok()).toBeTruthy();

  await page.goto("/calendario");
  await expect(page.getByRole("heading", { name: "Disponibilidad de salones" })).toBeVisible();
  const nav = page.getByRole("button", { name: "Mes siguiente" });
  while (!(await page.getByText(/febrero 2029/i).isVisible())) await nav.click();
  const chip = page.getByRole("button", { name: `Sofía E2E ${id} Vivanco` });
  await expect(chip).toBeVisible();
  await chip.click();
  const detail = page.getByRole("complementary", { name: "Detalle del día" });
  await expect(detail.getByRole("heading", { name: "Sábado 17 de febrero de 2029" })).toBeVisible();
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
  // 2029: las demás pruebas apartan el Jardín a días contados desde hoy, y un día cercano fijo termina chocando
  const jardin = (await (await page.request.get(`${API}/api/v1/locations`, { headers })).json()).find((l: { name: string }) => l.name === "Jardín Principal");
  const q = await (await page.request.post(`${API}/api/v1/quotations`, { headers, data: { lead_id: lead.id } })).json();
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: "2029-03-10", location_id: jardin.id } });
  expect((await page.request.post(`${API}/api/v1/quotations/${q.id}/hold`, { headers })).ok()).toBeTruthy();
  await page.goto("/calendario");
  while (!(await page.getByText(/marzo 2029/i).isVisible())) await page.getByRole("button", { name: "Mes siguiente" }).click();
  await page.getByRole("button", { name: `Cotizar E2E ${id}` }).click();
  await page.getByRole("complementary", { name: "Detalle del día" }).getByRole("button", { name: "Cotizar" }).click();
  await expect(page).toHaveURL(new RegExp(`/cotizador/${q.id}$`));
});

test("A04: si la respuesta de un mes anterior llega al final, el calendario conserva los apartados del mes en pantalla", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const id = uniq();
  const lead = await (await page.request.post(`${API}/api/v1/crm/leads`, { headers, data: { first_name: `Tarde E2E ${id}`, phone: `81 7${id}` } })).json();
  // recinto propio: otras pruebas apartan los del seed a días contados desde hoy
  const place = await (await page.request.post(`${API}/api/v1/locations`, { headers, data: { name: `Terraza ${id}`, lat: 25.68, lng: -100.31, banquet_capacity: 200 } })).json();
  const q = await (await page.request.post(`${API}/api/v1/quotations`, { headers, data: { lead_id: lead.id } })).json();
  const now = new Date(`${salonDay()}T12:00:00Z`); // el calendario abre en el mes del salón, no en el de UTC
  const next = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + 2, 11)).toISOString().slice(0, 10); // dos meses adelante
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: next, location_id: place.id } });
  expect((await page.request.post(`${API}/api/v1/quotations/${q.id}/hold`, { headers })).ok()).toBeTruthy();

  let release = () => {};
  const held = new Promise<void>((done) => (release = done));
  await page.goto("/calendario");
  const chip = page.getByRole("button", { name: `Tarde E2E ${id}` });
  const nav = page.getByRole("button", { name: "Mes siguiente" });
  const between = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + 1, 11)).toISOString().slice(0, 7);
  await page.route(`**/calendar?month=${between}`, async (route) => {
    const response = await route.fetch();
    await held;
    await route.fulfill({ response });
  });
  await nav.click();
  await nav.click();
  await expect(chip).toBeVisible();
  const late = page.waitForResponse(`**/calendar?month=${between}`);
  release();
  await (await late).finished();
  await page.waitForTimeout(300); // deja que la pantalla reciba la respuesta atrasada
  await expect(chip).toBeVisible();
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

test("simulador: guion C01 y C01b termina en QUALIFIED con apartado de 48 h", async ({ page }) => {
  // PLAN_FASE3 §10 Sprint 10: boda de 250 personas el 20/03/2027 con presupuesto de 400 mil
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const id = uniq();
  const name = `Ana C01 ${id}`;
  const { sim, say, conversation } = await openSimulator(page, `81 3${id}`, name);
  await say("Hola");
  await expect(conversation).toContainText("Soy el asistente virtual", { timeout: 20_000 });
  await say("Hola, queremos una boda de 250 personas el 20 de marzo 2027, presupuesto 400 mil");
  const apartar = sim.getByRole("button", { name: /^Apartar / }).first(); // el recinto libre que ofrece el bot
  await expect(apartar).toBeVisible({ timeout: 20_000 });
  const place = ((await apartar.textContent()) ?? "").replace(/^Apartar /, "").trim();
  await apartar.click();
  await expect(conversation).toContainText(`Te aparté ${place}`, { timeout: 20_000 });
  await expect(conversation).toContainText("por 48 horas sin costo");

  const lead = await leadByPhone(page, headers, id);
  expect([lead.stage, lead.event_type, lead.guest_count, Number(lead.budget), lead.source]).toEqual(["QUALIFIED", "BODA", 250, 400000, "WHATSAPP"]);
  type Entry = { kind: string; lead_id?: string; date: string; expires_at?: string };
  const cal: { locations: { name: string; entries: Entry[] }[] } = await (await page.request.get(`${API}/api/v1/calendar?month=2027-03`, { headers })).json();
  const holds = cal.locations.flatMap((l) => l.entries.filter((e) => e.kind === "HOLD" && e.lead_id === lead.id).map((e) => ({ ...e, location: l.name })));
  expect(holds).toHaveLength(1);
  expect(holds[0]).toMatchObject({ date: "2027-03-20", location: place });
  const hours = (Date.parse(holds[0].expires_at!) - Date.now()) / 3_600_000;
  expect(hours).toBeGreaterThan(47);
  expect(hours).toBeLessThanOrEqual(48);

  await page.goto("/crm");
  await expect(page.getByRole("region", { name: "Calificado" })).toContainText(name);
  await page.goto("/calendario");
  while (!(await page.getByText(/marzo 2027/i).isVisible())) await page.getByRole("button", { name: "Mes siguiente" }).click();
  await page.getByRole("button", { name }).click();
  const card = page.getByRole("complementary", { name: "Detalle del día" }).getByRole("article", { name: place });
  await expect(card).toContainText("Apartado tentativo");
  await expect(card).toContainText(/Faltan 4[78] h para expirar/);
});
