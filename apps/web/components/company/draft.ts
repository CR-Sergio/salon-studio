// Borrador de la pantalla de configuración: lo que se edita, cómo se compara con lo guardado y qué se manda al PATCH.
import { ApiError, type BusinessRules, type Limits, type Module, type TenantAdmin } from "@/lib/api";
import { paymentsSum } from "@/lib/rules-merge";
import type { BrandInfo, CatalogRow, CompanyConfig, CompanyInfo, ConfigPatch, CrmInfo, LocationRow, SectionKey, UserRow } from "@/lib/company-config";

export type Row<T> = T & { key: string };
type Filled<T> = { [K in keyof T]-?: string };
export type LimitKey = keyof Limits;
export interface Draft {
  company: Filled<CompanyInfo>;
  brand: Filled<BrandInfo>;
  crm: CrmInfo;
  rules: BusinessRules;
  plan: { modules: Module[] } & Record<LimitKey, string>;
  locations: Row<Filled<Pick<LocationRow, "name" | "address" | "banquet_capacity" | "cocktail_capacity">> & { id?: string }>[];
  catalog: Row<CatalogRow>[];
  users: Row<UserRow & { password: string }>[];
}

export const LIMITS: { key: LimitKey; label: string; usage?: string }[] = [
  { key: "max_users", label: "Usuarios" },
  { key: "max_locations", label: "Recintos" },
  { key: "max_renders_month", label: "Imágenes con IA al mes", usage: "RENDER" },
  { key: "max_whatsapp_month", label: "Mensajes de WhatsApp al mes", usage: "WHATSAPP_MESSAGE" },
];

const text = (v: unknown) => (v === null || v === undefined ? "" : String(v));
const num = (v: string | number) => String(Number(v));
let seq = 0;
export const newKey = () => `nuevo-${++seq}`;

export function toDraft(c: CompanyConfig): Draft {
  const { updated_at: _, ...r } = c.rules;
  const t: TenantAdmin = c.tenant;
  return {
    company: {
      name: c.company.name, timezone: c.company.timezone, contact_phone: text(c.company.contact_phone),
      contact_email: text(c.company.contact_email), website: text(c.company.website),
    },
    brand: {
      brand_name: c.brand.brand_name, tagline: text(c.brand.tagline), primary_color: c.brand.primary_color.toUpperCase(),
      dark_color: c.brand.dark_color.toUpperCase(), proposal_note: text(c.brand.proposal_note),
    },
    crm: c.crm,
    rules: {
      ...r,
      deposit_percentage: num(r.deposit_percentage), second_payment_percentage: num(r.second_payment_percentage),
      final_payment_percentage: num(r.final_payment_percentage), guest_tolerance_percentage: num(r.guest_tolerance_percentage),
      extra_guest_price: num(r.extra_guest_price), holiday_surcharge_percentage: num(r.holiday_surcharge_percentage),
      tax_percentage: num(r.tax_percentage),
    },
    plan: {
      modules: t.modules, max_users: text(t.max_users), max_locations: text(t.max_locations),
      max_renders_month: text(t.max_renders_month), max_whatsapp_month: text(t.max_whatsapp_month),
    },
    locations: c.locations.map((l) => ({
      key: l.id, id: l.id, name: l.name, address: text(l.address),
      banquet_capacity: text(l.banquet_capacity), cocktail_capacity: text(l.cocktail_capacity),
    })),
    catalog: c.catalog.map((i) => ({ ...i, key: i.id, unit_price: Number(i.unit_price) ? num(i.unit_price) : "" })),
    users: c.users.map((u) => ({ ...u, key: u.id, password: "" })),
  };
}

// El orden de una lista de claves (módulos, categorías) no es un cambio; «archived: false» tampoco
const plainValue = (v: unknown) => (Array.isArray(v) && v.every((x) => typeof x === "string") ? [...v].sort() : v);
const same = (a: unknown, b: unknown) => JSON.stringify(plainValue(a)) === JSON.stringify(plainValue(b));
const changed = <T extends object>(now: T, before: T) =>
  Object.fromEntries(Object.entries(now).filter(([k, v]) => !same(v || undefined, before[k as keyof T] || undefined))) as Partial<T>;
const touched = <T extends { key: string }>(now: T[], before: T[]) => now.filter((row) => {
  const old = before.find((b) => b.key === row.key);
  return !old || Object.keys(changed(row, old)).length > 0;
});
/** Lo que cambió de cada fila. Mandar la fila completa pisaría lo que el salón u otra persona cambió mientras tanto. */
const edited = <T extends { key: string; id?: string }>(now: T[], before: T[]) =>
  touched(now, before).map((row) => {
    const old = before.find((b) => b.key === row.key);
    const { key: _, ...rest } = old ? ({ id: row.id, ...changed(row, old) } as unknown as T) : row;
    return rest as Omit<Partial<T>, "key">;
  });
/** Tope de renglones de catálogo por guardado (CATALOG_MAX en el core-api). */
const CATALOG_MAX = 500;
const orNull = (v: string) => (v.trim() === "" ? null : Number(v));

/** Solo los campos tocados, en todas las secciones. */
export function toPatch(d: Draft, base: Draft): ConfigPatch {
  const patch: ConfigPatch = {};
  const company = changed(d.company, base.company);
  if (Object.keys(company).length) patch.company = { ...company, ...("contact_email" in company && { contact_email: company.contact_email?.trim() || null }) };
  const brand = changed(d.brand, base.brand);
  if (Object.keys(brand).length) patch.brand = brand;
  const stages = changed(d.crm.stage_labels, base.crm.stage_labels);
  const types = d.crm.event_types.flatMap((e) => {
    const change = changed(e, base.crm.event_types.find((b) => b.code === e.code)!);
    return Object.keys(change).length ? [{ ...change, code: e.code }] : [];
  });
  if (types.length || Object.keys(stages).length) patch.crm = { ...(types.length && { event_types: types }), ...(Object.keys(stages).length && { stage_labels: stages }) };
  const rules = changed(d.rules, base.rules);
  if (Object.keys(rules).length) patch.rules = rules;
  const { modules, ...limits } = changed(d.plan, base.plan);
  if (modules || Object.keys(limits).length) {
    const switched = [...new Set([...d.plan.modules, ...base.plan.modules])].filter((m) => d.plan.modules.includes(m) !== base.plan.modules.includes(m));
    patch.plan = {
      ...(modules && { modules: Object.fromEntries(switched.map((m) => [m, d.plan.modules.includes(m)])) }),
      ...Object.fromEntries(Object.entries(limits).map(([k, v]) => [k, orNull(v as string)])),
    };
  }
  const locations = edited(d.locations, base.locations);
  if (locations.length)
    patch.locations = locations.map(({ address, banquet_capacity, cocktail_capacity, ...l }) => ({
      ...l, ...(address !== undefined && { address: address.trim() || null }),
      ...(banquet_capacity !== undefined && { banquet_capacity: orNull(banquet_capacity) }),
      ...(cocktail_capacity !== undefined && { cocktail_capacity: orNull(cocktail_capacity) }),
    }));
  const catalog = edited(d.catalog, base.catalog);
  if (catalog.length) patch.catalog = catalog.map(({ unit_price, ...i }) => ({ ...i, ...(unit_price !== undefined && { unit_price: unit_price.trim() || "0" }) }));
  const users = edited(d.users, base.users);
  if (users.length) patch.users = users.map(({ password, ...u }) => ({ ...u, ...(password && { password }) }));
  return patch;
}

export type SectionId = "empresa" | "marca" | "plan" | "crm" | "pagos" | "cancelacion" | "invitados" | "impuestos" | "recintos" | "catalogo" | "usuarios" | "whatsapp";
export type PreviewKind = "portal" | "propuesta" | "crm";
type RuleKey = keyof BusinessRules;
export const SECTIONS: { id: SectionId; group: string; label: string; icon: string; check: SectionKey; rules?: RuleKey[]; preview: PreviewKind; intro: string }[] = [
  { id: "empresa", group: "La empresa", label: "Datos de la empresa", icon: "business", check: "company", preview: "propuesta", intro: "Cómo se llama y cómo la contactan sus clientes." },
  { id: "marca", group: "La empresa", label: "Marca y logo", icon: "palette", check: "brand", preview: "portal", intro: "Lo que ven su equipo y sus clientes. La vista previa cambia mientras escribes." },
  { id: "plan", group: "La empresa", label: "Módulos y plan", icon: "extension", check: "plan", preview: "portal", intro: "Qué contrató y hasta cuánto puede usar. Vacío significa sin límite." },
  { id: "crm", group: "Cómo vende", label: "CRM", icon: "view_kanban", check: "crm", preview: "crm", intro: "Los nombres que usa su equipo para eventos y etapas de venta." },
  { id: "pagos", group: "Reglas de cotización", label: "Pagos y plazos", icon: "payments", check: "rules", preview: "propuesta", intro: "Anticipo, pagos, apartado y vigencia.",
    rules: ["deposit_percentage", "second_payment_percentage", "second_payment_days_before", "final_payment_percentage", "final_payment_days_before", "tentative_hold_hours", "quote_validity_days"] },
  { id: "cancelacion", group: "Reglas de cotización", label: "Cancelación", icon: "event_busy", check: "rules", preview: "propuesta", intro: "Cuánto se devuelve según con cuánta anticipación cancelan.", rules: ["cancellation_policy_json"] },
  { id: "invitados", group: "Reglas de cotización", label: "Invitados y descuentos", icon: "groups", check: "rules", preview: "propuesta", intro: "Invitados extra y descuentos por tamaño del evento.",
    rules: ["guest_tolerance_percentage", "extra_guest_price", "volume_discount_tiers", "volume_discount_categories"] },
  { id: "impuestos", group: "Reglas de cotización", label: "IVA y festivos", icon: "receipt_long", check: "rules", preview: "propuesta", intro: "Impuesto y recargo en días festivos.",
    rules: ["tax_percentage", "holiday_surcharge_percentage", "custom_holidays", "excluded_legal_holidays"] },
  { id: "recintos", group: "Lo que ofrece", label: "Recintos", icon: "apartment", check: "locations", preview: "propuesta", intro: "Salones, jardines o terrazas donde hace eventos." },
  { id: "catalogo", group: "Lo que ofrece", label: "Catálogo y precios", icon: "sell", check: "catalog", preview: "propuesta", intro: "Ponle precio a lo que vende. Sin precio no aparece en el cotizador." },
  { id: "usuarios", group: "Su equipo", label: "Usuarios", icon: "group", check: "users", preview: "portal", intro: "Quién puede entrar al portal de la empresa." },
  { id: "whatsapp", group: "Su equipo", label: "WhatsApp", icon: "chat", check: "whatsapp", preview: "portal", intro: "El número desde el que escribe el asistente." },
];

export interface Problem extends Target { message: string }
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const twoDecimals = (v: string | number) => /^\d+(\.\d{1,2})?$/.test(String(v).trim());
const repeated = (values: unknown[]) => new Set(values).size !== values.length;

/** Lo que el servidor rechazaría, dicho antes de guardar y con el campo al que hay que ir. */
export function problems(d: Draft, base: Draft): Problem[] {
  const out: Problem[] = [];
  const add = (section: SectionId, setting: string, message: string, row?: string, field?: string) => out.push({ section, setting, message, row, field });
  const r = d.rules;
  const sum = paymentsSum(r);
  const outside = (v: unknown, max = 100) => String(v).trim() === "" || !(Number(v) >= 0 && Number(v) <= max);
  if (!d.company.name.trim()) add("empresa", "company.name", "Falta el nombre de la empresa.");
  if (d.company.contact_email && !EMAIL.test(d.company.contact_email)) add("empresa", "company.contact_email", "El correo de contacto está incompleto.");
  if (sum !== 100) add("pagos", "rules.final_payment_percentage", `Anticipo, 2.º pago y liquidación deben sumar 100 % (suman ${sum} %).`);
  if (Number(r.final_payment_percentage) < 0) add("pagos", "rules.deposit_percentage", "Anticipo y 2.º pago juntos pasan de 100 %.");
  for (const [k, min, max] of [["second_payment_days_before", 0, 3650], ["final_payment_days_before", 0, 3650], ["tentative_hold_hours", 1, 720], ["quote_validity_days", 1, 365]] as const)
    if (outside(r[k], max) || Number(r[k]) < min || !Number.isInteger(Number(r[k]))) add("pagos", `rules.${k}`, `${named(`rules.${k}`).label}: escribe un número entero de ${min} a ${max}.`);
  for (const [section, k] of [["pagos", "deposit_percentage"], ["pagos", "second_payment_percentage"], ["invitados", "guest_tolerance_percentage"], ["impuestos", "tax_percentage"], ["impuestos", "holiday_surcharge_percentage"]] as const)
    if (outside(r[k]) || !twoDecimals(r[k])) add(section, `rules.${k}`, `${named(`rules.${k}`).label}: escribe un porcentaje de 0 a 100, con dos decimales a lo más.`);
  if (outside(r.extra_guest_price, 99_999_999) || !twoDecimals(r.extra_guest_price)) add("invitados", "rules.extra_guest_price", "Precio por invitado extra: escribe una cantidad en pesos, con dos decimales a lo más.");
  for (const k of ["primary_color", "dark_color"] as const)
    if (!isColor(d.brand[k])) add("marca", `brand.${k}`, `${named(`brand.${k}`).label}: escribe el color completo, como #7B5811.`);
  const price = d.catalog.find((i) => !i.archived && i.unit_price.trim() && (outside(i.unit_price, 99_999_999) || !twoDecimals(i.unit_price)));
  if (price) add("catalogo", "catalog", `El precio de «${price.item_name || price.sku}» no se entiende: escribe pesos, con dos decimales a lo más.`, price.key, "unit_price");
  if (r.cancellation_policy_json.some((t) => outside(t.min_days_before, 9999) || outside(t.refund_percentage))) add("cancelacion", "rules.cancellation_policy_json", "Cada renglón de cancelación necesita los días y un reembolso de 0 a 100 %.");
  if (r.volume_discount_tiers.some((t) => outside(t.min_guests, 99999) || Number(t.min_guests) < 1 || outside(t.discount_percentage))) add("invitados", "rules.volume_discount_tiers", "Cada descuento necesita desde cuántos invitados y un porcentaje de 0 a 100 %.");
  if (r.second_payment_days_before <= r.final_payment_days_before) add("pagos", "rules.second_payment_days_before", "El 2.º pago debe vencer antes que la liquidación (más días antes del evento).");
  if (!r.cancellation_policy_json.some((t) => Number(t.min_days_before) === 0)) add("cancelacion", "rules.cancellation_policy_json", "La cancelación necesita un renglón desde 0 días.");
  if (repeated(r.cancellation_policy_json.map((t) => Number(t.min_days_before)))) add("cancelacion", "rules.cancellation_policy_json", "Hay dos renglones de cancelación con los mismos días.");
  if (repeated(r.volume_discount_tiers.map((t) => Number(t.min_guests)))) add("invitados", "rules.volume_discount_tiers", "Hay dos descuentos con el mismo número de invitados.");
  if (Object.values(d.crm.stage_labels).some((v) => !v.trim()) || repeated(Object.values(d.crm.stage_labels).map((v) => v.trim().toLowerCase())))
    add("crm", "crm.stage_labels", "Cada etapa necesita un nombre distinto.");
  if (d.crm.event_types.some((e) => !e.label.trim())) add("crm", "crm.event_types", "Hay un tipo de evento sin nombre.");
  const unnamed = d.locations.find((l) => !l.name.trim());
  if (unnamed) add("recintos", "locations", "Hay un recinto sin nombre.", unnamed.key, "name");
  const half = d.catalog.find((i) => !i.item_name.trim() || !i.sku.trim());
  if (half) add("catalogo", "catalog", half.item_name.trim() ? `El concepto «${half.item_name}» no tiene clave.` : "Hay un concepto sin nombre.", half.key, half.item_name.trim() ? "sku" : "item_name");
  if (touched(d.catalog, base.catalog).length > CATALOG_MAX) add("catalogo", "catalog", `Se guardan hasta ${CATALOG_MAX} conceptos por vez. Pega la lista en partes y guarda entre una y otra.`);
  const live = d.catalog.filter((i) => !i.archived);
  const twin = live.find((i, n) => live.findIndex((x) => x.sku.trim() === i.sku.trim()) < n);
  if (twin) {
    const first = live.find((i) => i.sku.trim() === twin.sku.trim())!;
    add("catalogo", "catalog", `Hay dos conceptos con la misma clave: «${first.item_name}» y «${twin.item_name}».`, twin.key, "sku");
  }
  for (const u of d.users) {
    const who = u.full_name.trim() || "El usuario nuevo";
    if (!u.full_name.trim() || !EMAIL.test(u.email)) add("usuarios", "users", `${who}: falta el nombre o el correo.`, u.key, u.full_name.trim() ? "email" : "full_name");
    else if ((!u.id || u.password) && u.password.length < 8) add("usuarios", "users", `${who}: la contraseña necesita 8 caracteres o más.`, u.key, "password");
  }
  return out;
}

// Buscador: cada ajuste con sus palabras. [clave data-setting, sección, nombre, sinónimos]
export const SEARCH: [string, SectionId, string, string][] = [
  ["company.name", "empresa", "Nombre de la empresa", "razón social"],
  ["company.timezone", "empresa", "Zona horaria", "hora ciudad"],
  ["company.contact_phone", "empresa", "Teléfono de contacto", "celular"],
  ["company.contact_email", "empresa", "Correo de contacto", "email"],
  ["company.website", "empresa", "Sitio web", "página internet"],
  ["brand.logo", "marca", "Logo", "imagen logotipo"],
  ["brand.brand_name", "marca", "Nombre comercial", "marca"],
  ["brand.tagline", "marca", "Frase bajo el nombre", "eslogan lema"],
  ["brand.primary_color", "marca", "Color principal", "botones"],
  ["brand.dark_color", "marca", "Color del menú", "oscuro fondo"],
  ["brand.proposal_note", "marca", "Mensaje en la propuesta", "nota pdf texto"],
  ["plan.modules", "plan", "Módulos contratados", "inteligencia artificial ia croquis qr paquete"],
  ["plan.max_users", "plan", "Límite de usuarios", "máximo"],
  ["plan.max_locations", "plan", "Límite de recintos", "máximo"],
  ["plan.max_renders_month", "plan", "Imágenes con IA al mes", "renders límite"],
  ["plan.max_whatsapp_month", "plan", "Mensajes de WhatsApp al mes", "límite"],
  ["crm.event_types", "crm", "Tipos de evento", "boda xv quinceañera corporativo aniversario"],
  ["crm.stage_labels", "crm", "Etapas del CRM", "tablero kanban embudo ventas"],
  ["rules.deposit_percentage", "pagos", "Anticipo", "enganche apartado porcentaje"],
  ["rules.second_payment_percentage", "pagos", "Segundo pago", "2.º abono porcentaje"],
  ["rules.second_payment_days_before", "pagos", "Días del segundo pago", "plazo vence"],
  ["rules.final_payment_percentage", "pagos", "Liquidación", "pago final saldo"],
  ["rules.final_payment_days_before", "pagos", "Días de la liquidación", "plazo vence pago final"],
  ["rules.tentative_hold_hours", "pagos", "Horas de apartado sin anticipo", "apartado tentativo reserva"],
  ["rules.quote_validity_days", "pagos", "Vigencia de la cotización", "validez propuesta vence"],
  ["rules.cancellation_policy_json", "cancelacion", "Política de cancelación", "reembolso devolución"],
  ["rules.guest_tolerance_percentage", "invitados", "Tolerancia de invitados", "aforo cortesía"],
  ["rules.extra_guest_price", "invitados", "Precio por invitado extra", "excedente persona"],
  ["rules.volume_discount_tiers", "invitados", "Descuentos por volumen", "mayoreo invitados"],
  ["rules.volume_discount_categories", "invitados", "Conceptos con descuento", "volumen categorías"],
  ["rules.tax_percentage", "impuestos", "IVA", "impuesto tasa"],
  ["rules.holiday_surcharge_percentage", "impuestos", "Recargo en día festivo", "días festivos feriado"],
  ["rules.custom_holidays", "impuestos", "Fechas especiales propias", "días festivos feriado"],
  ["rules.excluded_legal_holidays", "impuestos", "Festivos de ley que no aplican", "días feriado oficial navidad"],
  ["locations", "recintos", "Recintos y capacidad", "salón jardín terraza aforo"],
  ["catalog", "catalogo", "Catálogo y precios", "banquete barra silla mantel renta carpa producto servicio"],
  ["users", "usuarios", "Usuarios", "equipo vendedor contraseña acceso"],
  ["whatsapp", "whatsapp", "WhatsApp", "número bot canal meta"],
];

const plain = (v: string) => v.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
export function search(q: string) {
  const words = plain(q).split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const starts = (name: string) => (plain(name).startsWith(words[0]) ? 0 : 1);
  return SEARCH.filter(([, , name, more]) => words.every((w) => plain(`${name} ${more}`).split(/\s+/).some((x) => x.startsWith(w))))
    .sort((a, b) => starts(a[2]) - starts(b[2]))
    .slice(0, 7);
}

export const isColor = (v: string) => /^#[0-9a-fA-F]{6}$/.test(v);

export interface Target { section: SectionId; setting: string; row?: string; field?: string }
export interface Change extends Target { label: string }

const named = (setting: string): Change => {
  const [, section, label] = SEARCH.find(([s]) => s === setting)!;
  return { section, setting, label };
};

/** Lo que cambió respecto a lo guardado, un renglón por cosa, para contarlo y poder ir a verlo. */
export function changes(d: Draft, base: Draft): Change[] {
  const out: Change[] = [];
  for (const part of ["company", "brand", "rules", "plan"] as const)
    for (const k of Object.keys(changed<object>(d[part], base[part]))) out.push(named(`${part}.${k}`));
  for (const e of d.crm.event_types)
    if (!same(e, base.crm.event_types.find((b) => b.code === e.code))) out.push({ ...named("crm.event_types"), label: `Tipo de evento «${e.label}»` });
  for (const [code, label] of Object.entries(d.crm.stage_labels))
    if (label !== base.crm.stage_labels[code as keyof Draft["crm"]["stage_labels"]]) out.push({ ...named("crm.stage_labels"), label: `Etapa «${label}»` });
  for (const l of touched(d.locations, base.locations)) out.push({ ...named("locations"), label: `Recinto «${l.name || "nuevo"}»` });
  for (const i of touched(d.catalog, base.catalog)) {
    const before = base.catalog.find((b) => b.key === i.key);
    const name = `«${i.item_name || "sin nombre"}»`;
    const label = !before ? `Concepto nuevo ${name}` : i.archived ? `Quitar ${name}` : i.unit_price !== before.unit_price ? `Precio de ${name}` : `Concepto ${name}`;
    out.push({ ...named("catalog"), label });
  }
  for (const u of touched(d.users, base.users)) out.push({ ...named("users"), label: `Usuario «${u.full_name || "nuevo"}»` });
  return out;
}

const SERVER_HINTS: [RegExp, string][] = [
  [/etapas/i, "crm.stage_labels"], [/sku|concepto|cat[áa]logo/i, "catalog"], [/recinto/i, "locations"], [/usuario|correo|gerencia/i, "users"],
];

const ROWS = {
  locations: { noun: "Recinto", name: (r: Draft["locations"][number]) => r.name },
  catalog: { noun: "Concepto", name: (r: Draft["catalog"][number]) => r.item_name || r.sku },
  users: { noun: "Usuario", name: (r: Draft["users"][number]) => r.full_name },
};
const FIELD_NAME: Record<string, string> = {
  name: "Nombre del recinto", address: "Dirección", banquet_capacity: "Sentados", cocktail_capacity: "De pie (cóctel)",
  item_name: "Concepto", sku: "Clave", unit_price: "Precio", full_name: "Nombre completo", email: "Correo", password: "Contraseña",
};

interface Rejection { loc?: unknown[]; type?: string; msg?: string; ctx?: Record<string, number> }
/** Un 422 trae la lista en `detail`; un choque de clave o correo (409) trae `loc` junto al mensaje. */
function rejection(error: unknown): Rejection {
  if (!(error instanceof ApiError)) return {};
  if (Array.isArray(error.detail)) return error.detail[0] ?? {};
  return (error.body as Rejection | undefined) ?? {};
}

function reason({ loc = [], type = "", msg = "", ctx = {} }: Rejection): string | undefined {
  if (msg.startsWith("Value error, ")) return msg.slice(13);
  if (String(loc.at(-1)).endsWith("email")) return "no es un correo válido";
  if (type === "string_too_long") return `máximo ${ctx.max_length} caracteres`;
  if (type === "string_too_short") return "no puede quedar vacío";
  if (type === "greater_than_equal") return `el mínimo es ${ctx.ge}`;
  if (type === "less_than_equal") return `el máximo es ${ctx.le}`;
  if (type.startsWith("decimal")) return "escribe pesos, con dos decimales a lo más";
  if (type.startsWith("int_")) return "escribe un número entero";
}

/** El rechazo del servidor con los nombres que se ven en la pantalla, no los de la base. */
export function errorText(error: unknown, at: Target | null, draft: Draft): string {
  const sent = rejection(error) as Rejection & { used_by?: string };
  const fallback = error instanceof Error ? error.message : "No se pudo guardar";
  if (!sent.loc || !at) return fallback;
  const list = ROWS[at.setting as keyof typeof ROWS];
  const rows: { key: string }[] = list ? draft[at.setting as keyof typeof ROWS] : [];
  const row = rows.find((r) => r.key === at.row);
  const who = row && `${list.noun} «${list.name(row as never) || "nuevo"}»`;
  if (who && error instanceof ApiError && error.status === 409) {
    if (!sent.used_by) return `${who}: ${fallback}.`;
    return `${who}: la clave «${(row as Draft["catalog"][number]).sku}» ya la usa «${sent.used_by}». Ponle otra clave.`;
  }
  const why = reason(sent);
  if (who) return `${who}${at.field ? `, ${FIELD_NAME[at.field]}` : ""}: ${why ?? "hay un dato que no se puede guardar"}.`;
  if (sent.msg?.startsWith("Value error, ")) return why!;
  const { label } = named(at.setting);
  return why ? `${label}: ${why}.` : `Revisa «${label}»: hay un dato que no se puede guardar.`;
}

/** A qué campo llevar cuando el servidor rechaza el guardado. */
export function errorTarget(error: unknown, patch: ConfigPatch, draft: Draft, base: Draft): Target | null {
  const loc = rejection(error).loc ?? [];
  const field = SEARCH.find(([s]) => s === `${loc[1]}.${loc[2]}`);
  if (field) return { setting: field[0], section: field[1] };
  const sent = Object.keys(patch);
  const message = error instanceof Error ? error.message : "";
  const hint = SERVER_HINTS.find(([re, s]) => re.test(message) && sent.includes(s.split(".")[0]))?.[1];
  const part = String(loc[1] ?? hint ?? (sent.length === 1 ? sent[0] : ""));
  const first = SEARCH.find(([s]) => s === part) ?? SEARCH.find(([s]) => s.startsWith(`${part}.`));
  if (!first) return null;
  const at: Target = { setting: first[0], section: first[1] };
  if (part in ROWS && typeof loc[2] === "number") {
    const key = part as keyof typeof ROWS;
    // el PATCH solo lleva los renglones tocados, en este orden
    at.row = touched<{ key: string }>(draft[key], base[key])[loc[2]]?.key;
    at.field = loc[3] === undefined ? undefined : String(loc[3]);
  }
  return at;
}

/** Nombre que se ve en la pantalla de una regla. */
export const ruleName = (key: keyof BusinessRules) => named(`rules.${key}`).label;
