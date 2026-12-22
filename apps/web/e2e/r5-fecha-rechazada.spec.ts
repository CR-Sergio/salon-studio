// A06 · la propuesta congela lo guardado: con una edición rechazada no sale, el error se queda y el campo vuelve a lo guardado.
import { expect, test } from "@playwright/test";
import { ADMIN, API, loginAs, uniq } from "./helpers";

test("A06: si la fecha se rechaza al dar clic en enviar, la propuesta no sale con otra fecha", async ({
  page,
}) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const post = async (path: string, data: object) =>
    (await page.request.post(`${API}/api/v1${path}`, { headers, data })).json();
  const get = async (path: string) =>
    (await page.request.get(`${API}/api/v1${path}`, { headers })).json();
  const lead = await post("/crm/leads", {
    first_name: `Fecha ${uniq()}`,
    phone: `811${uniq()}`,
  });
  const q = await post("/quotations", { lead_id: lead.id });
  const [location] = await get("/locations");
  const [item] = await get("/catalog/items?available_in_quoter=true");
  await page.request.patch(`${API}/api/v1/quotations/${q.id}`, {
    headers,
    data: {
      event_date: "2028-05-08",
      location_id: location.id,
      guest_count: 100,
    },
  });
  await post(`/quotations/${q.id}/items`, {
    catalog_item_id: item.id,
    quantity: 1,
  });

  await page.goto(`/cotizador/${q.id}`);
  const date = page.getByLabel("Fecha del evento");
  await date.fill("2025-01-01");
  await page.getByRole("button", { name: /Enviar propuesta/ }).click();
  await expect(date).toHaveValue("2028-05-08");
  await expect(
    page.getByRole("status").filter({ hasText: "La fecha del evento ya pasó" }),
  ).toBeVisible();
  expect((await get(`/quotations/${q.id}`)).status).toBe("DRAFT");

  await page.getByRole("button", { name: /Enviar propuesta/ }).click();
  await expect(
    page.getByText("Enviada", { exact: true }).first(),
  ).toBeVisible();
  expect((await get(`/quotations/${q.id}`)).event_date).toBe("2028-05-08");
});
