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
  name: /^(nombre|concepto|producto|servicio|descripcion)/, price: /^(precio|costo)/, unit: /^(unidad|se cobra|cobro)/,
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

function money(v: string): number | null {
  const s = v.replace(/mxn|\$|\s/gi, "");
  return /^(\d+|\d{1,3}(,\d{3})+)(\.\d{1,2})?$/.test(s) ? Number(s.replaceAll(",", "")) : null;
}

function lookup<K extends string>(labels: Partial<Record<K, string>>, value: string): K | undefined {
  const bare = (v: string) => plain(v).replace(/^por[ _]/, "");
  const wanted = bare(value);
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
  const lines = text.split(/\r?\n/).map((raw, i) => ({ raw, line: i + 1 })).filter((l) => l.raw.trim());
  const tabs = lines.some((l) => l.raw.includes("\t"));
  const split = (raw: string) => (tabs ? raw.split("\t") : byCommas(raw)).map((c) => c.trim());

  let columns = ORDER;
  const first = lines.length ? split(lines[0].raw).map(plain) : [];
  if (first.some((c) => HEADERS.name.test(c)) && first.some((c) => HEADERS.price.test(c))) {
    columns = first.map((c) => ORDER.find((k) => HEADERS[k].test(c))!);
    lines.shift();
  }

  const next: (T | PriceRow)[] = [...catalog];
  const results: PriceResult<T>[] = lines.map(({ raw, line }) => {
    const cells = split(raw);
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

    let at = sku ? next.findIndex((i) => plain(i.sku) === plain(sku)) : -1;
    if (at < 0) at = next.findIndex((i) => plain(i.item_name) === plain(name));
    if (at >= 0) {
      const old = next[at];
      const row = {
        ...old, unit_price: String(price), available_in_quoter: Number(old.unit_price) > 0 ? old.available_in_quoter : true,
        ...(old.archived && { archived: false }),
      };
      next[at] = row;
      return { line, ok: true as const, action: "update" as const, row };
    }
    const row: PriceRow = {
      key: newKey(), item_name: name, sku: sku || freeSku(next), unit_price: String(price), category: category ?? "BANQUETE",
      charge_unit: unit ?? "POR_EVENTO", available_in_quoter: true,
    };
    next.push(row);
    return { line, ok: true as const, action: "new" as const, row };
  });

  return { catalog: next, results };
}
