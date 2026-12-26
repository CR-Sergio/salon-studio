// Fase 3 · Sprint 11 (PLAN_FASE3 §10; SPRINT11_DISENO §8.6): B03 importa el .xlsx, las invitaciones salen por el simulador,
// el RSVP se completa en 2 toques (Playwright los cuenta) con una fila de 1 pase y una de 4, y B01 cambia sin recargar.
import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, API, confirmedEvent, loginAs, owner, salonDay, uniq } from "./helpers";

const FIXTURES = path.resolve(__dirname, "fixtures");
const SHOTS = path.resolve(__dirname, "../../../docs/capturas/sprint11");
const MENU = [
  { code: "RES", name: "Medallón de Res al Oporto", button: "Res" },
  { code: "SALMON", name: "Salmón Glaseado Cítrico", button: "Salmón" },
  { code: "VEGANO", name: "Risotto Silvestre Vegano", button: "Vegano" },
  { code: "INFANTIL", name: "Menú Infantil Especial", button: "Infantil" },
];
type Ev = { id: string; title: string; event_date: string; status: string };

/** Dos eventos propios y vacíos: los de otras pruebas pueden traer ya sus invitados. */
let own: Ev[] = [];
async function events(page: Page, headers: Record<string, string>): Promise<Ev[]> {
  if (!own.length) {
    const place = `Quinta ${uniq()}`;
    expect((await page.request.post(`${API}/api/v1/locations`, { headers, data: { name: place, banquet_capacity: 250 } })).status()).toBe(201);
    const ids = [(await confirmedEvent(page, headers, salonDay(5), place)).id, (await confirmedEvent(page, headers, salonDay(6), place)).id];
    const all: Ev[] = await (await page.request.get(`${API}/api/v1/events`, { headers })).json();
    own = ids.map((id) => all.find((e) => e.id === id)!);
  }
  return own;
}

async function details(page: Page, headers: Record<string, string>, ev: Ev) {
  const r = await page.request.put(`${API}/api/v1/events/${ev.id}/details`, {
    headers, data: { host_names: "Lucía y Rodrigo", menu_options: MENU, dress_code: "Etiqueta rigurosa", rsvp_deadline: ev.event_date },
  });
  expect(r.ok()).toBeTruthy();
}

test("B03: importa el .xlsx todo o nada, con los errores por fila, y lee la columna pases", async ({ page }) => {
  fs.mkdirSync(SHOTS, { recursive: true });
  const t = await loginAs(page, ADMIN);
  const [ev] = await events(page, { Authorization: `Bearer ${t}` });
  await page.goto("/eventos");
  await page.getByRole("listitem").filter({ hasText: ev.title }).getByRole("link", { name: "Invitados" }).click();
  await expect(page.getByRole("heading", { name: "Lista de Invitados & RSVP" })).toBeVisible();

  await page.getByLabel("Importar Excel (.xlsx)").setInputFiles(path.join(FIXTURES, "invitados-b03-errores.xlsx"));
  const errors = page.getByRole("region", { name: "Errores del archivo" });
  await expect(errors).toContainText("Fila 3 · teléfono: teléfono no válido");
  await expect(errors).toContainText("Fila 4 · teléfono: teléfono repetido en el archivo");
  await expect(errors).toContainText("Fila 4 · pases: pases de 1 a 20");
  await expect(page.getByTestId("guest-row")).toHaveCount(0); // no se guardó nada

  await page.getByLabel("Importar Excel (.xlsx)").setInputFiles(path.join(FIXTURES, "invitados-b03.xlsx"));
  await expect(page.getByRole("status")).toContainText("Se importaron 2 filas");
  await expect(page.getByTestId("guest-row")).toHaveCount(2);
  const trevino = page.getByTestId("guest-row").filter({ hasText: "Familia Treviño" });
  await expect(trevino).toContainText("Mesa 3");
  await expect(trevino.getByRole("cell").nth(2)).toHaveText("3"); // 3 pases
  await expect(page.getByText("Mostrando 2 de 2 filas (4 personas)")).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/B03-lista-invitados.png`, fullPage: true });
});

/** Toca un botón del teléfono simulado y cuenta el toque (criterio: RSVP en 2 toques). */
async function tapper(sim: Page) {
  const taps: string[] = [];
  sim.on("request", (r) => {
    if (r.method() === "POST" && r.url().endsWith("/api/v1/whatsapp/simulator/messages")) taps.push(r.postDataJSON()?.reply?.id ?? "texto");
  });
  const phone = sim.getByRole("region", { name: "Teléfono simulado" });
  const tap = async (name: string) => {
    const button = phone.getByRole("button", { name, exact: true }).last();
    await expect(button).toBeVisible({ timeout: 20_000 });
    await button.click();
  };
  return { taps, phone, tap };
}

test("RSVP en 2 toques en el simulador (filas de 4 y de 1 pase), pase QR y B01 sin recargar", async ({ page, context }) => {
  const t = await loginAs(page, ADMIN);
  const headers = { Authorization: `Bearer ${t}` };
  const ev = (await events(page, headers))[1];
  await details(page, headers, ev);
  const upload = await page.request.post(`${API}/api/v1/events/${ev.id}/guests/import`, {
    headers, multipart: { file: { name: "invitados.xlsx", mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      buffer: fs.readFileSync(path.join(FIXTURES, "invitados-rsvp.xlsx")) } },
  });
  expect(upload.status()).toBe(201);

  // B01 abierto todo el tiempo: los contadores deben cambiar sin recargar
  await page.goto(`/eventos/${ev.id}`);
  await expect(page.getByTestId("b01-pendientes")).toHaveText("5");
  await expect(page.getByTestId("b01-confirmados")).toHaveText("0");

  const b03 = await context.newPage();
  await b03.goto(`/eventos/${ev.id}/invitados`);
  await b03.getByRole("button", { name: "Enviar invitaciones por WhatsApp" }).click();
  await b03.getByRole("alertdialog", { name: "Enviar invitaciones" }).getByRole("button", { name: "Enviar 2 invitaciones" }).click();
  await expect(b03.getByRole("status")).toContainText("Se están enviando 2 invitaciones");

  const sim = await context.newPage();
  await sim.goto("/simulador-whatsapp");
  const { taps, phone, tap } = await tapper(sim);

  // Familia López, 4 pases: [Confirmar asistencia] → [Res] → pase
  await sim.getByLabel("Teléfono del cliente").fill("81 5550 1001");
  await expect(phone).toContainText("Lucía y Rodrigo te invitan", { timeout: 20_000 });
  await expect(phone).toContainText("Pases asignados: 4");
  await tap("Confirmar asistencia");
  await tap("Res");
  await expect(phone).toContainText("Familia López · 4 pases · Res ×4 · Mesa 8", { timeout: 20_000 });
  await expect(phone).toContainText("Pedimos *Res* para los 4"); // Q22: reparto opcional, después del pase
  expect(taps).toHaveLength(2);
  await sim.screenshot({ path: `${SHOTS}/C03-pase-qr.png` });

  await expect(page.getByTestId("b01-confirmados")).toHaveText("4", { timeout: 15_000 });
  await expect(page.getByTestId("b01-platillo-RES")).toHaveText("4");

  // Opcional (Q22): una persona cambia a Vegano; no cuenta para los 2 toques
  await tap("Vegano");
  await expect(phone).toContainText("Anotado: 3 Res, 1 Vegano", { timeout: 20_000 });
  await expect(page.getByTestId("b01-platillo-VEGANO")).toHaveText("1", { timeout: 15_000 });

  // Mateo, 1 pase: también 2 toques y sin mensaje de reparto
  taps.length = 0;
  await sim.getByLabel("Teléfono del cliente").fill("81 5550 1002");
  await expect(phone).toContainText("Pases asignados: 1", { timeout: 20_000 });
  await tap("Confirmar asistencia");
  await tap("Salmón");
  await expect(phone).toContainText("Mateo Aréchiga · 1 pase · Salmón ×1", { timeout: 20_000 });
  expect(taps).toHaveLength(2);
  await expect(page.getByTestId("b01-confirmados")).toHaveText("5", { timeout: 15_000 });
  await expect(page.getByTestId("b01-pendientes")).toHaveText("0");
  await page.screenshot({ path: `${SHOTS}/B01-panel-anfitrion.png`, fullPage: true });
});

test("Q25: confirmar a mano en B03 manda el pase; sin cupo B01 marca la fila sin pase enviado y la reenvía", async ({ page, browser }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const [ev] = await events(page, headers); // el de la primera prueba: Familia Treviño y Valeria Lozano, sin invitaciones
  await details(page, headers, ev);
  type Msg = { direction: string; kind: string; body: { template?: { name: string } } };
  const lastOut = async (phone: string) => ((await (await page.request.get(
    `${API}/api/v1/whatsapp/simulator/messages?phone=${encodeURIComponent(phone)}`, { headers })).json()).messages as Msg[])
    .filter((m) => m.direction === "OUT").at(-1);
  const confirmByHand = async (name: string, dish: string) => {
    await page.getByRole("button", { name: `Editar a ${name}` }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Platillo de la fila").selectOption({ label: dish });
    await dialog.getByRole("button", { name: "Confirmar asistencia" }).click();
    await expect(dialog).toBeHidden();
  };

  await page.goto(`/eventos/${ev.id}/invitados`);
  await confirmByHand("Familia Treviño", "Salmón Glaseado Cítrico");
  await expect(page.getByRole("status")).toContainText("Familia Treviño quedó confirmada y su pase salió por WhatsApp.");
  // nunca escribió: fuera de la ventana de 24 h el pase sale con la plantilla pase_listo
  expect((await lastOut("81 5550 2001"))?.body.template?.name).toBe("pase_listo");

  const plan = await owner(browser);
  const original = (await plan.salon()).max_whatsapp_month;
  await plan.setLimit(await plan.used());
  try {
    await confirmByHand("Lic. Valeria Lozano", "Risotto Silvestre Vegano");
    await expect(page.getByRole("alert").filter({ hasText: "Valeria" })).toContainText("Lic. Valeria Lozano quedó confirmada, pero su pase no salió por WhatsApp: se llegó al límite");
    expect(await lastOut("81 5550 2002")).toBeUndefined();

    await page.goto(`/eventos/${ev.id}`);
    const missing = page.getByRole("region", { name: "Sin pase enviado" });
    await expect(missing.getByTestId("b01-sin-pase")).toHaveCount(1);
    await expect(missing).toContainText("Lic. Valeria Lozano · 1 pase");
    await missing.getByRole("button", { name: "Reenviar pase a Lic. Valeria Lozano" }).click();
    await expect(missing.getByRole("status")).toContainText("Llegaste al límite de mensajes de WhatsApp de tu plan");

    await plan.setLimit(original);
    await missing.getByRole("button", { name: "Reenviar pase a Lic. Valeria Lozano" }).click();
    await expect(missing).toBeHidden({ timeout: 15_000 });
    expect((await lastOut("81 5550 2002"))?.body.template?.name).toBe("pase_listo");
  } finally {
    await plan.setLimit(original);
  }
});
