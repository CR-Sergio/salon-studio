// Fase 4 (SRS §6; FASE4_DISENO): B02 croquis a escala y puerta con pase QR. El pase es la imagen real que salió por WhatsApp:
// se pone frente a la cámara de la app de recepción (apps/mobile), que lo valida sin internet.
import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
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

/** La imagen del pase que recibió el invitado por WhatsApp (simulador). */
async function passImage(page: Page, headers: Headers, phone: string): Promise<string> {
  type Msg = { direction: string; body: unknown };
  let url = "";
  await expect(async () => {
    const { messages } = (await (await page.request.get(`${API}/api/v1/whatsapp/simulator/messages?phone=${encodeURIComponent(phone)}`, { headers })).json()) as { messages: Msg[] };
    url = JSON.stringify(messages.filter((m) => m.direction === "OUT")).match(/https?:[^"]+passes[^"]+/)?.at(-1) ?? "";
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

test("Puerta: el pase de WhatsApp se valida sin internet, admite N personas y al volver la red llega al panel y al cierre", async ({ page, browser }) => {
  test.setTimeout(150_000);
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  await page.goto("/simulador-whatsapp"); // crea el canal simulado
  await expect(page.getByRole("heading", { name: "Simulador de WhatsApp" })).toBeVisible();
  const place = `Terraza ${uniq()}`; // recinto propio: los del seed ya pueden tener un evento hoy (sprint11b)
  expect((await page.request.post(`${API}/api/v1/locations`, { headers, data: { name: place, banquet_capacity: 120 } })).status()).toBe(201);
  const ev = await withGuests(page, headers, salonDay(), place);
  const confirm = async (name: string, dish: string) =>
    expect((await page.request.post(`${API}/api/v1/events/${ev.id}/guests/${ev.rows[name]}/rsvp`, { headers, data: { action: "CONFIRM", dish } })).ok()).toBeTruthy();
  await confirm("Familia López", "RES");
  const lopez = await passImage(page, headers, "81 5550 1001");

  const phone = await browser.newContext({ viewport: { width: 390, height: 844 }, locale: "es-MX", permissions: ["camera"] });
  const door = await phone.newPage();
  const show = await fakeCamera(door);
  await door.goto(DOOR);
  await door.getByLabel("Correo").fill(ADMIN);
  await door.getByLabel("Contraseña").fill(PASSWORD);
  await door.getByRole("button", { name: "Entrar" }).click();
  await expect(door.getByRole("radio").first()).toContainText("Hoy"); // el evento de hoy va primero
  const decoder = door.waitForResponse(/\.wasm$/); // en el navegador el lector de QR se baja aparte; en el teléfono viene en la app
  await door.getByRole("button", { name: "Abrir la puerta" }).click();
  await expect(door.getByTestId("conexion")).toContainText("En línea");
  await expect(door.getByTestId("llegadas")).toHaveText("0 / 4 confirmados");
  const allow = door.getByRole("button", { name: "Permitir la cámara" });
  if (await allow.isVisible()) await allow.click();
  await decoder;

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
  await expect(door.getByTestId("total-Llegaron")).toHaveText("4");
  await expect(door.getByTestId("total-Sin confirmar")).toHaveText("1");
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
