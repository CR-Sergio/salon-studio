// Issue #102 · P-16: el segundo vendedor, con la pantalla atrasada, se entera de que el anticipo ya estaba y la ve al día.
import { expect, test } from "@playwright/test";
import { ADMIN, API, loginAs, SALES, salonDay, token, uniq } from "./helpers";

test("#102: registrar un anticipo que ya registró otro lo explica y refresca la pantalla", async ({ page, request }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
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
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: salonDay(223), location_id: location.id, guest_count: 100 } });
  await post(`/quotations/${q.id}/items`, { catalog_item_id: item.id, quantity: 100 });
  await post(`/quotations/${q.id}/send`);
  const accepted = await post(`/quotations/${q.id}/accept`);

  await page.goto(`/cotizador/${q.id}`);
  const form = page.getByRole("form", { name: "Registrar pago" });
  await expect(form.getByText("Registrar anticipo")).toBeVisible();
  const other = { Authorization: `Bearer ${await token(request, SALES)}` };
  const paid = await request.post(`${API}/api/v1/quotations/${q.id}/payments`, { headers: other, data: { kind: "DEPOSIT", amount: accepted.breakdown.payments[0].amount } });
  expect(paid.status()).toBe(201);

  await form.getByRole("button", { name: "Registrar" }).click();

  await expect(page.getByRole("status")).toContainText("El anticipo ya está registrado");
  await expect(page.getByText("Evento confirmado: la fecha quedó bloqueada")).toBeVisible();
  await expect(form.getByLabel("Tipo")).toHaveValue("SECOND");
});
