// Issue #67 · SRS §4 QUOTATIONS · P-16: un pago no se puede borrar, así que un clic (o dos, o Enter repetido) registra uno solo.
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

type Headers = Record<string, string>;

const salonDay = (plus = 0) => new Intl.DateTimeFormat("en-CA", { timeZone: "America/Mexico_City" }).format(new Date(Date.now() + plus * 86_400_000));

/** Copia de `confirmedEvent` (sprint11b.spec.ts) que se queda en la propuesta enviada, sin aceptar ni pagar. */
async function sentQuotation(page: Page, headers: Headers, day: string) {
  const post = async (path: string, data: object = {}) => {
    const r = await page.request.post(`${API}/api/v1${path}`, { headers, data });
    expect(r.ok(), `${path}: ${await r.text()}`).toBeTruthy();
    return r.json();
  };
  const get = async (path: string) => (await page.request.get(`${API}/api/v1${path}`, { headers })).json();
  const lead = await post("/crm/leads", { first_name: `Pago ${uniq()}`, phone: `811${uniq()}` });
  const location = (await get("/locations")).find((l: { name: string }) => l.name === "Jardín Principal");
  const item = (await get("/catalog/items")).find((c: { item_name: string }) => c.item_name.startsWith("Menú Gala 4 tiempos"));
  const q = await post("/quotations", { lead_id: lead.id });
  expect((await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: day, location_id: location.id, guest_count: 100 } })).ok()).toBeTruthy();
  await post(`/quotations/${q.id}/items`, { catalog_item_id: item.id, quantity: 100 });
  await post(`/quotations/${q.id}/send`);
  return q.id as string;
}

/** Retiene la respuesta de los POST a `path` hasta llamar `release`, y cuenta cuántos salieron. */
async function holdPosts(page: Page, path: string) {
  let release = () => {};
  const gate = new Promise<void>((resolve) => { release = resolve; });
  const sent: string[] = [];
  await page.route(`**/api/v1/quotations/*${path}`, async (route) => {
    if (route.request().method() === "POST") {
      sent.push(route.request().url());
      await gate;
    }
    await route.continue();
  });
  return { sent, release };
}

test("#67: doble clic y Enter repetido mandan una sola aceptación y un solo anticipo", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const id = await sentQuotation(page, headers, salonDay(211));
  await page.goto(`/cotizador/${id}`);

  const accepts = await holdPosts(page, "/accept");
  // los dos clics en la misma tarea del navegador, antes de cualquier repintado
  await page.getByRole("button", { name: "Registrar aceptación del cliente" }).evaluate((b: HTMLButtonElement) => { b.click(); b.click(); });
  await page.waitForTimeout(500); // margen para que saliera la segunda petición
  expect(accepts.sent).toHaveLength(1);
  accepts.release();

  const form = page.getByRole("form", { name: "Registrar pago" });
  const submit = form.getByRole("button", { name: "Registrar" });
  await expect(submit).toBeEnabled();
  const payments = await holdPosts(page, "/payments");
  // requestSubmit no mira `disabled`: comprueba la guarda, no solo el botón apagado
  await form.evaluate((f: HTMLFormElement) => { f.requestSubmit(); f.requestSubmit(); });
  await expect(submit).toBeDisabled();
  const amount = form.getByLabel("Monto (MXN)");
  for (let i = 0; i < 3; i++) await amount.press("Enter");
  await page.waitForTimeout(500);
  expect(payments.sent).toHaveLength(1);

  payments.release();
  await expect(submit).toBeEnabled(); // queda la siguiente parcialidad
  const saved = await (await page.request.get(`${API}/api/v1/quotations/${id}`, { headers })).json();
  expect(saved.payments).toHaveLength(1);
});
