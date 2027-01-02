// B04 · lo que la propuesta en línea le dice al cliente, y el aviso de A06 (issue #104; Operativo §2.3)
import { expect, test } from "@playwright/test";
import { API, SALES, loginAs } from "./helpers";

const base = {
  tenant: "Salón Studio", timezone: "America/Mexico_City", folio: "COT-0009", status: "SENT", valid_until: "2030-01-10", client: "Ana Ruiz",
  brand: { name: "Salón Studio", tagline: null, palette: { primary: "#8a6d1d", soft: "#e9d9a8", ink: "#5c4811", dark: "#1b2338" },
    logo_url: null, contact_phone: null, contact_email: null, website: null, proposal_note: null },
  event_type: null, event_type_label: null, event_date: "2030-03-20", location: "Salón", guests: 100, executive: "Carlos Treviño",
  items: [],
  breakdown: { subtotal: "100.00", discount_amount: "0", discount_source: null, volume_discount: { percentage: "0", amount: "0" },
    coupon_discount: { percentage: "0", amount: "0" }, holiday_surcharge: { applies: false, name: null, percentage: "0", amount: "0" },
    tax: { percentage: "16", amount: "16.00" }, total: "116.00", payments: [{ kind: "DEPOSIT", percentage: "30", amount: "34.80", due_date: null }] },
  accepted_at: null, hold_expires_at: null, hold_hours: 48, event_confirmed: false, event_cancelled: false, date_held_by_other: false,
  date_passed: false, unavailable: false, date_confirmed_elsewhere: false, whatsapp: true,
  cancellation_policy: [], renders: [], payment: { provider: "MANUAL", title: "Pago del anticipo con tu asesor", text: "Instrucciones de pago." },
};

test("la propuesta en línea dice lo que de verdad pasa con la fecha", async ({ page }) => {
  let data: object = base;
  await page.route("**/public/proposals/*", (route) => route.fulfill({ json: data }));
  const open = async (change: object) => {
    data = { ...base, ...change };
    await page.goto("/propuesta/prueba");
    await expect(page.getByRole("heading", { name: "Propuesta para Ana Ruiz" })).toBeVisible();
  };
  const accept = page.getByRole("button", { name: "Aceptar propuesta y apartar la fecha" });

  await open({});
  await expect(page.getByText("Te atiende")).toBeVisible();

  await open({ status: "ACCEPTED" }); // el apartado venció o se liberó
  await expect(page.getByRole("status")).toHaveText(/tu fecha no está apartada en este momento/);

  await open({ unavailable: true });
  await expect(page.getByRole("status")).toContainText("Esta propuesta ya no está disponible. Escribe a tu asesor.");
  await expect(accept).toHaveCount(0);
  await expect(page.getByText("Anticipo para confirmar")).toHaveCount(0);

  await open({ date_confirmed_elsewhere: true });
  await expect(page.getByRole("status")).toContainText("Tu fecha ya está confirmada con otra cotización");
  await expect(accept).toHaveCount(0);

  await open({ status: "ACCEPTED", event_confirmed: true, whatsapp: false });
  await expect(page.getByRole("status")).toContainText("Tu asesor te entrega el acceso");
  await expect(page.getByRole("status")).not.toContainText("WhatsApp");
});

test("el botón fijo lleva a la casilla de términos y aceptar se habilita al marcarla", async ({ page }) => {
  await page.route("**/public/proposals/*", (route) => route.fulfill({ json: base }));
  await page.goto("/propuesta/prueba");
  const accept = page.getByRole("button", { name: "Aceptar propuesta y apartar la fecha" });
  await expect(accept).toBeDisabled();
  await page.getByRole("button", { name: "Ver cómo aceptarla" }).click();
  const terms = page.getByRole("checkbox", { name: /Acepto los términos/ });
  await expect(terms).toBeFocused();
  await expect(terms).toBeInViewport();
  await terms.check();
  await expect(accept).toBeEnabled();
});

test("la propuesta usa el color de la empresa, y el champaña solo con la paleta de fábrica", async ({ page }) => {
  let primary = "#8a1f3d";
  await page.route("**/public/proposals/*", (route) =>
    route.fulfill({ json: { ...base, brand: { ...base.brand, palette: { primary, soft: "#f0c9d3", ink: "#5c1428", dark: "#3b0d1a" } } } }));
  const button = page.getByRole("button", { name: "Aceptar propuesta y apartar la fecha" });
  const champagne = "rgb(242, 207, 143)";

  await page.goto("/propuesta/prueba");
  await expect(button).not.toHaveCSS("background-color", champagne);
  await expect(button).toHaveCSS("color", "rgb(255, 255, 255)");

  primary = "#2036c7";
  await page.reload();
  await expect(button).toHaveCSS("background-color", champagne);
});

test("A06 avisa que la fecha ya está confirmada para este cliente con otra cotización", async ({ page }) => {
  const token = await loginAs(page, SALES);
  const list = await (await page.request.get(`${API}/api/v1/quotations`, { headers: { Authorization: `Bearer ${token}` } })).json();
  const id = list.find((q: { status: string }) => q.status === "SENT").id;
  await page.route(`**/api/v1/quotations/${id}`, async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), date_confirmed_elsewhere: true, hold_expires_at: null, event_id: null } });
  });
  await page.goto(`/cotizador/${id}`);
  const summary = page.getByRole("region", { name: "Resumen de cotización" });
  await expect(summary.getByRole("alert")).toContainText("ya está confirmada para este cliente con otra cotización");
  await expect(summary.getByRole("button", { name: "Apartar fecha sin anticipo" })).toHaveCount(0);
  await expect(summary.getByRole("button", { name: "Registrar aceptación del cliente" })).toHaveCount(0);
});
