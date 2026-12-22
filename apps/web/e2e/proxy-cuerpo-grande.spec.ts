// SRS §5 POST /locations/{id}/photos · el proxy de Next (DEC 12/11/2026) debe dejar pasar completas las fotos de hasta 25 MB
import { expect, test } from "@playwright/test";
import { ADMIN, loginAs } from "./helpers";

test("una foto de 18 MB atraviesa el proxy completa y la API la valida sin colgarse", async ({ page }) => {
  const headers = { Authorization: `Bearer ${await loginAs(page, ADMIN)}` };
  const locations: { id: string }[] = await (await page.request.get("/api/v1/locations", { headers })).json();
  const res = await page.request.post(`/api/v1/locations/${locations[0].id}/photos`, {
    headers,
    multipart: { area_type: "MESAS", file: { name: "pesada.jpg", mimeType: "image/jpeg", buffer: Buffer.alloc(18 * 2 ** 20, 1) } },
    timeout: 20_000,
  });
  expect(res.status()).toBe(422);
});
