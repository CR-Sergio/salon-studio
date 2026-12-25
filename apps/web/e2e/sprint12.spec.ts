// Fase 4 (SRS §6; FASE4_DISENO): B02 croquis a escala y puerta con pase QR. El pase es la imagen real que salió por WhatsApp:
// se pone frente a la cámara de la app de recepción (apps/mobile), que lo valida sin internet.
import fs from "node:fs";
import path from "node:path";
import { randomUUID } from "node:crypto";
import { type Browser, expect, test, type Page } from "@playwright/test";
import { ADMIN, API, confirmedEvent, DOOR, loginAs, PASSWORD, salonDay, uniq } from "./helpers";

const SHOTS = path.resolve(__dirname, "../../../docs/capturas/fase4");
const FIXTURES = path.resolve(__dirname, "fixtures");
const WASM = path.resolve(__dirname, "../../mobile/node_modules/zxing-wasm/dist/reader/zxing_reader.wasm");
const MENU = [{ code: "RES", name: "Medallón de Res al Oporto", button: "Res" }, { code: "SALMON", name: "Salmón Glaseado Cítrico", button: "Salmón" }];
type Headers = Record<string, string>;
type Row = { id: string; first_name: string };

test.beforeAll(() => fs.mkdirSync(SHOTS, { recursive: true }));

async function withGuests(page: Page, headers: Headers, day: string, place?: string): Promise<{ id: string; rows: Record<string, string> }> {
  const ev = await confirmedEvent(page, headers, day, place);
  const details = await page.request.put(`${API}/api/v1/events/${ev.id}/details`, { headers, data: { host_names: "Camila y Andrés", menu_options: MENU } });
  expect(details.ok(), await details.text()).toBeTruthy();
  const file = { name: "invitados.xlsx", mimeType: "application/octet-stream", buffer: fs.readFileSync(path.join(FIXTURES, "invitados-rsvp.xlsx")) };
  expect((await page.request.post(`${API}/api/v1/events/${ev.id}/guests/import`, { headers, multipart: { file } })).status()).toBe(201);
  const rows: Row[] = await (await page.request.get(`${API}/api/v1/events/${ev.id}/guests`, { headers })).json();
  return { id: ev.id, rows: Object.fromEntries(rows.map((r) => [r.first_name, r.id])) };
}

test("B02: coloca a escala, arrastra, avisa del pasillo, sienta por grupo y se guarda solo", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const ev = await withGuests(page, headers, salonDay(150), "Salón Gran Imperial");
  type T = { number: number; x_m: number; y_m: number; seated: number; length_m: number };
  const table = async (n: number) => ((await (await page.request.get(`${API}/api/v1/events/${ev.id}/layout`, { headers })).json()).tables as T[]).find((t) => t.number === n);
  const saved = async () => { await page.waitForTimeout(100); await expect(page.getByTestId("b02-guardado")).toHaveText("Todo guardado"); };

  await page.goto(`/eventos/${ev.id}`);
  await page.getByRole("link", { name: /Croquis de mesas/ }).click();
  await expect(page).toHaveURL(/croquis$/, { timeout: 30_000 }); // la primera vez next dev compila la pantalla (9 s en 4 núcleos)
  await expect(page.getByText("Una mesa de tu lista todavía no está en el plano: 8.")).toBeVisible(); // la mesa que venía en el Excel
  await page.getByRole("button", { name: "Colocarla" }).click();
  for (const name of ["Agregar: Escenario", "Agregar: Pista de baile", "Agregar mesa: Redonda", "Agregar mesa: Mesa de honor VIP"]) await page.getByRole("button", { name }).click();
  await saved();
  await expect(page.getByTestId("b02-contadores")).toContainText("3 mesas montadas con 32 lugares");
  await expect(page.getByTestId("b02-contadores")).toContainText("4/5 personas con mesa");

  // Arrastrar la mesa 9 hasta quedar a 3 m de la 8: el pasillo queda en 0.30 m
  const plan = page.getByTestId("b02-plano");
  await plan.scrollIntoViewIfNeeded();
  const px = Number(await plan.getAttribute("data-px"));
  const box = (await plan.boundingBox())!;
  const at = (t: { x_m: number; y_m: number }): [number, number] => [box.x + 1 + t.x_m * px, box.y + 1 + t.y_m * px];
  const [eight, nine] = [(await table(8))!, (await table(9))!];
  await page.mouse.move(...at(nine));
  await page.mouse.down();
  await page.mouse.move(...at({ x_m: nine.x_m + 1, y_m: nine.y_m + 1 }), { steps: 4 });
  await page.mouse.move(...at({ x_m: eight.x_m + 3, y_m: eight.y_m }), { steps: 6 });
  await page.mouse.up();
  await expect(page.getByTestId("b02-alerta")).toContainText(/Pasillo de meseros estrecho \(0\.\d\d m, mínimo 1\.20 m\) entre las mesas 8 y 9/);
  await saved();
  expect(Math.abs((await table(9))!.x_m - eight.x_m - 3)).toBeLessThan(0.15);
  await page.screenshot({ path: `${SHOTS}/B02-croquis.png` });
  await page.getByRole("button", { name: "Deshacer" }).click();
  await expect(page.getByTestId("b02-alerta")).toHaveCount(0);
  await saved();
  expect((await table(9))!.x_m).toBe(nine.x_m);

  await page.getByRole("button", { name: "Asignar automáticamente por grupo" }).click();
  await expect(page.getByText("Se sentó 1 persona.")).toBeVisible();
  await expect(page.getByTestId("b02-sin-asignar")).toHaveText("0 pendientes");

  // La mesa 8 se quita con aviso: sus 4 invitados quedan sin mesa
  await page.getByLabel("Ver la ficha de").selectOption("t8");
  await expect(page.getByTestId("b02-cupo")).toContainText("/10 asientos asignados");
  await page.getByRole("button", { name: "Quitar mesa" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Quitar mesa" }).click();
  await expect(page.getByTestId("b02-contadores")).toContainText("2 mesas montadas");
  await saved();
  expect(await table(8)).toBeUndefined();
  await page.reload();
  await expect(page.getByTestId("b02-contadores")).toContainText("2 mesas montadas");
});

/** Los pases que ya recibió un teléfono en el simulador: guarda también los de otras pruebas. */
async function passes(page: Page, headers: Headers, phone: string): Promise<string[]> {
  const { messages } = (await (await page.request.get(`${API}/api/v1/whatsapp/simulator/messages?phone=${encodeURIComponent(phone)}`, { headers })).json()) as { messages: { direction: string; body: unknown }[] };
  return JSON.stringify(messages.filter((m) => m.direction === "OUT")).match(/https?:[^"]+passes[^"]+/g) ?? [];
}

/** La imagen del pase que llega por WhatsApp después de `before`. */
async function passImage(page: Page, headers: Headers, phone: string, before: string[]): Promise<string> {
  let url = "";
  await expect(async () => {
    url = (await passes(page, headers, phone)).find((u) => !before.includes(u)) ?? "";
    expect(url).not.toBe("");
  }).toPass({ timeout: 20_000 });
  const image = await page.request.get(url);
  expect(image.ok()).toBeTruthy();
  return `data:image/png;base64,${(await image.body()).toString("base64")}`;
}

/** La cámara del teléfono: un lienzo donde se pone la imagen del pase. */
async function fakeCamera(door: Page) {
  await door.route("**/*.wasm", (r) => r.fulfill({ path: WASM, contentType: "application/wasm" }));
  await door.addInitScript(() => {
    const canvas = document.createElement("canvas");
    [canvas.width, canvas.height] = [1280, 960];
    const ctx = canvas.getContext("2d")!;
    let picture: HTMLImageElement | null = null;
    setInterval(() => {
      ctx.fillStyle = "#333";
      ctx.fillRect(0, 0, 1280, 960);
      if (picture) { const h = 900; const w = (picture.width / picture.height) * h; ctx.drawImage(picture, (1280 - w) / 2, 30, w, h); }
    }, 60);
    navigator.mediaDevices.getUserMedia = async () => canvas.captureStream(15);
    (window as unknown as { show: (src: string | null) => void }).show = (src) => {
      if (!src) { picture = null; return; }
      const img = new Image();
      img.onload = () => { picture = img; };
      img.src = src;
    };
  });
  return (src: string | null) => door.evaluate((s) => (window as unknown as { show: (x: string | null) => void }).show(s), src);
}

/** Evento de hoy en un recinto propio (los del seed ya pueden tener uno: sprint11b) con la app de recepción abierta en su puerta. */
async function atTheDoor(page: Page, browser: Browser, headers: Headers, account = { email: ADMIN, password: PASSWORD }) {
  await page.goto("/simulador-whatsapp"); // crea el canal simulado
  await expect(page.getByRole("heading", { name: "Simulador de WhatsApp" })).toBeVisible();
  const place = `Terraza ${uniq()}`;
  expect((await page.request.post(`${API}/api/v1/locations`, { headers, data: { name: place, banquet_capacity: 120 } })).status()).toBe(201);
  const ev = await withGuests(page, headers, salonDay(), place);
  const confirm = async (name: string, dish: string) =>
    expect((await page.request.post(`${API}/api/v1/events/${ev.id}/guests/${ev.rows[name]}/rsvp`, { headers, data: { action: "CONFIRM", dish } })).ok()).toBeTruthy();
  const before = await passes(page, headers, "81 5550 1001");
  await confirm("Familia López", "RES");
  const lopez = await passImage(page, headers, "81 5550 1001", before);

  const phone = await browser.newContext({ viewport: { width: 390, height: 844 }, locale: "es-MX", permissions: ["camera"] });
  const door = await phone.newPage();
  const show = await fakeCamera(door);
  await door.goto(DOOR);
  await door.getByLabel("Correo").fill(account.email);
  await door.getByLabel("Contraseña").fill(account.password);
  await door.getByRole("button", { name: "Entrar" }).click();
  await expect(door.getByRole("radio").first()).toContainText("Hoy"); // el evento de hoy va primero
  await door.getByRole("radio").filter({ hasText: place }).click();
  const decoder = door.waitForResponse(/\.wasm$/); // en el navegador el lector de QR se baja aparte; en el teléfono viene en la app
  await door.getByRole("button", { name: "Abrir la puerta" }).click();
  await expect(door.getByTestId("conexion")).toContainText("En línea");
  await expect(door.getByTestId("llegadas")).toHaveText("0 / 4 confirmados");
  const allow = door.getByRole("button", { name: "Permitir la cámara" });
  if (await allow.isVisible()) await allow.click();
  await decoder;
  return { ev, lopez, phone, door, show };
}

test("Puerta: el pase de WhatsApp se valida sin internet, admite N personas y al volver la red llega al panel y al cierre", async ({ page, browser }) => {
  test.setTimeout(150_000);
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const { ev, lopez, phone, door, show } = await atTheDoor(page, browser, headers);

  await phone.setOffline(true);
  await show(lopez);
  await expect(door.getByTestId("resultado-ASK")).toBeVisible({ timeout: 20_000 });
  await expect(door.getByTestId("mesa")).toHaveText("MESA 8");
  await expect(door.getByText("Res ×4")).toBeVisible();
  await door.getByRole("button", { name: "Uno menos" }).click();
  await door.screenshot({ path: `${SHOTS}/D02-cuantos-entran.png` });
  await door.getByRole("button", { name: "Registrar 3 personas" }).click();
  await expect(door.getByText("ACCESO REGISTRADO · 3 DE 4")).toBeVisible();
  await door.screenshot({ path: `${SHOTS}/D02-acceso-registrado.png` });
  await show(null);
  await door.getByRole("button", { name: "Siguiente invitado" }).click();
  await expect(door.getByTestId("conexion")).toContainText("Sin conexión");
  await expect(door.getByTestId("conexion")).toContainText("1 entrada por sincronizar");
  await door.waitForTimeout(500); // la pantalla del resultado termina de cerrarse
  await door.screenshot({ path: `${SHOTS}/D01-escaner-sin-conexion.png` });

  await show(lopez); // el que faltaba
  await door.getByRole("button", { name: "Registrar 1 persona" }).click({ timeout: 20_000 });
  await expect(door.getByText("ACCESO REGISTRADO · 4 DE 4")).toBeVisible();
  await door.getByRole("button", { name: "Siguiente invitado" }).click(); // el pase sigue frente a la cámara
  await expect(door.getByTestId("resultado-USED")).toBeVisible({ timeout: 20_000 });
  await expect(door.getByText(/Este pase ya se usó a las \d\d:\d\d/)).toBeVisible();
  await door.screenshot({ path: `${SHOTS}/D02-pase-usado.png` });
  await show(null);

  // Mateo no confirmó: entra a mano, con aviso
  await door.getByRole("button", { name: "Buscar por nombre" }).last().click();
  await door.getByLabel("Buscar por nombre, grupo o mesa").fill("arechiga");
  await expect(door.getByTestId("fila")).toHaveCount(1);
  await door.getByRole("button", { name: "Registrar entrada manual de Mateo Aréchiga" }).click();
  await expect(door.getByText("No ha confirmado su asistencia")).toBeVisible();
  await door.getByRole("button", { name: "Registrar 1 persona" }).click();
  await door.getByRole("button", { name: "Siguiente invitado" }).click();
  await door.getByRole("button", { name: "Borrar la búsqueda" }).click();
  await expect(door.getByTestId("total-Llegaron")).toHaveText("5"); // quien entra sin haber confirmado cuenta como confirmado
  await expect(door.getByTestId("total-Sin confirmar")).toHaveText("0");
  await door.screenshot({ path: `${SHOTS}/D03-llegadas.png` });

  await phone.setOffline(false);
  await expect(door.getByTestId("conexion")).toContainText("En línea", { timeout: 25_000 });
  await expect(door.getByTestId("conexion")).toContainText("Última sincronización");
  await phone.close();

  await page.goto(`/eventos/${ev.id}`);
  await expect(page.getByTestId("b01-llegadas")).toHaveText("5");
  await page.screenshot({ path: `${SHOTS}/B01-llegadas.png` });
  await page.goto(`/eventos/${ev.id}/cierre`);
  await expect(page.getByLabel("Asistentes reales")).toHaveValue("5"); // Q14: la llena la puerta
  await expect(page.getByText("La puerta registró 5: corrígelo si hace falta")).toBeVisible();
});

test("Puerta con red: lo que ya entró por otra puerta no vuelve a entrar, lo pendiente sale sin abrir la puerta y el cierre cuenta a los que llegan tarde", async ({ page, browser }) => {
  test.setTimeout(150_000);
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const { ev, lopez, phone, door, show } = await atTheDoor(page, browser, headers);
  const otherDoor = async (name: string, people: number) => {
    const entries = [{ id: randomUUID(), guest_id: ev.rows[name], people, method: "QR", gate: "Jardín", entered_at: new Date().toISOString() }];
    expect((await page.request.post(`${API}/api/v1/events/${ev.id}/check-ins`, { headers, data: { device_id: randomUUID(), entries } })).ok()).toBeTruthy();
  };

  await otherDoor("Familia López", 4);
  await show(lopez);
  await expect(door.getByTestId("resultado-USED")).toBeVisible({ timeout: 20_000 });
  await expect(door.getByText("Por: Jardín")).toBeVisible();
  await show(null);

  await phone.setOffline(true);
  await door.getByRole("button", { name: "Buscar por nombre" }).last().click();
  await door.getByRole("button", { name: "Registrar entrada manual de Mateo Aréchiga" }).click();
  await door.getByRole("button", { name: "Registrar 1 persona" }).click();
  await door.getByRole("button", { name: "Siguiente invitado" }).click();
  await door.getByRole("button", { name: "Salir de la puerta" }).dblclick(); // el segundo toque cae donde se cierra la sesión
  await expect(door.getByTestId("conexion")).toContainText("1 entrada por sincronizar");
  await expect(door.getByRole("heading", { name: "¿Qué evento recibes?" })).toBeVisible();
  await page.goto(`/eventos/${ev.id}/cierre`);
  await expect(page.getByLabel("Asistentes reales")).toHaveValue("4");
  await phone.setOffline(false);
  await expect(door.getByTestId("conexion")).toHaveCount(0, { timeout: 25_000 });
  await expect(page.getByLabel("Asistentes reales")).toHaveValue("5", { timeout: 15_000 });

  // Al reabrir vale lo que el salón corrigió a mano, no el conteo de la puerta
  await page.getByLabel("Asistentes reales").fill("7");
  await page.getByRole("button", { name: "Cerrar evento" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Cerrar evento" }).click();
  await page.getByRole("button", { name: "Reabrir evento" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Reabrir evento" }).click();
  await expect(page.getByLabel("Asistentes reales")).toHaveValue("7");
  await expect(page.getByText("La puerta registró 5")).toBeVisible();
  await phone.close();
});

test("B02: sin red reintenta solo, y el cambio de otra persona no se pierde ni se deshace", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const ev = await withGuests(page, headers, salonDay(151), "Salón Gran Imperial");
  const url = `${API}/api/v1/events/${ev.id}/layout`;
  type T = { number: number; placed: boolean };
  const layout = async () => (await (await page.request.get(url, { headers })).json()) as { version: number; tables: T[]; elements: object[] };
  await page.goto(`/eventos/${ev.id}/croquis`);
  const status = page.getByTestId("b02-guardado");
  await expect(status).toHaveText("Todo guardado");

  await page.route("**/layout", (r) => (r.request().method() === "PUT" ? r.abort() : r.continue()));
  await page.getByRole("button", { name: "Agregar mesa: Redonda" }).click();
  await expect(status).toHaveText("Sin guardar");
  await expect(page.getByTestId("b02-contadores")).toContainText("1 mesa montada");
  await page.unroute("**/layout");
  await expect(status).toHaveText("Todo guardado", { timeout: 10_000 });

  const now = await layout();
  const mine = now.tables.filter((t) => t.placed);
  expect(mine).toHaveLength(1);
  const theirs = { ...mine[0], number: 50, x_m: 12, y_m: 12, name: "La de Carlos" };
  const put = await page.request.put(url, { headers, data: { version: now.version, tables: [...mine, theirs], elements: now.elements, removed: [] } });
  expect(put.ok(), await put.text()).toBeTruthy();
  await page.getByRole("button", { name: "Agregar: Escenario" }).click();
  await expect(page.getByText(/Alguien más cambió el croquis/)).toBeVisible();
  await expect(page.getByTestId("b02-contadores")).toContainText("2 mesas montadas");
  await expect(page.getByRole("button", { name: "Deshacer" })).toBeDisabled();
  expect((await layout()).tables.map((t) => t.number)).toContain(50);
});

test("B03: corregir la mesa no borra la alergia que el invitado avisó mientras la lista estaba abierta", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const ev = await withGuests(page, headers, salonDay(152), "Salón Gran Imperial");
  const guest = `${API}/api/v1/events/${ev.id}/guests/${ev.rows["Mateo Aréchiga"]}`;
  await page.goto(`/eventos/${ev.id}/invitados`);
  const edit = page.getByRole("button", { name: /Editar a Mateo Aréchiga/ });
  await expect(edit).toBeVisible();
  expect((await page.request.patch(guest, { headers, data: { allergies: "Nuez" } })).ok()).toBeTruthy();
  await edit.click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel(/Mesa/).fill("12");
  await dialog.getByRole("button", { name: /Guardar/ }).click();
  await expect(dialog).toHaveCount(0);
  const rows = (await (await page.request.get(`${API}/api/v1/events/${ev.id}/guests`, { headers })).json()) as { id: string; allergies: string; table_number: number }[];
  expect(rows.find((r) => r.id === ev.rows["Mateo Aréchiga"])).toMatchObject({ allergies: "Nuez", table_number: 12 });

  await edit.click();
  await dialog.getByLabel(/Alergias/).fill("Vegetariano");
  expect((await page.request.patch(guest, { headers, data: { allergies: "Nuez y mariscos" } })).ok()).toBeTruthy();
  await dialog.getByRole("button", { name: /Guardar/ }).click();
  await expect(dialog.getByRole("alert")).toContainText("cambió mientras la editabas");
  await expect(dialog.getByLabel(/Alergias/)).toHaveValue("Nuez y mariscos");

  const decline = dialog.getByRole("button", { name: "No asistirá" });
  await expect(decline).toBeEnabled();
  await dialog.getByLabel(/^Grupo/).fill("Otro grupo");
  await expect(decline).toBeDisabled(); // confirmar o declinar no se lleva por delante lo escrito
});

test("B02: nada se pierde si la red traga la respuesta, si se recarga enseguida o si se sale sin guardar", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const ev = await withGuests(page, headers, salonDay(153), "Salón Gran Imperial");
  const status = page.getByTestId("b02-guardado");
  const count = page.getByTestId("b02-contadores");
  const round = page.getByRole("button", { name: "Agregar mesa: Redonda" });
  await page.goto(`/eventos/${ev.id}/croquis`);
  await expect(status).toHaveText("Todo guardado");

  let lost = false;
  await page.route("**/layout", async (r) => {
    if (r.request().method() !== "PUT" || lost) return r.continue();
    lost = true;
    await r.fetch(); // el servidor lo guarda, pero la respuesta no llega
    await r.abort();
  });
  await round.click();
  await expect(status).toHaveText("Sin guardar");
  await page.getByRole("button", { name: "Agregar: Escenario" }).click();
  await expect(status).toHaveText("Todo guardado", { timeout: 10_000 });
  await expect(page.getByText(/Alguien más/)).toHaveCount(0);
  await expect(page.getByLabel("Ver la ficha de").locator("option")).toHaveText(["Elige una mesa o elemento", /^Mesa/, "Escenario"]);
  await page.unroute("**/layout");

  await round.click();
  await page.reload();
  await expect(count).toContainText("2 mesas montadas");

  // deshacer algo que el servidor ya guardó, aunque su respuesta no llegara
  lost = false;
  await page.route("**/layout", async (r) => {
    if (r.request().method() !== "PUT" || lost) return r.continue();
    lost = true;
    await r.fetch();
    await r.abort();
  });
  await round.click();
  await expect(status).toHaveText("Sin guardar");
  await page.getByRole("button", { name: "Deshacer" }).click();
  await expect(status).toHaveText("Todo guardado", { timeout: 10_000 });
  await page.unroute("**/layout");
  await page.reload();
  await expect(count).toContainText("2 mesas montadas");

  // con la red lenta, salir a medio guardado y volver no es «alguien más»
  await page.route("**/layout", async (r) => { if (r.request().method() === "PUT") await new Promise((done) => setTimeout(done, 700)); await r.continue(); });
  await page.getByRole("button", { name: "Agregar: Barra" }).click();
  await expect(status).toHaveText("Guardando…");
  await page.waitForTimeout(600); // el primero ya va en camino
  await page.getByRole("button", { name: "Agregar: Entrada" }).click();
  await page.getByRole("navigation", { name: "Ruta" }).getByRole("link", { name: "Eventos" }).click();
  await expect(page).toHaveURL(/\/eventos$/);
  await page.goBack();
  await expect(count).toBeVisible();
  await page.getByRole("button", { name: "Agregar: Pista de baile" }).click();
  await page.waitForTimeout(1_500);
  await expect(status).toHaveText("Todo guardado", { timeout: 10_000 });
  await expect(page.getByText(/Alguien más/)).toHaveCount(0);
  await expect(page.getByLabel("Ver la ficha de").locator("option")).toHaveCount(1 + 2 + 4);
  await page.unroute("**/layout");

  await page.route("**/seating", (r) => r.abort());
  await page.getByLabel("Ver la ficha de").selectOption({ index: 1 });
  await page.getByRole("button", { name: /^Sentar a/ }).first().click();
  await expect(page.getByText(/No se pudo cambiar a los invitados de mesa/)).toBeVisible();
  await page.unroute("**/seating");

  await page.route("**/layout", (r) => (r.request().method() === "PUT" ? r.abort() : r.continue()));
  await round.click();
  await expect(status).toHaveText("Sin guardar");
  await page.getByRole("button", { name: "Cerrar sesión" }).click();
  await page.getByRole("alertdialog", { name: "Hay cambios sin guardar" }).getByRole("button", { name: "Cancelar" }).click();
  const out = page.getByRole("navigation", { name: "Ruta" }).getByRole("link", { name: "Eventos" });
  await out.click();
  const ask = page.getByRole("alertdialog", { name: "Hay cambios sin guardar" });
  await ask.getByRole("button", { name: "Cancelar" }).click();
  await out.click();
  await ask.getByRole("button", { name: "Salir" }).click();
  await expect(page).toHaveURL(/\/eventos$/);
  await page.unroute("**/layout");
  await page.goto(`/eventos/${ev.id}/croquis`);
  await expect(count).toContainText("3 mesas montadas");
  await expect(status).toHaveText("Todo guardado");
});

test("Trabajador: el salón lo da de alta, solo entra a la app de recepción, ve el evento de hoy y anula una entrada sin internet", async ({ page, browser }) => {
  test.setTimeout(180_000);
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const worker = { email: `puerta-${uniq()}@salon.example`.toLowerCase(), password: "puerta-2026" };
  await page.goto("/reglas");
  await page.getByRole("tab", { name: "Invitados y recepción" }).click();
  const team = page.getByRole("region", { name: "Trabajadores de recepción" });
  const add = team.getByRole("form", { name: "Agregar trabajador" });
  await add.getByLabel("Nombre").fill("Recepción jardín");
  await add.getByLabel("Correo para entrar").fill(worker.email);
  await add.getByLabel("Contraseña").fill(worker.password);
  await add.getByRole("button", { name: "Agregar trabajador" }).click();
  await expect(team.getByRole("status")).toContainText("ya puede entrar a la app de recepción");
  await page.screenshot({ path: `${SHOTS}/A07-trabajadores.png` });

  const outside = await browser.newContext({ locale: "es-MX" });
  const portal = await outside.newPage();
  await portal.goto("/login");
  await portal.getByLabel("Correo").fill(worker.email);
  await portal.getByLabel("Contraseña").fill(worker.password);
  await portal.getByRole("button", { name: "Entrar" }).click();
  await expect(portal.getByText("Esta cuenta es para la app de recepción")).toBeVisible();
  await portal.goto("/dashboard");
  await expect(portal).toHaveURL(/\/login/);
  await outside.close();

  const { ev, lopez, phone, door, show } = await atTheDoor(page, browser, headers, worker);
  await phone.setOffline(true);
  await show(lopez);
  await door.getByRole("button", { name: "Registrar 4 personas" }).click({ timeout: 20_000 });
  await expect(door.getByText("ACCESO REGISTRADO · 4 DE 4")).toBeVisible();
  await show(null);
  await door.getByRole("button", { name: "Anular esta entrada de Familia López" }).click();
  await expect(door.getByText(/¿Anular la entrada de 4 personas de las \d\d:\d\d\?/)).toBeVisible();
  await door.screenshot({ path: `${SHOTS}/D02-anular.png` });
  const settle = () => door.waitForTimeout(500); // la app ignora el segundo toque de un doble toque
  await settle();
  await door.getByRole("button", { name: "Sí, anular" }).click();
  await expect(door.getByTestId("resultado-VOIDED")).toContainText("Entrada anulada");
  await settle();
  await door.getByRole("button", { name: "Siguiente invitado" }).click();
  await expect(door.getByTestId("conexion")).toContainText("1 entrada y 1 anulación por sincronizar");
  await expect(door.getByTestId("llegadas")).toHaveText("0 / 4 confirmados");

  // El mismo pase vuelve a tener sus lugares; Mateo entra a mano, se anula desde la lista y vuelve a entrar
  await show(lopez);
  await door.getByRole("button", { name: "Uno menos" }).click({ timeout: 20_000 });
  await door.getByRole("button", { name: "Registrar 3 personas" }).click();
  await show(null);
  await settle(); // el lector puede traer todavía el último cuadro con el pase
  await door.getByRole("button", { name: "Siguiente invitado" }).click();
  await door.getByRole("button", { name: "Buscar por nombre" }).last().click();
  const mateo = door.getByTestId("fila").filter({ hasText: "Mateo Aréchiga" });
  const enter = async () => {
    await mateo.getByRole("button", { name: /Registrar entrada manual/ }).click();
    await door.getByRole("button", { name: "Registrar 1 persona" }).click();
    await door.getByRole("button", { name: "Siguiente invitado" }).click();
  };
  await enter();
  await mateo.getByRole("button", { name: /Anular última entrada/ }).click();
  await door.screenshot({ path: `${SHOTS}/D03-anular.png` });
  await settle();
  await mateo.getByRole("button", { name: "Sí, anular" }).click();
  await expect(mateo).toContainText("Sin confirmar");
  await enter();
  await expect(door.getByTestId("total-Llegaron")).toHaveText("4");
  await phone.setOffline(false);
  await expect(door.getByTestId("conexion")).toContainText("Última sincronización", { timeout: 25_000 });
  await phone.close();

  await page.goto(`/eventos/${ev.id}`);
  await expect(page.getByTestId("b01-llegadas")).toHaveText("4");
  await expect(page.getByTestId("b01-confirmados")).toHaveText("5");
  await page.goto(`/eventos/${ev.id}/invitados`);
  await expect(page.getByTestId("guest-row").filter({ hasText: "Mateo Aréchiga" })).toContainText("Confirmado en la puerta");

  await page.goto("/reglas");
  await page.getByRole("tab", { name: "Invitados y recepción" }).click();
  await team.getByTestId("trabajador").filter({ hasText: worker.email }).getByRole("button", { name: "Quitar a Recepción jardín" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Quitar" }).click();
  await expect(team.getByText(worker.email)).toHaveCount(0);
});

test("Mesa cambiada antes del evento: reenviar el pase es opcional, y el salón decide pases máximos y aviso de aforo", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  await page.goto("/simulador-whatsapp");
  await expect(page.getByRole("heading", { name: "Simulador de WhatsApp" })).toBeVisible();
  const ev = await withGuests(page, headers, salonDay(154), "Salón Gran Imperial");
  const PHONE = "81 5550 1001";
  let before = await passes(page, headers, PHONE);
  expect((await page.request.post(`${API}/api/v1/events/${ev.id}/guests/${ev.rows["Familia López"]}/rsvp`, { headers, data: { action: "CONFIRM", dish: "RES" } })).ok()).toBeTruthy();
  await passImage(page, headers, PHONE, before);

  const move = async (table: string) => {
    await page.getByRole("button", { name: "Editar a Familia López" }).click();
    await page.getByLabel("Mesa", { exact: true }).fill(table);
    await page.getByRole("button", { name: "Guardar cambios" }).click();
  };
  await page.goto(`/eventos/${ev.id}/invitados`);
  await move("5");
  await expect(page.getByText("Familia López ahora está en la mesa 5, pero su pase dice otra mesa.")).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/B03-reenviar-pase.png` });
  await page.getByRole("button", { name: "Ahora no" }).click();

  await page.goto(`/eventos/${ev.id}`);
  const row = page.getByTestId("b01-mesa-anterior");
  await expect(row).toContainText("su pase dice mesa 8, ahora es la 5");
  await page.screenshot({ path: `${SHOTS}/B01-mesa-anterior.png` });
  before = await passes(page, headers, PHONE);
  let sends = 0;
  page.on("request", (r) => { if (r.method() === "POST" && r.url().endsWith("/pass")) sends++; });
  await row.getByRole("button", { name: "Reenviar pase a Familia López" }).dblclick(); // un doble toque cobra un solo mensaje
  await expect(row).toHaveCount(0);
  await passImage(page, headers, PHONE, before);
  expect(sends).toBe(1);

  // Reglas del salón
  const limit = async (max: string, warn: boolean) => {
    await page.goto("/reglas");
    await page.getByRole("tab", { name: "Invitados y recepción" }).click();
    await page.getByLabel("Máximo de pases por invitación").fill(max);
    await page.getByLabel(/Avisar al subir la lista/).setChecked(warn);
    await page.getByRole("button", { name: "Guardar cambios" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Reglas guardadas" })).toBeVisible();
  };
  await limit("3", false);
  await page.goto(`/eventos/${ev.id}/invitados`);
  await page.getByRole("button", { name: "Editar a Mateo Aréchiga" }).click();
  await page.getByLabel("Pases", { exact: true }).fill("4");
  await page.getByRole("button", { name: "Guardar cambios" }).click();
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText("3");
  await limit("20", true);
});
