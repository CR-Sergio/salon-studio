// Fase 3 · Sprint 11b (PLAN_FASE3 §10; SPRINT11B_DISENO §1): cancelar con reembolso libera la fecha y avisa; cerrar calcula el
// excedente y los extras. Cada prueba crea su propio evento para no depender del seed ni de las demás.
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, API, loginAs, SALES, uniq } from "./helpers";

type Headers = Record<string, string>;

const salonDay = (plus = 0) => new Intl.DateTimeFormat("en-CA", { timeZone: "America/Mexico_City" }).format(new Date(Date.now() + plus * 86_400_000));

/** Cotización de 100 personas con el anticipo pagado → evento confirmado, por la misma API que usa A06. */
async function confirmedEvent(page: Page, headers: Headers, day: string, place = "Jardín Principal") {
  const post = async (path: string, data: object = {}) => {
    const r = await page.request.post(`${API}/api/v1${path}`, { headers, data });
    expect(r.ok(), `${path}: ${await r.text()}`).toBeTruthy();
    return r.json();
  };
  const get = async (path: string) => (await page.request.get(`${API}/api/v1${path}`, { headers })).json();
  const phone = `811${uniq()}`;
  const lead = await post("/crm/leads", { first_name: `Cierre ${uniq()}`, phone });
  const location = (await get("/locations")).find((l: { name: string }) => l.name === place);
  const item = (await get("/catalog/items")).find((c: { item_name: string }) => c.item_name.startsWith("Menú Gala 4 tiempos"));
  const q = await post("/quotations", { lead_id: lead.id });
  expect((await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: day, location_id: location.id, guest_count: 100 } })).ok()).toBeTruthy();
  await post(`/quotations/${q.id}/items`, { catalog_item_id: item.id, quantity: 100 });
  await post(`/quotations/${q.id}/send`);
  const accepted = await post(`/quotations/${q.id}/accept`);
  const paid = await post(`/quotations/${q.id}/payments`, { kind: "DEPOSIT", amount: accepted.breakdown.payments[0].amount });
  return { id: paid.event_id as string, quotation: q.id as string, phone, lead: lead.first_name as string };
}

test("P-42: cancelar muestra el cálculo, avisa al anfitrión, libera la fecha y deja registrar el reembolso", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  await page.goto("/simulador-whatsapp"); // crea el canal simulado
  await expect(page.getByRole("heading", { name: "Simulador de WhatsApp" })).toBeVisible();
  const ev = await confirmedEvent(page, headers, salonDay(60)); // 60 días → 50 % (política del seed)

  await page.goto(`/eventos/${ev.id}/cierre`);
  await expect(page.getByRole("button", { name: "Cerrar evento" })).toBeDisabled(); // todavía no es el día
  await page.getByRole("button", { name: "Cancelar evento" }).click();
  const dialog = page.getByRole("dialog", { name: "Cancelar evento" });
  await expect(dialog.getByTestId("p42-reembolso")).toHaveText("$11,310.00 MXN"); // 100 × 650 + IVA, 30 % de anticipo, 50 %
  await dialog.getByLabel("Motivo de la cancelación").fill("Cambio de ciudad");
  await dialog.getByRole("button", { name: "Cancelar evento" }).click();
  await expect(page.getByRole("status")).toContainText("El anfitrión recibió el aviso por WhatsApp");
  await expect(page.getByTestId("a10-estado")).toHaveText("Cancelado");

  const inbox = await (await page.request.get(`${API}/api/v1/whatsapp/simulator/messages?phone=${ev.phone}`, { headers })).json();
  expect(JSON.stringify(inbox.messages.at(-1).body)).toContain("Tu reembolso es de $11,310.00 MXN, el 50 % de lo pagado.");

  await page.getByRole("link", { name: "Registrar el reembolso en la cotización" }).click();
  const refund = page.getByRole("form", { name: "Registrar reembolso" });
  await expect(refund.getByLabel("Monto (MXN)")).toHaveValue("11310.00");
  await refund.getByRole("button", { name: "Registrar" }).click();
  await expect(refund).toBeHidden();

  const again = await confirmedEvent(page, headers, salonDay(60)); // la fecha y el recinto quedaron libres
  expect(again.id).not.toBe(ev.id);
});

test("A10: el cierre cobra el excedente y los extras, programa la encuesta y deja el evento en solo lectura", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const ev = await confirmedEvent(page, headers, salonDay());

  await loginAs(page, SALES);
  await page.goto(`/eventos/${ev.id}/cierre`);
  await expect(page.getByRole("button", { name: "Cancelar evento" })).toHaveCount(0); // solo ADMIN
  await page.getByLabel("Asistentes reales").fill("108");
  await expect(page.getByText("3 invitados sobre la tolerancia")).toBeVisible(); // 100 + 5 %
  await page.getByLabel("Agregar consumo del catálogo").selectOption({ label: "Hora extra de barra libre · $4,800.00 MXN / h" });
  await page.getByLabel("Cantidad de Hora extra de barra libre").fill("2");
  await expect(page.getByTestId("a10-total")).toHaveText("$15,138.00 MXN"); // (3 × 1,150 + 2 × 4,800) + IVA
  await page.getByRole("button", { name: "Cerrar evento" }).click();
  await page.getByRole("alertdialog", { name: "Cerrar evento" }).getByRole("button", { name: "Cerrar evento" }).click();
  await expect(page.getByTestId("a10-estado")).toHaveText("Cerrado");
  await expect(page.getByRole("region", { name: "Encuesta de Satisfacción" })).toContainText(/Programada para el .*10:00 por WhatsApp/);

  await page.goto(`/eventos/${ev.id}/invitados`);
  await expect(page.getByRole("note")).toContainText("Evento cerrado");
  await expect(page.getByLabel("Importar Excel (.xlsx)")).toHaveCount(0);
});

test("A10: si otra persona ya canceló o cerró, se dice y se muestra lo que quedó guardado", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const post = (path: string, data: object) => page.request.post(`${API}/api/v1${path}`, { headers, data });

  const cancelled = await confirmedEvent(page, headers, salonDay(61));
  await page.goto(`/eventos/${cancelled.id}/cierre`);
  await page.getByRole("button", { name: "Cancelar evento" }).click();
  const dialog = page.getByRole("dialog", { name: "Cancelar evento" });
  await dialog.getByLabel("Motivo de la cancelación").fill("Segundo motivo");
  expect((await post(`/events/${cancelled.id}/cancel`, { reason: "Primer motivo" })).ok()).toBeTruthy();
  await dialog.getByRole("button", { name: "Cancelar evento" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "ya estaba cancelado" })).toBeVisible();
  await expect(page.getByText("Primer motivo")).toBeVisible();

  await page.goto(`/cotizador/${cancelled.quotation}`);
  await expect(page.getByRole("link", { name: /Evento cancelado/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Enviar por WhatsApp" })).toHaveCount(0);

  const closed = await confirmedEvent(page, headers, salonDay(), "Salón Gran Imperial"); // hoy, Jardín Principal ya tiene el evento de la prueba anterior
  await page.goto(`/eventos/${closed.id}/cierre`);
  await page.getByLabel("Asistentes reales").fill("90");
  await expect(page.getByTestId("a10-total")).toBeVisible();
  expect((await post(`/events/${closed.id}/close`, { attendance: 80 })).ok()).toBeTruthy();
  await page.getByRole("button", { name: "Cerrar evento" }).click();
  await page.getByRole("alertdialog", { name: "Cerrar evento" }).getByRole("button", { name: "Cerrar evento" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "ya estaba cerrado" })).toBeVisible();
  await expect(page.getByText("80", { exact: true })).toBeVisible();
});

test("El portal cabe en un teléfono: el menú se abre desde la barra y nada se sale de la pantalla", async ({ page }) => {
  await loginAs(page, SALES);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/eventos");
  await expect(page.getByRole("heading", { name: "Eventos", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Calendario" })).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.getByRole("button", { name: "Abrir menú" }).click();
  await page.getByRole("link", { name: "Calendario" }).click();
  await expect(page).toHaveURL(/calendario/);
  await expect(page.getByRole("link", { name: "Calendario" })).toBeHidden();
});
