// #68 · A03: la ficha del lead dice el estado real de su evento (Operativo §2.6 · P-42)
import { expect, test } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

test("A03: con el evento cancelado no dice confirmado y vuelve a pedir el anticipo de la cotización nueva", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const post = async (path: string, data: object = {}) => {
    const r = await page.request.post(`${API}/api/v1${path}`, { headers, data });
    expect(r.ok(), `${path}: ${await r.text()}`).toBeTruthy();
    return r.json();
  };
  const get = async (path: string) => (await page.request.get(`${API}/api/v1${path}`, { headers })).json();
  const day = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Mexico_City" }).format(new Date(Date.now() + 75 * 86_400_000));
  const lead = await post("/crm/leads", { first_name: `Ficha ${uniq()}`, phone: `811${uniq()}` });
  const location = (await get("/locations")).find((l: { name: string }) => l.name === "Jardín Principal");
  const item = (await get("/catalog/items")).find((c: { item_name: string }) => c.item_name.startsWith("Menú Gala 4 tiempos"));
  const acceptedQuotation = async () => {
    const q = await post("/quotations", { lead_id: lead.id });
    await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: day, location_id: location.id, guest_count: 100 } });
    await post(`/quotations/${q.id}/items`, { catalog_item_id: item.id, quantity: 100 });
    await post(`/quotations/${q.id}/send`);
    return post(`/quotations/${q.id}/accept`);
  };
  const first = await acceptedQuotation();
  const paid = await post(`/quotations/${first.id}/payments`, { kind: "DEPOSIT", amount: first.breakdown.payments[0].amount });

  await page.goto(`/crm/${lead.id}`);
  await expect(page.getByRole("link", { name: "Evento confirmado" })).toHaveAttribute("href", `/eventos/${paid.event_id}/cierre`);
  await expect(page.getByRole("button", { name: "Reenviar acceso" })).toBeVisible();

  await post(`/events/${paid.event_id}/cancel`, { reason: "Cambio de planes" });
  await page.reload();
  await expect(page.getByRole("link", { name: "Evento cancelado" })).toHaveAttribute("href", `/eventos/${paid.event_id}/cierre`);
  await expect(page.getByText("Evento confirmado", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Reenviar acceso" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Registrar anticipo" })).toHaveCount(0);

  const second = await acceptedQuotation();
  await page.reload();
  await expect(page.getByRole("link", { name: "Registrar anticipo" })).toHaveAttribute("href", `/cotizador/${second.id}`);
});
