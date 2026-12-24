// #76 · dos clientes con el mismo correo y otro teléfono: el vendedor confirma en la ficha que es la misma persona (MrM, 23/12/2026)
import { expect, test } from "@playwright/test";
import { API, SALES, loginAs, uniq } from "./helpers";

test("A03: el evento no se liga a la cuenta de otro cliente hasta que el vendedor confirma", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, SALES)}` };
  const post = async (path: string, data: object = {}) => {
    const r = await page.request.post(`${API}/api/v1${path}`, { headers, data });
    expect(r.ok(), `${path}: ${await r.text()}`).toBeTruthy();
    return r.json();
  };
  const get = async (path: string) => (await page.request.get(`${API}/api/v1${path}`, { headers })).json();
  const location = (await get("/locations")).find((l: { name: string }) => l.name === "Jardín Principal");
  const item = (await get("/catalog/items")).find((c: { item_name: string }) => c.item_name.startsWith("Menú Gala 4 tiempos"));
  const id = uniq();
  const won = async (name: string, phone: string, days: number) => {
    const day = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Mexico_City" }).format(new Date(Date.now() + days * 86_400_000));
    const lead = await post("/crm/leads", { first_name: `${name} ${id}`, phone, email: `mismo${id}@example.com` });
    const q = await post("/quotations", { lead_id: lead.id });
    await page.request.patch(`${API}/api/v1/quotations/${q.id}`, { headers, data: { event_date: day, location_id: location.id, guest_count: 100 } });
    await post(`/quotations/${q.id}/items`, { catalog_item_id: item.id, quantity: 100 });
    await post(`/quotations/${q.id}/send`);
    const accepted = await post(`/quotations/${q.id}/accept`);
    await post(`/quotations/${q.id}/payments`, { kind: "DEPOSIT", amount: accepted.breakdown.payments[0].amount });
    return lead;
  };
  const ana = await won("Ana", `811${id}`, 401);
  const beto = await won("Beto", `812${id}`, 402);

  await page.goto(`/crm/${ana.id}`);
  await expect(page.getByRole("link", { name: "Evento confirmado" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Es la misma persona" })).toHaveCount(0);

  await page.goto(`/crm/${beto.id}`);
  await expect(page.getByText(`ya es de Ana ${id}`)).toBeVisible();
  await page.getByRole("button", { name: "Es la misma persona" }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog).toContainText("dejan de servir");
  await dialog.getByRole("button", { name: "Sí, es la misma persona" }).click();
  await expect(page.getByText("Quedó ligado a su cuenta", { exact: false }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Es la misma persona" })).toHaveCount(0);
});
