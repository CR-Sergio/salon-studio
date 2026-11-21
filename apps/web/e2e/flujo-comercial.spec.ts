// Sprint 4 · Operativo §2.2-§2.3: cotización → enviar → apartar → aceptar → anticipo → evento (lead WON) → dashboard A01
import { expect, test } from "@playwright/test";
import { ADMIN, loginAs } from "./helpers";

test("ciclo comercial completo hasta el evento confirmado y el dashboard", async ({ page }) => {
  await loginAs(page, ADMIN);
  await page.goto("/crm");
  await page.getByRole("link", { name: "Valeria Ramos & Mateo Ruiz" }).click();
  await expect(page.getByRole("button", { name: "Registrar anticipo" })).toBeDisabled(); // sin cotización aceptada
  await page.getByRole("region", { name: "Cotizaciones vinculadas" }).getByRole("button", { name: "+ Nueva cotización" }).click();
  await expect(page.getByRole("heading", { name: /^Cotización COT-\d{4}$/ })).toBeVisible();

  // concepto y recinto (Valeria: 250 invitados, 20/03/2027)
  const desglose = page.getByRole("region", { name: "Desglose de conceptos" });
  await desglose.getByRole("button", { name: "Agregar concepto del catálogo" }).click();
  await desglose.getByLabel("Insumo del catálogo").selectOption({ label: "Renta exclusiva Salón Gran Imperial & Jardines · $120,000.00 MXN evento" });
  await desglose.getByRole("button", { name: "Agregar", exact: true }).click();
  await expect(page.getByTestId("quotation-total")).toHaveText("$139,200.00 MXN"); // 120,000 + IVA 16%

  // PDF: descarga si la API tiene Pango (Docker); en Windows sin GTK, mensaje claro (503)
  const [result] = await Promise.all([
    Promise.race([
      page.waitForEvent("download").then((d) => d.suggestedFilename()),
      page.getByRole("status").filter({ hasText: "motor de PDF" }).waitFor().then(() => "sin-motor-pdf"),
    ]),
    page.getByRole("button", { name: "Descargar PDF" }).click(),
  ]);
  expect(result).toMatch(/^(COT-\d{4}\.pdf|sin-motor-pdf)$/);

  // enviar: congela y fija vigencia
  await page.getByRole("button", { name: "Enviar propuesta al cliente" }).click();
  await expect(page.getByText("Enviada", { exact: true })).toBeVisible();
  await expect(desglose.getByRole("button", { name: "Agregar concepto del catálogo" })).toHaveCount(0); // ya no se edita

  // apartar la fecha 48 h
  const resumen = page.getByRole("region", { name: "Resumen de cotización" });
  await resumen.getByRole("button", { name: "Apartar fecha sin anticipo" }).click();
  await expect(resumen).toContainText("Fecha apartada hasta el");

  // aceptación y anticipo (30% de 139,200 = 41,760)
  await resumen.getByRole("button", { name: "Registrar aceptación del cliente" }).click();
  await expect(page.getByText("Aceptada", { exact: true })).toBeVisible();
  const pagos = page.getByRole("form", { name: "Registrar pago" });
  await expect(pagos.getByLabel("Monto (MXN)")).toHaveValue("41760.00");
  await pagos.getByLabel("Nota").fill("Transferencia");
  await pagos.getByRole("button", { name: "Registrar" }).click();
  await expect(resumen).toContainText("Evento confirmado: la fecha quedó bloqueada");
  await expect(page.getByRole("region", { name: "Esquema de pagos" })).toContainText("Anticipo · Transferencia");

  // el lead quedó WON: ficha y Kanban
  await page.getByRole("link", { name: "Valeria Ramos & Mateo Ruiz" }).click();
  await expect(page.getByLabel("Etapa:")).toHaveValue("WON");
  await expect(page.getByRole("region", { name: "Bitácora de actividad" })).toContainText("Anticipo cubierto: evento confirmado");
  await page.goto("/crm");
  await expect(page.getByRole("region", { name: "Ganado" })).toContainText("Valeria Ramos & Mateo Ruiz");

  // dashboard A01
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: /^(Buenos días|Buenas tardes|Buenas noches), Mariana\.$/ })).toBeVisible();
  await expect(page.getByRole("region", { name: "Próximos eventos" })).toContainText("Valeria Ramos & Mateo Ruiz");
  await expect(page.getByRole("region", { name: "Ingresos por anticipos" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Pagos vencidos o próximos" })).toBeVisible();
  // navegar al mes del evento: aparece en "Eventos del mes"
  const mes = page.getByRole("group", { name: "Mes" });
  while (!(await mes.textContent())?.includes("Marzo 2027")) await mes.getByRole("button", { name: "Mes siguiente" }).click();
  await expect(page.getByRole("region", { name: "Eventos del mes" })).toContainText("boda");
});

test("una fecha con evento confirmado no se puede apartar para otro lead", async ({ page }) => {
  await loginAs(page, ADMIN);
  // Camila (COT-0001) es el 20/03/2027 en el mismo salón que el evento de Valeria de la prueba anterior
  await page.goto("/cotizador");
  await page.getByRole("link", { name: "COT-0001" }).click();
  // Desde el hueco 8 (21/11/2026) A06 avisa antes de intentar: sin botón de apartar y con la alerta de fecha tomada
  const resumen = page.getByRole("region", { name: "Resumen de cotización" });
  await expect(resumen.getByRole("alert")).toContainText("La fecha está apartada para otro prospecto");
  await expect(resumen.getByRole("button", { name: "Apartar fecha sin anticipo" })).toHaveCount(0);
});
