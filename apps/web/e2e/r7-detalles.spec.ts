// #124 · Datos del evento (P-44): sin códigos a la vista y sin borrar lo que otro cambió.
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, API, confirmedEvent, loginAs, salonDay } from "./helpers";

const RES = { code: "RES", name: "Medallón de Res", button: "Res" };

async function openDetails(page: Page, plus: number) {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const ev = await confirmedEvent(page, headers, salonDay(plus));
  const url = `${API}/api/v1/events/${ev.id}/details`;
  const data = { host_names: "Camila y Andrés", menu_options: [RES] };
  expect((await page.request.put(url, { headers, data })).ok()).toBeTruthy();
  await page.goto(`/eventos/${ev.id}/invitados`);
  await page.getByText("Datos del evento ·").click();
  const form = page.getByRole("form", { name: "Datos del evento" });
  await expect(form.getByLabel("Anfitriones")).toHaveValue(data.host_names);
  return { form, url, headers, data, stored: async () => (await page.request.get(url, { headers })).json() };
}

test("#124: agregar un platillo no pide código y conserva los que ya existen", async ({ page }) => {
  const { form, stored } = await openDetails(page, 171);
  await form.getByRole("button", { name: "+ Agregar platillo" }).click();
  await form.getByLabel("Nombre del platillo 2").fill("Pollo asado al limón");
  await form.getByLabel("Botón del platillo 2").fill("Pollo");
  await expect(form.getByLabel(/Código del platillo/)).toHaveCount(0);
  await form.getByRole("button", { name: "Guardar datos del evento" }).click();
  await expect(form.getByRole("status")).toHaveText("Datos guardados");

  await form.getByLabel("Nombre del platillo 2").fill("Pollo rostizado");
  await form.getByRole("button", { name: "Guardar datos del evento" }).click();
  await expect(form.getByRole("status")).toHaveText("Datos guardados");
  expect((await stored()).menu_options.map((m: { code: string }) => m.code)).toEqual(["RES", "POLLO_ASADO_AL_LIMON"]);
});

test("#124: si otro cambió los datos, avisa, muestra lo nuevo y no lo borra", async ({ page }) => {
  const { form, url, headers, data, stored } = await openDetails(page, 172);
  expect((await page.request.put(url, { headers, data: { ...data, reception_time: "20:30" } })).ok()).toBeTruthy();

  await form.getByLabel("Estacionamiento").fill("Calle lateral");
  await form.getByRole("button", { name: "Guardar datos del evento" }).click();
  await expect(form.getByRole("alert")).toContainText("Alguien más cambió los datos");
  await expect(form.getByLabel("Hora de la recepción")).toHaveValue("20:30");
  expect((await stored()).reception_time).toBe("20:30:00");

  await form.getByLabel("Estacionamiento").fill("Calle lateral");
  await form.getByRole("button", { name: "Guardar datos del evento" }).click();
  await expect(form.getByRole("status")).toHaveText("Datos guardados");
  expect(await stored()).toMatchObject({ reception_time: "20:30:00", parking: "Calle lateral" });
});
