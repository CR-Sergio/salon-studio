// A05 Ambientación IA (Plan Fase 2 Sprint 7 · SRS §2.4 · Op §3.2) con el pipeline falso de la API de E2E:
// zona y cámara, capas, impacto en la cotización, vista previa, slider, alta calidad con avance, guardar y adjuntar.
import { expect, test } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

test("el ejecutivo arma una combinación, la compara, genera la alta calidad, la guarda y la adjunta", async ({ page }) => {
  const t = await loginAs(page, ADMIN);
  const h = { Authorization: `Bearer ${t}` };
  // el recinto que tiene la foto pre-procesada del seed de E2E
  const locations: { id: string }[] = await (await page.request.get(`${API}/api/v1/locations`, { headers: h })).json();
  let locationId = "";
  for (const l of locations) {
    const photos: { label: string | null }[] = await (await page.request.get(`${API}/api/v1/locations/${l.id}/photos`, { headers: h })).json();
    if (photos.some((p) => p.label === "Cámara E2E · Mesas")) locationId = l.id;
  }
  const lead = await (await page.request.post(`${API}/api/v1/crm/leads`, { headers: h, data: {
    first_name: `Boda A05 ${uniq()}`, phone: "+52 81 8000 1111", event_type: "BODA", guest_count: 100, source: "MANUAL",
    preferred_location_id: locationId } })).json();
  const q = await (await page.request.post(`${API}/api/v1/quotations`, { headers: h, data: { lead_id: lead.id } })).json();
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers: h, data: { location_id: locationId, guest_count: 100 } });

  await page.goto(`/ambientacion?cotizacion=${q.id}`);
  await expect(page.getByRole("heading", { name: "Ambientación IA" })).toBeVisible();
  await expect(page.getByText("Cita de venta en vivo")).toBeVisible();
  await expect(page.getByLabel("Cámara", { exact: true })).toHaveValue(/.+/);
  await expect(page.getByLabel("Cámara", { exact: true }).locator("option:checked")).toHaveText("Cámara E2E · Mesas");
  await expect(page.getByRole("tab", { name: "Mesas / Banquete" })).toHaveAttribute("aria-selected", "true");

  // capas (SRS §2.2) e impacto con el motor de la Fase 1 (SRS §2.4 paso 2)
  const layers = page.getByRole("complementary", { name: /Capas de la zona/ });
  await layers.getByRole("button", { name: /Mantel Velvet Terracota/ }).click();
  await layers.getByRole("button", { name: /Silla Crossback/ }).click();
  await layers.getByRole("button", { name: /Centro de mesa Imperial/ }).click(); // P-35
  await layers.getByRole("button", { name: "Ámbar Velas" }).click();
  await expect(layers.getByRole("button", { name: /Silla Crossback/ })).toHaveAttribute("aria-pressed", "true");
  await expect(layers.getByText("Decoración seleccionada:")).toBeVisible();
  await expect(layers.getByText(/\+\$[\d,]+/)).toBeVisible();

  // vista previa → slider antes/después con la leyenda (DEC)
  await page.getByRole("button", { name: "Vista previa rápida" }).click();
  await expect(page.getByText(/Listo en \d+ s/)).toBeVisible({ timeout: 15_000 });
  await expect(page.getByLabel("Comparar antes y después")).toBeVisible();
  await expect(page.getByText("Representación ilustrativa generada con IA")).toBeVisible();
  await page.getByLabel("Comparar antes y después").fill("30");
  await expect(page.getByRole("region", { name: "Renders de esta sesión" }).getByRole("listitem")).toHaveCount(1);

  // alta calidad (paso 5) con avance
  await page.getByRole("button", { name: "Generar render en alta calidad" }).click();
  await expect(page.getByText(/Render en alta calidad · \d+% completado/)).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText(/alta calidad 2K\/4K/)).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("link", { name: "Descargar 4K" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Renders de esta sesión" }).getByRole("listitem")).toHaveCount(2);

  // guardar en el lead (P-19) y adjuntar a la cotización (SRS §2.4 paso 4)
  await page.getByRole("button", { name: "Guardar combinación" }).click();
  await expect(page.getByRole("status")).toContainText("Combinación guardada");
  const saved = await (await page.request.get(`${API}/api/v1/crm/leads/${lead.id}`, { headers: h })).json();
  expect(saved.ambiance_preferences.lighting_preset).toBe("AMBER");
  expect(saved.ambiance_preferences.selected_decoration_ids).toHaveLength(3);
  await page.getByRole("button", { name: "Adjuntar a cotización" }).click();
  await expect(page.getByRole("status")).toContainText("Render adjuntado");
  const attached = await (await page.request.get(`${API}/api/v1/quotations/${q.id}/renders`, { headers: h })).json();
  expect(attached).toHaveLength(1);
  expect(attached[0].level).toBe("HIGH");

  // aplicar la combinación al presupuesto
  await page.getByRole("button", { name: "Aplicar cambios al presupuesto" }).click();
  await expect(page.getByRole("status")).toContainText("Cambios aplicados");
  const after = await (await page.request.get(`${API}/api/v1/quotations/${q.id}`, { headers: h })).json();
  expect(after.items).toHaveLength(3);
  // Sprint 10: el envío del render por WhatsApp ya existe
  await expect(page.getByRole("button", { name: "Enviar por WhatsApp" })).toBeEnabled();
});
