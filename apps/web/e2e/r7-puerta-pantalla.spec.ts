// Operativo §2.5, FASE4_DISENO §5 (D01, D03): en un teléfono chico, o con el teclado abierto, la app de recepción deja a la
// vista lo que se necesita en la puerta; y solo declara el permiso que usa (la cámara).
import { execSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { expect, type Locator, type Page, test } from "@playwright/test";
import { ADMIN, API, confirmedEvent, DOOR, loginAs, PASSWORD, salonDay, uniq } from "./helpers";

async function openDoor(page: Page) {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const place = `Terraza ${uniq()}`;
  expect((await page.request.post(`${API}/api/v1/locations`, { headers, data: { name: place, banquet_capacity: 120 } })).status()).toBe(201);
  const ev = await confirmedEvent(page, headers, salonDay(), place);
  const file = { name: "invitados.xlsx", mimeType: "application/octet-stream", buffer: fs.readFileSync(path.resolve(__dirname, "fixtures/invitados-rsvp.xlsx")) };
  expect((await page.request.post(`${API}/api/v1/events/${ev.id}/guests/import`, { headers, multipart: { file } })).status()).toBe(201);

  await page.goto(DOOR);
  await page.getByLabel("Correo").fill(ADMIN);
  await page.getByLabel("Contraseña").fill(PASSWORD);
  await page.getByRole("button", { name: "Entrar" }).click();
  await page.getByRole("radio").filter({ hasText: place }).click();
  await page.getByRole("button", { name: "Abrir la puerta" }).click();
  await expect(page.getByTestId("llegadas")).toBeVisible();
}

/** Lo que queda debajo de la barra de pestañas no se ve. */
async function aboveTabs(page: Page, what: Locator) {
  await expect(async () => {
    const [box, tabs] = [(await what.boundingBox())!, (await page.getByRole("tablist").boundingBox())!];
    expect(box.y).toBeGreaterThanOrEqual(0);
    expect(box.y + box.height).toBeLessThanOrEqual(tabs.y);
  }).toPass({ timeout: 3_000 });
}

test("D01 a 360x640: «Buscar por nombre», «Linterna» y el visor se ven sin deslizar", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await openDoor(page);
  await aboveTabs(page, page.getByRole("button", { name: "Buscar por nombre" }));
  await aboveTabs(page, page.getByRole("button", { name: "Linterna" }));
  await aboveTabs(page, page.getByTestId("visor"));
});

test("D03 con el teclado abierto (390x508): la coincidencia se ve mientras se escribe", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openDoor(page);
  await page.getByRole("button", { name: "Buscar por nombre" }).click();
  await page.setViewportSize({ width: 390, height: 508 });
  await page.getByLabel("Buscar por nombre, grupo o mesa").pressSequentially("arechiga");
  const row = page.getByTestId("fila");
  await expect(row).toHaveCount(1);
  await aboveTabs(page, row.getByText("Mateo Aréchiga", { exact: true }));
  await aboveTabs(page, row.getByText("MESA", { exact: true }));
  await page.getByRole("button", { name: "Borrar la búsqueda" }).click();
  await expect(page.getByTestId("total-Llegaron")).toBeVisible();

  // con un filtro puesto, la búsqueda no lo esconde: si no, «Nadie coincide» no tendría explicación
  await page.getByRole("button", { name: /^Llegaron \d/ }).click();
  await page.getByLabel("Buscar por nombre, grupo o mesa").fill("arechiga");
  await expect(page.getByRole("button", { name: /^Llegaron \d/ })).toBeVisible();
});

test("La app de recepción solo declara el permiso de la cámara", () => {
  const out = execSync("npx expo config --type introspect --json", { cwd: path.resolve(__dirname, "../../mobile"), env: { ...process.env, EXPO_OFFLINE: "1", EXPO_NO_TELEMETRY: "1" } });
  const plist = JSON.parse(out.toString()).ios.infoPlist as Record<string, unknown>;
  expect(Object.keys(plist).filter((k) => k.endsWith("UsageDescription"))).toEqual(["NSCameraUsageDescription"]);
});
