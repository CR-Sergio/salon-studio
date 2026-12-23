// DEC 23/12/2026: «Pegar lista de Excel» en el catálogo de una empresa (SRS §4 DECORATION_CATALOG). Funciones puras:
// reciben el texto pegado y el catálogo en borrador y regresan el catálogo nuevo más lo que pasó con cada renglón.
import type { CatalogCategory, ChargeUnit } from "@/lib/api";
import type { CatalogRow } from "@/lib/company-config";

export type PriceRow = CatalogRow & { key: string };
export interface Words {
  categories: Partial<Record<CatalogCategory, string>>;
  units: Partial<Record<ChargeUnit, string>>;
}
export type PriceResult<T extends PriceRow = PriceRow> = { line: number } & (
  | { ok: true; action: "new" | "update"; row: T | PriceRow }
  | { ok: false; why: string; text: string }
);

type Column = "name" | "price" | "unit" | "category" | "sku";
const ORDER: Column[] = ["name", "price", "unit", "category", "sku"];
const HEADERS: Record<Column, RegExp> = {
  name: /^(nombre|concepto|producto|servicio|descripcion)/, price: /^(precio|costo|compra|importe|tarifa|venta|publico|pvp|p venta|p publico|p unitario)/, unit: /^(unidad|se cobra|cobro)/,
  category: /^categoria/, sku: /^(sku|clave|codigo)/,
};

const plain = (v: string) => v.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().replace(/\s+/g, " ").trim();

/** Columnas separadas por comas, con comillas de CSV. «$1,250.50» sin comillas sigue siendo una sola columna. */
function byCommas(line: string): string[] {
  const cells: { text: string; quoted: boolean }[] = [{ text: "", quoted: false }];
  let inside = false;
  for (let i = 0; i < line.length; i++) {
    const cell = cells[cells.length - 1];
    if (line[i] === '"') {
      if (inside && line[i + 1] === '"') cell.text += line[i++];
      else {
        inside = !inside;
        cell.quoted = true;
      }
    } else if (line[i] === "," && !inside) cells.push({ text: "", quoted: false });
    else cell.text += line[i];
  }
  const out: typeof cells = [];
  for (const cell of cells) {
    const before = out[out.length - 1];
    const thousands = out.length > 1 && !before.quoted && !cell.quoted && /^\s*\$?\s*\d{1,3}(,\d{3})*$/.test(before.text) && /^\d{3}(\.\d+)?\s*$/.test(cell.text);
    if (thousands) before.text += `,${cell.text}`;
    else out.push(cell);
  }
  return out.map((c) => c.text);
}

/** Renglones de lo que copia Excel: una celda con salto de línea, tabulador o comillas viene entre comillas dobles. */
function byTabs(text: string): { cells: string[]; line: number; raw: string }[] {
  const out: { cells: string[]; line: number; raw: string }[] = [];
  let cells: string[] = [];
  let line = 1;
  let start = { at: 0, line: 1 };
  for (let i = 0; i <= text.length; ) {
    const quoted = text[i] === '"' ? /^"((?:[^"]|"")*)"(?=\t|\r?\n|$)/.exec(text.slice(i)) : null;
    const source = quoted ? quoted[0] : /^[^\t\n]*/.exec(text.slice(i))![0];
    cells.push((quoted ? quoted[1].replaceAll('""', '"') : source).replace(/\s+/g, " ").trim());
    line += source.split("\n").length - 1;
    i += source.length;
    if (text[i] === "\r") i++;
    if (text[i] !== "\t") {
      out.push({ cells, line: start.line, raw: text.slice(start.at, i).trim() });
      cells = [];
      line++;
      start = { at: i + 1, line };
    }
    i++;
  }
  return out;
}

function money(v: string): number | null {
  const s = v.replace(/mxn|\$|\s/gi, "");
  return /^(\d+|\d{1,3}(,\d{3})+)(\.\d{1,2})?$/.test(s) ? Number(s.replaceAll(",", "")) : null;
}

const SHORT: Record<string, string> = { pza: "pieza", pzas: "pieza", pz: "pieza", piezas: "pieza", pax: "persona", personas: "persona", hr: "hora", hrs: "hora", horas: "hora", mesas: "mesa", eventos: "evento" };

function lookup<K extends string>(labels: Partial<Record<K, string>>, value: string): K | undefined {
  const bare = (v: string) => plain(v).replace(/^por[ _]/, "");
  const wanted = SHORT[bare(value).replace(/\.$/, "")] ?? bare(value);
  return (Object.keys(labels) as K[]).find((k) => bare(k) === wanted || bare(labels[k]!) === wanted);
}

/** SKU «NVO-n» que no use ningún concepto del borrador. */
export function freeSku(catalog: { sku: string }[]): string {
  const taken = new Set(catalog.map((i) => plain(i.sku)));
  let n = 1;
  while (taken.has(`nvo-${n}`)) n++;
  return `NVO-${n}`;
}

export function planPrices<T extends PriceRow>(text: string, catalog: T[], words: Words, newKey: () => string) {
  const all = text.includes("\t") ? byTabs(text) : text.split(/\r?\n/).map((raw, i) => ({ raw, line: i + 1, cells: byCommas(raw).map((c) => c.trim()) }));
  const lines = all.filter((l) => l.raw.trim());

  let columns = ORDER;
  const first = lines.length ? lines[0].cells.map((c) => plain(c).replaceAll(".", "").replace("c/", "con ").replace("s/", "sin ")) : [];
  if (first.some((c) => HEADERS.name.test(c)) && first.some((c) => HEADERS.price.test(c))) {
    // Con varias columnas de dinero vale el precio de venta sin IVA: ni lo que le cuesta a la empresa, ni el que ya trae impuesto
    const rank = (c: string) => (/costo|compra|proveedor/.test(c) ? 3 : /con iva|iva incluido/.test(c) ? 2 : /venta|publico|pvp|sin iva/.test(c) ? 0 : 1);
    const prices = first.filter((c) => HEADERS.price.test(c)).sort((a, b) => rank(a) - rank(b));
    columns = first.map((c) => ORDER.find((k) => HEADERS[k].test(c) && (k !== "price" || c === prices[0]))!);
    lines.shift();
  }

  const next: (T | PriceRow)[] = [...catalog];
  const unused = new Set(catalog.filter((i) => i.id && !Number(i.unit_price)).map((i) => i.key));
  const results: PriceResult<T>[] = lines.map(({ raw, line, cells }) => {
    const get = (k: Column) => cells[columns.indexOf(k)] ?? "";
    const fail = (why: string) => ({ line, ok: false as const, why, text: raw.trim() });
    const [name, priceText, unitText, categoryText, sku] = ORDER.map(get);
    if (!name) return fail("Falta el nombre");
    if (!priceText) return fail("Falta el precio");
    const price = money(priceText);
    if (price === null) return fail(`No se entiende el precio «${priceText}»`);
    if (price <= 0) return fail("El precio debe ser mayor a 0");
    if (name.length > 200) return fail("El nombre es demasiado largo");
    if (sku.length > 50) return fail("El SKU es demasiado largo");
    const unit = unitText ? lookup(words.units, unitText) : undefined;
    if (unitText && !unit) return fail(`No se entiende la unidad «${unitText}»`);
    const category = categoryText ? lookup(words.categories, categoryText) : undefined;
    if (categoryText && !category) return fail(`No se entiende la categoría «${categoryText}»`);

    const named = next.findIndex((i) => plain(i.item_name) === plain(name));
    let at = sku ? next.findIndex((i) => plain(i.sku) === plain(sku)) : named;
    // La clave es de otro concepto: si el nombre ya existe, o la clave es de uno de la plantilla que nadie ha usado, manda el nombre
    const other = !!sku && at >= 0 && at !== named;
    if (other && (named >= 0 || unused.has(next[at].key))) at = named;
    // con una clave que no existe es otro producto, salvo el concepto de la plantilla que aún no tiene precio: ese la toma
    else if (at < 0 && named >= 0 && !Number(next[named].unit_price)) at = named;
    const keepSku = other && at === named;
    if (at >= 0) {
      const old = next[at];
      const row = {
        ...old, sku: (!keepSku && sku) || old.sku, unit_price: String(price),
        ...(!Number(old.unit_price) && { available_in_quoter: true, ...(unit && { charge_unit: unit }), ...(category && { category }) }),
        ...(old.archived && { archived: false }),
      };
      next[at] = row;
      return { line, ok: true as const, action: "update" as const, row };
    }
    const row: PriceRow = {
      key: newKey(), item_name: name, sku: (!keepSku && sku) || freeSku(next), unit_price: String(price), category: category ?? "BANQUETE",
      charge_unit: unit ?? "POR_EVENTO", available_in_quoter: true,
    };
    next.push(row);
    return { line, ok: true as const, action: "new" as const, row };
  });

  return { catalog: next, results };
}
