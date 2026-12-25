// Ronda 7, issue 125 · B03, ficha del invitado: el campo Pases se puede borrar y reescribir (DECISIONES Q5), y quien ya entró
// no aparece como «Pendiente» ni ofrece cambiar su respuesta (DECISIONES Fase 4: quien entra sin confirmar cuenta como confirmado).
import { randomUUID } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { ADMIN, API, confirmedEvent, loginAs, salonDay, uniq } from "./helpers";

test("B03: la ficha deja reescribir los pases y muestra como confirmado en la puerta a quien ya entró", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const place = `Terraza ${uniq()}`; // hoy, el Jardín Principal es de sprint11b.spec.ts
  expect((await page.request.post(`${API}/api/v1/locations`, { headers, data: { name: place, banquet_capacity: 120 } })).status()).toBe(201);
  const ev = await confirmedEvent(page, headers, salonDay(), place);
  const file = { name: "invitados.xlsx", mimeType: "application/octet-stream", buffer: fs.readFileSync(path.join(__dirname, "fixtures", "invitados-rsvp.xlsx")) };
  expect((await page.request.post(`${API}/api/v1/events/${ev.id}/guests/import`, { headers, multipart: { file } })).status()).toBe(201);
  const guests: { id: string; first_name: string }[] = await (await page.request.get(`${API}/api/v1/events/${ev.id}/guests`, { headers })).json();
  const mateo = guests.find((g) => g.first_name === "Mateo Aréchiga")!;

  await page.goto(`/eventos/${ev.id}/invitados`);
  const dialog = page.getByRole("dialog", { name: "Mateo Aréchiga" });
  const edit = () => page.getByRole("button", { name: "Editar a Mateo Aréchiga" }).click();
  await edit();
  const passes = dialog.getByLabel("Pases");
  await passes.fill("1");
  await passes.press("End");
  await passes.press("Backspace");
  await passes.pressSequentially("4");
  await expect(passes).toHaveValue("4");
  await passes.fill("");
  await dialog.getByLabel("Grupo").focus();
  await expect(passes).toHaveValue("4");
  await dialog.getByRole("button", { name: "Cerrar" }).click();

  const entry = { id: randomUUID(), guest_id: mateo.id, people: 1, method: "MANUAL", gate: "Puerta principal", entered_at: new Date().toISOString() };
  const sent = await page.request.post(`${API}/api/v1/events/${ev.id}/check-ins`, { headers, data: { device_id: randomUUID(), entries: [entry] } });
  expect((await sent.json()).results[0].status).toBe("SAVED");
  await page.reload();
  await edit();
  await expect(dialog).toContainText("Confirmado en la puerta");
  await expect(dialog).not.toContainText("Pendiente");
  await expect(dialog.getByRole("button", { name: "Confirmar asistencia" })).toHaveCount(0);
  await expect(dialog.getByRole("button", { name: "No asistirá" })).toHaveCount(0);
});
