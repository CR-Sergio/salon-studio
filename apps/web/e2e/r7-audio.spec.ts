import { expect, test } from "@playwright/test";
import { ADMIN, API, loginAs } from "./helpers";

// #116 · A03: el vendedor ve qué llegó por WhatsApp y el texto que lo acompaña (PLAN_FASE3 §3)
test("la conversación dice si llegó foto, audio o documento", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const leads = await (await page.request.get(`${API}/api/v1/crm/leads`, { headers })).json();
  const bodies = [{ unsupported: "image", text: "Mi comprobante" }, { unsupported: "audio" }, { unsupported: "document" }];
  const messages = bodies.map((body, i) => ({ id: `m${i}`, direction: "IN", sender: "CONTACT", agent_name: null, kind: body.unsupported, body,
    status: "DONE", created_at: "2026-12-01T18:00:00Z" }));
  await page.route("**/conversation", (route) => route.fulfill({ json: { mode: "BOT", contact_name: "Ana", messages } }));
  await page.goto(`/crm/${(leads.items ?? leads)[0].id}`);
  const chat = page.getByRole("region", { name: "Conversación de WhatsApp" });
  for (const text of ["Foto recibida: Mi comprobante", "Audio recibido", "Documento recibido"]) await expect(chat.getByText(text)).toBeVisible();
});
