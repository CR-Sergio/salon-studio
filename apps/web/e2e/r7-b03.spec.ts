// Issue #121 (Operativo §2.4 y §3.3): una lista que no carga no es una lista vacía, el envío masivo pide permiso,
// la columna WhatsApp avanza sola y sin el módulo de invitados no se ofrece reenviar pases.
import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { ADMIN, API, confirmedEvent, loginAs, salonDay } from "./helpers";

const fail = { status: 503, json: { detail: "caído" } };

test("B03: avisa si la lista no carga, confirma antes de enviar y la columna WhatsApp avanza sola", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const ev = await confirmedEvent(page, headers, salonDay(75));
  const put = await page.request.put(`${API}/api/v1/events/${ev.id}/details`, {
    headers, data: { host_names: "Ana y Luis", menu_options: [{ code: "RES", name: "Res", button: "Res" }] },
  });
  expect(put.ok(), await put.text()).toBeTruthy();
  const upload = await page.request.post(`${API}/api/v1/events/${ev.id}/guests/import`, {
    headers, multipart: { file: { name: "i.xlsx", mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      buffer: fs.readFileSync(path.resolve(__dirname, "fixtures/invitados-rsvp.xlsx")) } },
  });
  expect(upload.status()).toBe(201);

  let down = true;
  let pending = 0; // lecturas que todavía muestran el lote sin entregar, como con una lista larga
  let posts = 0;
  await page.route(`**/api/v1/events/${ev.id}/guests`, async (route) => {
    if (down) return route.fulfill(fail);
    const response = await route.fetch();
    const rows = await response.json();
    if (posts && pending > 0) {
      pending--;
      for (const g of rows) g.invitation = null;
    }
    await route.fulfill({ response, json: rows });
  });
  page.on("request", (r) => { if (r.url().endsWith("/invitations/send")) posts++; });

  await page.goto(`/eventos/${ev.id}/invitados`);
  await expect(page.getByRole("alert").filter({ hasText: "No se pudo cargar la lista" })).toBeVisible();
  await expect(page.getByText("Total invitados")).toHaveCount(0);
  down = false;
  await page.getByRole("button", { name: "Reintentar" }).click();
  await expect(page.getByTestId("guest-row")).toHaveCount(2);

  // confirmado a mano sin invitación: nadie "respondió" por WhatsApp
  await page.getByRole("button", { name: "Editar a Mateo Aréchiga" }).click();
  const edit = page.getByRole("dialog");
  await edit.getByLabel("Platillo de la fila").selectOption({ label: "Res" });
  await edit.getByRole("button", { name: "Confirmar asistencia" }).click();
  await expect(edit).toBeHidden();
  const mateo = page.getByTestId("guest-row").filter({ hasText: "Mateo" });
  await expect(mateo).toContainText("Confirmado");
  await expect(mateo.getByRole("cell").nth(8)).toHaveText("Sin enviar");

  const send = page.getByRole("button", { name: "Enviar invitaciones por WhatsApp" });
  const ask = page.getByRole("alertdialog", { name: "Enviar invitaciones" });
  await send.click();
  await expect(ask).toContainText("Se mandan 2 invitaciones");
  await ask.getByRole("button", { name: "Cancelar" }).click();
  expect(posts).toBe(0);

  pending = 2;
  await send.click();
  await ask.getByRole("button", { name: "Enviar 2 invitaciones" }).click();
  await expect(page.getByRole("status")).toContainText("Se están enviando 2 invitaciones");
  const column = page.getByTestId("guest-row").filter({ hasText: "Familia López" }).getByRole("cell").nth(8);
  await expect(column).toHaveText("Enviada", { timeout: 20_000 });

  // si la recarga falla, las filas se quedan y se avisa
  down = true;
  await page.getByLabel("Importar Excel (.xlsx)").setInputFiles(path.resolve(__dirname, "fixtures/invitados-b03.xlsx"));
  await expect(page.getByRole("status")).toContainText("Se importaron 2 filas");
  await expect(page.getByRole("alert").filter({ hasText: "puede estar atrasado" })).toBeVisible();
  await expect(page.getByTestId("guest-row")).toHaveCount(2);
});

test("B01 y ficha: avisan si algo no carga y sin WhatsApp de invitados no ofrecen reenviar el pase", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const ev = await confirmedEvent(page, headers, salonDay(76));
  await page.route("**/api/v1/auth/me", async (route) => {
    const response = await route.fetch();
    const me = await response.json();
    me.tenant.modules = me.tenant.modules.filter((m: string) => m !== "WHATSAPP_INVITADOS");
    await route.fulfill({ response, json: me });
  });
  let down = false;
  await page.route("**/rsvp-summary", async (route) => {
    if (down) return route.fulfill(fail);
    const response = await route.fetch();
    const summary = await response.json();
    summary.without_pass = [{ guest_id: "g1", first_name: "Mateo", party_size: 1, has_phone: true }];
    summary.outdated_passes = [{ guest_id: "g2", first_name: "Ana", pass_table: 1, table_number: 2 }];
    await route.fulfill({ response, json: summary });
  });

  await page.goto(`/eventos/${ev.id}`);
  await expect(page.getByTestId("b01-pendientes")).toBeVisible();
  await expect(page.getByRole("button", { name: /Reenviar pase/ })).toHaveCount(0);
  down = true;
  await expect(page.getByRole("alert").filter({ hasText: "pueden estar atrasados" })).toBeVisible({ timeout: 12_000 });

  const leads = await (await page.request.get(`${API}/api/v1/crm/leads`, { headers })).json();
  const lead = (leads.items ?? leads).find((l: { first_name: string }) => l.first_name === ev.lead);
  await page.route(/\/crm\/leads\/[^/]+\/(appointments|activity)$/, (route) => route.fulfill(fail));
  await page.goto(`/crm/${lead.id}`);
  await expect(page.getByRole("region", { name: "Citas y degustaciones" }).getByRole("alert")).toContainText("No se pudieron cargar las citas");
  await expect(page.getByRole("region", { name: "Bitácora de actividad" }).getByRole("alert")).toContainText("No se pudo cargar la bitácora");
  await expect(page.getByText("Sin citas agendadas")).toHaveCount(0);
  await expect(page.getByText("Sin actividad registrada")).toHaveCount(0);
});
