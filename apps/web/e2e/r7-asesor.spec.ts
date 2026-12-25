// Issue #115 · PLAN_FASE3 §3: el salón se entera de quién espera a una persona y qué mensaje quedó sin respuesta
import { expect, test } from "@playwright/test";
import { leadByPhone, loginAs, openSimulator, SALES, uniq } from "./helpers";

test("pedir un asesor marca el Kanban, el Dashboard y un mensaje sin respuesta se ve en la ficha", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, SALES)}` };
  const id = uniq();
  const phone = `+52 81 3${id}`;
  const name = `Pide${id}`;
  const { say, conversation } = await openSimulator(page, phone, name);
  await say("Hola, quiero hablar con un asesor");
  await expect(conversation).toContainText("Te comunico con un asesor");
  const lead = await leadByPhone(page, headers, phone);

  await page.goto("/crm");
  await expect(page.getByRole("article").filter({ hasText: name })).toContainText("Espera asesor");
  await page.goto("/dashboard");
  const alerts = page.getByRole("region", { name: "Clientes que esperan asesor" });
  await alerts.getByRole("link", { name: new RegExp(name) }).click();
  await expect(page).toHaveURL(new RegExp(`/crm/${lead.id}$`));

  // El cupo agotado deja el entrante como SKIPPED: aquí se simula solo ese estado
  await page.route("**/conversation", async (route) => {
    const json = await (await route.fetch()).json();
    for (const m of json.messages) if (m.sender === "CONTACT") m.status = "SKIPPED";
    await route.fulfill({ json });
  });
  await page.reload();
  const chat = page.getByRole("region", { name: "Conversación de WhatsApp" });
  await expect(chat.locator('[data-sender="CONTACT"]')).toContainText("Sin respuesta: contéstale tú");
  await chat.getByRole("textbox", { name: "Mensaje para el cliente" }).fill("Hola, soy Carlos");
  await chat.getByRole("button", { name: "Enviar" }).click();
  await expect(chat.locator('[data-sender="AGENT"]')).toContainText("Hola, soy Carlos");
  await expect(chat).not.toContainText("Sin respuesta");

  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: /Buen/ })).toBeVisible();
  await expect(page.getByRole("region", { name: "Próximos eventos" })).toBeVisible();
  await expect(page.getByRole("link", { name: new RegExp(name) })).toHaveCount(0);
});
