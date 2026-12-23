// Autoprueba de «Pegar lista de Excel» (DEC 23/12/2026): `npm run check:format`.
import assert from "node:assert/strict";
import { planPrices, type PriceRow } from "./price-list.ts";

const words = {
  categories: { BANQUETE: "Banquete", BEBIDAS: "Bebidas", SILLERIA_MOBILIARIO: "Sillería y mobiliario" },
  units: { POR_EVENTO: "por evento", POR_PERSONA: "por persona", POR_PIEZA: "por pieza" },
};
const item = (key: string, item_name: string, sku: string, unit_price = "", more: Partial<PriceRow> = {}): PriceRow => ({
  key, item_name, sku, unit_price, category: "BANQUETE", charge_unit: "POR_PERSONA", available_in_quoter: Number(unit_price) > 0, ...more,
});
let n = 0;
const run = (text: string, catalog: PriceRow[] = []) => planPrices(text, catalog, words, () => `k${++n}`);
const lines = (text: string, catalog?: PriceRow[]) => run(text, catalog).results.map((r) => (r.ok ? [r.action, r.row.item_name, r.row.unit_price] : ["error", r.why]));

// Tabuladores (lo que copia Excel), con y sin encabezado, precios con $ y miles
assert.deepEqual(lines("Banquete premium\t$1,250.50\nBarra libre\t420"), [["new", "Banquete premium", "1250.5"], ["new", "Barra libre", "420"]]);
assert.deepEqual(lines("Precio\tConcepto\n$ 1,250\tCena"), [["new", "Cena", "1250"]]);
// Comas: el separador de miles no parte la columna, y las comillas de un CSV se respetan
assert.deepEqual(lines("Banquete premium, $1,250.50\n\"Mesa, redonda\",\"$2,000\"\nSilla,35,por pieza"), [
  ["new", "Banquete premium", "1250.5"], ["new", "Mesa, redonda", "2000"], ["new", "Silla", "35"],
]);
// Unidad, categoría y SKU opcionales; en blanco toman el valor de siempre
const full = run("nombre\tprecio\tunidad\tcategoría\tsku\nSilla Tiffany\t45\tPieza\tSillería y mobiliario\tSIL-9\nAgua\t30").results;
assert.ok(full[0].ok && full[1].ok);
assert.deepEqual([full[0].row.charge_unit, full[0].row.category, full[0].row.sku], ["POR_PIEZA", "SILLERIA_MOBILIARIO", "SIL-9"]);
assert.deepEqual([full[1].row.charge_unit, full[1].row.category, full[1].row.available_in_quoter], ["POR_EVENTO", "BANQUETE", true]);
// Lo que no se entiende se señala con su renglón y no entra
assert.deepEqual(lines("Cena\t12,50\nSin precio\n\t100\nCoctel\t90\tpor litro\nPostre\t0"), [
  ["error", "No se entiende el precio «12,50»"], ["error", "Falta el precio"], ["error", "Falta el nombre"],
  ["error", "No se entiende la unidad «por litro»"], ["error", "El precio debe ser mayor a 0"],
]);
assert.equal(run("Cena\t12,50\n\nPostre\t50").results[1].line, 3);
// Lo que ya existe (por nombre o SKU) solo cambia de precio y entra al cotizador
const before = [item("a", "Menú 3 tiempos", "BAN-001"), item("b", "Barra libre", "BEB-001", "400", { available_in_quoter: false })];
const done = run("menu 3 TIEMPOS\t780\nOtro nombre\t450\t\t\tbeb-001", before);
assert.deepEqual(done.results.map((r) => r.ok && r.action), ["update", "update"]);
assert.deepEqual(done.catalog.map((i) => [i.key, i.item_name, i.unit_price, i.available_in_quoter]), [["a", "Menú 3 tiempos", "780", true], ["b", "Barra libre", "450", false]]);
// Repetido dentro de la misma lista: un solo concepto con el último precio
assert.deepEqual(run("Flan\t50\nFlan\t60").catalog.map((i) => [i.item_name, i.unit_price]), [["Flan", "60"]]);
// Celdas de Excel con salto de línea o comillas
assert.deepEqual(lines('"Menú 5 tiempos\ncon postre"\t950\tpor persona\n"Mesa 10"" vidrio"\t80'), [["new", "Menú 5 tiempos con postre", "950"], ["new", 'Mesa 10" vidrio', "80"]]);
assert.equal(run('"A\nB"\t1\nC\tx').results[1].line, 3);
assert.deepEqual(lines('Mantel 60"\t45'), [["new", 'Mantel 60"', "45"]]);
// Con «Costo» y «Precio» vale el de venta, en cualquier orden
assert.deepEqual(lines("Concepto\tCosto\tPrecio\nMesa imperial\t300\t750"), [["new", "Mesa imperial", "750"]]);
// Mismo nombre con otro SKU es otro producto; el de la plantilla sin precio toma el SKU de la lista
assert.deepEqual(run("Silla\t45\t\t\tST-B\nSilla\t60\t\t\tST-D").catalog.map((i) => [i.sku, i.unit_price]), [["ST-B", "45"], ["ST-D", "60"]]);
assert.deepEqual(run("Silla\t45\t\t\tST-B", [item("a", "Silla", "SIL-001")]).catalog.map((i) => [i.key, i.sku, i.unit_price]), [["a", "ST-B", "45"]]);
// SKU automático que no choca con los que hay
const auto = run("Uno\t1\nDos\t2", [item("a", "X", "NVO-1", "5")]).catalog.map((i) => i.sku);
assert.deepEqual(auto, ["NVO-1", "NVO-2", "NVO-3"]);
// Un concepto marcado para quitar vuelve en vez de repetir su SKU
const back = run("Flan\t70", [item("a", "Flan", "POS-1", "50", { archived: true })]).catalog;
assert.deepEqual(back.map((i) => [i.sku, i.unit_price, i.archived]), [["POS-1", "70", false]]);
// La clave de un concepto de la plantilla sin precio no le pone el precio de otro producto; con la unidad de la lista sí entra
const seeded = [item("a", "Barra libre nacional", "BEB-001", "", { id: "1" })];
assert.deepEqual(run("Agua fresca\t85\tpza\t\tBEB-001", seeded).catalog.map((i) => [i.item_name, i.sku, i.unit_price, i.charge_unit]), [
  ["Barra libre nacional", "BEB-001", "", "POR_PERSONA"], ["Agua fresca", "NVO-1", "85", "POR_PIEZA"],
]);
assert.deepEqual(run("Barra libre nacional\t18000\tpor evento\tBebidas", seeded).catalog.map((i) => [i.unit_price, i.charge_unit, i.category]), [["18000", "POR_EVENTO", "BEBIDAS"]]);
// De varias columnas de dinero, el precio de venta sin IVA
assert.deepEqual(lines("Concepto\tPrecio costo\tPrecio venta\nCarpa\t3000\t7500"), [["new", "Carpa", "7500"]]);
assert.deepEqual(lines("Concepto\tPrecio con IVA\tPrecio sin IVA\nCarpa\t116\t100"), [["new", "Carpa", "100"]]);
for (const [cost, sale] of [["Costo", "Venta"], ["P. compra", "P. venta"], ["Precio c/IVA", "Precio s/IVA"], ["Precio con I.V.A.", "Precio sin I.V.A."], ["Compra", "PVP"]])
  assert.deepEqual(lines(`Concepto\t${cost}\t${sale}\nCarpa\t3000\t7500`), [["new", "Carpa", "7500"]], sale);
// Pegar otra vez la misma lista actualiza, aunque su clave sea la de otro concepto; y dos claves cruzadas no se pisan
const twice = run("Agua fresca\t85\tpza\t\tBEB-001", seeded).catalog;
assert.deepEqual(run("Agua fresca\t95\tpza\t\tBEB-001", twice).catalog.map((i) => [i.item_name, i.unit_price]), [["Barra libre nacional", ""], ["Agua fresca", "95"]]);
const crossed = [item("a", "Silla", "SIL-001", "", { id: "1" }), item("b", "Mantel", "MAN-001", "", { id: "2" })];
assert.deepEqual(run("Mantel\t45\t\t\tSIL-001\nSilla\t900\t\t\tMAN-001", crossed).catalog.map((i) => [i.item_name, i.sku, i.unit_price]), [["Silla", "SIL-001", "900"], ["Mantel", "MAN-001", "45"]]);
console.log("price-list: ok");
