// #107 · A05 Ambientación IA (Op §4 "fidelidad" · SRS §2.4): una consulta de avance que falla no traba la pantalla,
// el render solo se ve sobre su propia foto y un doble clic manda un solo WhatsApp.
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

async function openWithLayer(page: Page) {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const get = async (path: string) => (await page.request.get(`${API}/api/v1${path}`, { headers })).json();
  const post = async (path: string, data: object) => {
    const r = await page.request.post(`${API}/api/v1${path}`, { headers, data });
    expect(r.ok(), `${path}: ${await r.text()}`).toBeTruthy();
    return r.json();
  };
  const locations: { id: string; name: string }[] = await get("/locations");
  let locationId = "";
  for (const l of locations) {
    const photos: { label: string | null }[] = await get(`/locations/${l.id}/photos`);
    if (photos.some((p) => p.label === "Cámara E2E · Mesas")) locationId = l.id;
  }
  const lead = await post("/crm/leads", { first_name: `R7 A05 ${uniq()}`, phone: `811${uniq()}` });
  const q = await post("/quotations", { lead_id: lead.id });
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { location_id: locationId } });
  await page.goto(`/ambientacion?cotizacion=${q.id}`);
  await expect(page.getByLabel("Cámara", { exact: true }).locator("option:checked")).toHaveText("Cámara E2E · Mesas");
  await page.getByRole("complementary", { name: /Capas de la zona/ }).getByRole("button", { name: /Mantel Velvet Terracota/ }).click();
  return { otherLocation: locations.find((l) => l.id !== locationId)!.id, get, locationId, quotationId: q.id as string };
}

const POLL = "**/api/v1/ai/renders/*";

test("un corte al consultar el avance no traba la pantalla", async ({ page }) => {
  await openWithLayer(page);
  const preview = page.getByRole("button", { name: "Vista previa rápida" });
  // alta calidad: es la que siempre se consulta por avance
  const high = page.getByRole("button", { name: "Generar render en alta calidad" });
  const light = (name: string) => page.getByRole("button", { name }).click();

  // sin conexión de forma continua: se rinde y suelta los botones
  await light("Ámbar Velas");
  await page.route(POLL, (r) => r.abort());
  await high.click();
  await expect(page.getByRole("status")).toContainText("No se pudo conectar", { timeout: 20_000 });
  await expect(preview).toBeEnabled();
  await expect(page.getByRole("progressbar")).toHaveCount(0);
  await page.unroute(POLL);

  // un solo corte: vuelve a consultar y termina
  await light("RGB Fiesta");
  let cuts = 0;
  await page.route(POLL, (r) => (cuts++ === 0 ? r.abort() : r.continue()));
  await high.click();
  await expect(page.getByText(/Listo en \d+ s/)).toBeVisible({ timeout: 20_000 });
  expect(cuts).toBeGreaterThan(1);
});

test("el render no se queda encima de la foto de otro recinto", async ({ page }) => {
  const { otherLocation, get, locationId } = await openWithLayer(page);
  await page.getByRole("button", { name: "Vista previa rápida" }).click();
  await expect(page.getByAltText("Render IA decorado")).toBeVisible({ timeout: 20_000 });

  // otro recinto, con su propia foto
  const [photo] = await get(`/locations/${locationId}/photos`);
  await page.route(`**/api/v1/locations/${otherLocation}/photos`, (r) =>
    r.fulfill({ json: [{ ...photo, id: "00000000-0000-0000-0000-000000000107", location_id: otherLocation, label: "Otra toma" }] }));
  await page.getByLabel("Recinto", { exact: true }).selectOption(otherLocation);
  await expect(page.getByLabel("Cámara", { exact: true }).locator("option:checked")).toHaveText("Otra toma");
  await expect(page.getByAltText("Render IA decorado")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Adjuntar a cotización" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Enviar por WhatsApp" })).toBeDisabled();

  // desde "Renders de esta sesión" se regresa a la foto del render
  await page.getByRole("region", { name: "Renders de esta sesión" }).getByRole("button").first().click();
  await expect(page.getByLabel("Recinto", { exact: true })).toHaveValue(locationId);
  await expect(page.getByAltText("Render IA decorado")).toBeVisible();
});

test("doble clic en «Enviar por WhatsApp» manda el render una sola vez", async ({ page }) => {
  await openWithLayer(page);
  await page.getByRole("button", { name: "Vista previa rápida" }).click();
  await expect(page.getByText(/Listo en \d+ s|Desde la caché/)).toBeVisible({ timeout: 20_000 });
  let sends = 0;
  await page.route("**/api/v1/whatsapp/renders/*/send", async (r) => {
    sends++;
    await new Promise((ok) => setTimeout(ok, 1000));
    await r.fulfill({ json: {} });
  });
  await page.getByRole("button", { name: "Enviar por WhatsApp" }).dblclick();
  await expect(page.getByRole("status")).toContainText("Render enviado por WhatsApp");
  expect(sends).toBe(1);
});

// Todos los recintos de prueba tienen una "Cámara E2E · Mesas": con la cotización lenta se generaba sobre la del primero
test("con la cotización lenta no ofrece la foto de otro recinto", async ({ page }) => {
  const { otherLocation, locationId, quotationId } = await openWithLayer(page);
  let release = () => {};
  const held = new Promise<void>((ok) => (release = ok));
  await page.route(`**/api/v1/quotations/${quotationId}`, async (r) => { await held; await r.continue(); });
  await page.route(`**/api/v1/locations/${locationId}/photos`, async (r) => { await new Promise((ok) => setTimeout(ok, 1500)); await r.continue(); });
  const asked: string[] = [];
  page.on("request", (r) => { if (r.url().includes("/photos")) asked.push(r.url()); });
  const options = page.getByLabel("Recinto", { exact: true }).locator("option");
  await page.reload();
  await expect(options).not.toHaveCount(0);
  await page.waitForTimeout(1000); // tiempo de sobra para que cargara la foto equivocada
  await expect(page.getByLabel("Cámara", { exact: true })).toHaveValue("");
  release();
  await expect(page.getByLabel("Recinto", { exact: true })).toHaveValue(locationId);
  await expect(page.getByLabel("Cámara", { exact: true }).locator("option:checked")).toHaveText("Cámara E2E · Mesas");
  expect(asked.filter((u) => u.includes(otherLocation))).toEqual([]);

  // al cambiar de recinto, la foto anterior se quita desde el primer momento
  await page.route(`**/api/v1/locations/${otherLocation}/photos`, async (r) => { await new Promise((ok) => setTimeout(ok, 3000)); await r.continue(); });
  await page.getByLabel("Recinto", { exact: true }).selectOption(otherLocation);
  await expect(page.getByRole("button", { name: "Vista previa rápida" })).toBeDisabled({ timeout: 1500 });
});
