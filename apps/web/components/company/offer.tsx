"use client";

// Recintos, catálogo y usuarios: listas que se editan como filas.
import { useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { CATEGORY_LABEL, CHARGE_UNIT_LABEL, ROLE_LABEL, type CatalogCategory, type ChargeUnit } from "@/lib/api";
import { freeSku, planPrices } from "@/lib/price-list";
import { cents, plural } from "@/lib/format";
import { newKey, type Draft } from "./draft";
import { Field, Icon, card, ghost, primary, type Set } from "./fields";

type Props = { draft: Draft; set: Set };

export function LocationsSection({ draft, set }: Props) {
  const rows = draft.locations;
  const up = (key: string, change: Partial<Draft["locations"][number]>) => set("locations", rows.map((l) => (l.key === key ? { ...l, ...change } : l)));
  return (
    <div data-setting="locations" className="space-y-3">
      {rows.length === 0 && <p className={`${card} text-on-surface-variant`}>Todavía no hay recintos. Agrega el primero.</p>}
      {rows.map((l) => (
        <fieldset key={l.key} data-row={l.key} aria-label={l.name || "Recinto nuevo"} className={`${card} grid gap-3 sm:grid-cols-[2fr_1fr_1fr]`}>
          <Field label="Nombre del recinto" value={l.name} onChange={(v) => up(l.key, { name: v })} data-field="name" />
          <Field label="Sentados" type="number" min={0} suffix="pers." value={l.banquet_capacity} onChange={(v) => up(l.key, { banquet_capacity: v })} data-field="banquet_capacity" />
          <Field label="De pie (cóctel)" type="number" min={0} suffix="pers." value={l.cocktail_capacity} onChange={(v) => up(l.key, { cocktail_capacity: v })} data-field="cocktail_capacity" />
          <Field label="Dirección (opcional)" value={l.address} onChange={(v) => up(l.key, { address: v })} span="sm:col-span-3" data-field="address" />
          {!l.id && <button type="button" onClick={() => set("locations", rows.filter((x) => x.key !== l.key))} className="justify-self-start font-semibold text-error hover:underline">Quitar</button>}
        </fieldset>
      ))}
      <button type="button" className={ghost}
        onClick={() => set("locations", [...rows, { key: newKey(), name: "", address: "", banquet_capacity: "", cocktail_capacity: "" }])}>
        + Agregar recinto
      </button>
    </div>
  );
}

export function CatalogSection({ draft, base, set, jump }: Props & { base: Draft; jump: { row?: string } | null }) {
  const [mode, setMode] = useState<"prices" | "items">(jump?.row ? "items" : "prices");
  // un aviso que señala un renglón abre la vista que tiene todos sus campos
  const [seen, setSeen] = useState(jump);
  if (seen !== jump) {
    setSeen(jump);
    if (jump?.row) setMode("items");
  }
  const [pasting, setPasting] = useState(false);
  const [pasted, setPasted] = useState("");
  const rows = draft.catalog;
  const live = rows.filter((i) => !i.archived);
  const up = (key: string, change: Partial<Draft["catalog"][number]>) => set("catalog", rows.map((i) => (i.key === key ? { ...i, ...change } : i)));
  // Capturar el primer precio lo mete al cotizador. Uno que ya tenía precio guardado conserva lo que se decidió: «Cotizar» u oculto
  const price = (key: string, v: string) => {
    const priced = Number(base.catalog.find((i) => i.key === key)?.unit_price) > 0;
    const had = Number(rows.find((i) => i.key === key)!.unit_price) > 0;
    const has = Number(v) > 0;
    up(key, { unit_price: v, ...(!priced && had !== has && { available_in_quoter: has }) });
  };
  const categories = (Object.keys(CATEGORY_LABEL) as CatalogCategory[]).filter((c) => live.some((i) => i.category === c));
  const ready = live.filter((i) => i.available_in_quoter && Number(i.unit_price) > 0).length;

  function add() {
    set("catalog", [...rows, { key: newKey(), category: "BANQUETE", item_name: "", sku: freeSku(rows), charge_unit: "POR_EVENTO", unit_price: "", available_in_quoter: false }]);
    setMode("items");
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label="Vista del catálogo" className="flex rounded-control border border-outline bg-surface p-1">
          {([["prices", "Capturar precios"], ["items", "Editar conceptos"]] as const).map(([id, label]) => (
            <button key={id} type="button" aria-pressed={mode === id} onClick={() => setMode(id)}
              className={`rounded-control px-3 py-1.5 font-semibold ${mode === id ? "bg-navy text-white" : "text-on-surface-variant"}`}>{label}</button>
          ))}
        </div>
        <p className="font-semibold">{ready} de {live.length} listos para cotizar</p>
      </div>
      <button type="button" aria-expanded={pasting} onClick={() => { setPasting(!pasting); setPasted(""); }} className={`${ghost} flex items-center gap-2`}>
        <Icon name="content_paste" />Pegar lista de Excel
      </button>
      {pasted && <p role="status" className="rounded-control bg-success-bg px-3 py-2 text-success">{pasted}</p>}
      {pasting && (
        <PasteList rows={rows} onAdd={(next, summary) => { set("catalog", next); setPasting(false); setPasted(summary); }} />
      )}
      <div data-setting="catalog" className={`${card} space-y-4`}>
        {live.length === 0 && <p className="text-on-surface-variant">Catálogo vacío.</p>}
        {categories.map((c) => (
          <section key={c} aria-label={CATEGORY_LABEL[c]}>
            <h3 className="border-b border-outline/60 pb-1 text-label uppercase tracking-wider text-on-surface-variant">{CATEGORY_LABEL[c]}</h3>
            <ul className="divide-y divide-outline/40">
              {live.filter((i) => i.category === c).map((i) => (
                <li key={i.key} data-row={i.key} data-sku={i.sku} className="py-2">
                  {mode === "prices" ? (
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <span className="min-w-40 flex-1">
                        <span className="block font-semibold">{i.item_name || "Sin nombre"}</span>
                        <span className="text-label font-normal text-on-surface-variant">{i.sku} · {CHARGE_UNIT_LABEL[i.charge_unit]}</span>
                      </span>
                      <span className={`rounded-full px-2 py-0.5 text-label ${i.available_in_quoter && Number(i.unit_price) > 0 ? "bg-success-bg text-success" : "bg-surface-high text-on-surface-variant"}`}>
                        {Number(i.unit_price) > 0 ? (i.available_in_quoter ? "Se cotiza" : "Oculto") : "Sin precio"}
                      </span>
                      <span className="relative w-36">
                        <span className="pointer-events-none absolute left-3 top-2.5 text-on-surface-variant">$</span>
                        <input aria-label={`Precio de ${i.item_name}`} type="number" min={0} step="0.01" value={i.unit_price} onChange={(e) => price(i.key, e.target.value)}
                          className={`${inputCls} pl-7 text-right font-semibold`} />
                      </span>
                    </div>
                  ) : (
                    <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
                      <Field label="Concepto" data-field="item_name" value={i.item_name} onChange={(v) => up(i.key, { item_name: v })} span="lg:col-span-2" />
                      <Field label="Clave" data-field="sku" value={i.sku} onChange={(v) => up(i.key, { sku: v })} />
                      <Field label="Precio (MXN)" data-field="unit_price" type="number" min={0} step="0.01" value={i.unit_price} onChange={(v) => price(i.key, v)} />
                      <label className="space-y-1 lg:col-span-2">
                        <span className="block text-label text-on-surface-variant">Categoría</span>
                        <select value={i.category} onChange={(e) => up(i.key, { category: e.target.value as CatalogCategory })} className={inputCls}>
                          {(Object.keys(CATEGORY_LABEL) as CatalogCategory[]).map((x) => <option key={x} value={x}>{CATEGORY_LABEL[x]}</option>)}
                        </select>
                      </label>
                      <label className="space-y-1">
                        <span className="block text-label text-on-surface-variant">Se cobra</span>
                        <select value={i.charge_unit} onChange={(e) => up(i.key, { charge_unit: e.target.value as ChargeUnit })} className={inputCls}>
                          {(Object.keys(CHARGE_UNIT_LABEL) as ChargeUnit[]).map((x) => <option key={x} value={x}>{CHARGE_UNIT_LABEL[x]}</option>)}
                        </select>
                      </label>
                      <div className="flex items-end justify-between gap-2">
                        <label className="flex h-10 items-center gap-2">
                          <input type="checkbox" className="h-5 w-5 accent-gold" checked={i.available_in_quoter && Number(i.unit_price) > 0} disabled={!Number(i.unit_price)}
                            onChange={(e) => up(i.key, { available_in_quoter: e.target.checked })} />
                          Cotizar
                        </label>
                        <button type="button" aria-label={`Quitar ${i.item_name || "concepto"}`} className="rounded-control p-2 text-error hover:bg-error-bg"
                          onClick={() => (i.id ? up(i.key, { archived: true }) : set("catalog", rows.filter((x) => x.key !== i.key)))}>
                          <Icon name="delete" />
                        </button>
                      </div>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </section>
        ))}
        {rows.some((i) => i.archived) && (
          <p className="text-on-surface-variant">
            {rows.filter((i) => i.archived).length} por quitar al guardar.{" "}
            <button type="button" className="font-semibold text-gold underline" onClick={() => set("catalog", rows.map((i) => (i.archived ? { ...i, archived: false } : i)))}>Deshacer</button>
          </p>
        )}
      </div>
      <button type="button" onClick={add} className={ghost}>+ Agregar concepto</button>
    </div>
  );
}

function PasteList({ rows, onAdd }: { rows: Draft["catalog"]; onAdd: (next: Draft["catalog"], summary: string) => void }) {
  const [text, setText] = useState("");
  const plan = planPrices(text, rows, { categories: CATEGORY_LABEL, units: CHARGE_UNIT_LABEL }, newKey);
  const good = plan.results.flatMap((r) => (r.ok ? [r] : []));
  const bad = plan.results.flatMap((r) => (r.ok ? [] : [r]));
  const added = good.filter((r) => r.action === "new").length;
  const summary = () =>
    `Listo: ${plural(added, "concepto nuevo", "conceptos nuevos")} y ${plural(good.length - added, "precio actualizado", "precios actualizados")} en el borrador. ` +
    (bad.length ? `No entraron los renglones ${bad.map((r) => r.line).join(", ")}. ` : "") + "Falta guardar los cambios.";
  return (
    <section aria-label="Pegar lista de Excel" className={`${card} space-y-3`}>
      <label className="block space-y-1">
        <span className="text-label text-on-surface-variant">Pega aquí las columnas: nombre, precio y, si quieres, unidad, categoría y SKU</span>
        <textarea rows={6} value={text} onChange={(e) => setText(e.target.value)} placeholder={"Banquete premium\t$1,250.50\tpor persona"}
          className={`${inputCls} h-auto py-2 font-mono`} />
      </label>
      {plan.results.length > 0 && (
        <ul aria-label="Vista previa de la lista" className="max-h-64 divide-y divide-outline/40 overflow-y-auto rounded-control border border-outline">
          {plan.results.map((r) =>
            r.ok ? (
              <li key={r.line} className="flex flex-wrap items-center gap-x-3 px-3 py-1.5">
                <span className="min-w-40 flex-1">
                  <span className="block font-semibold">{r.row.item_name}</span>
                  <span className="text-label font-normal text-on-surface-variant">{CATEGORY_LABEL[r.row.category]} · {CHARGE_UNIT_LABEL[r.row.charge_unit]} · {r.row.sku}</span>
                </span>
                <span className="font-semibold tabular-nums">{cents(Number(r.row.unit_price))}</span>
                <span className="rounded-full bg-success-bg px-2 py-0.5 text-label text-success">{r.action === "new" ? "Nuevo" : "Cambia el precio"}</span>
              </li>
            ) : (
              <li key={r.line} className="bg-error-bg px-3 py-1.5 text-error">
                <span className="font-semibold">Renglón {r.line}: {r.why}.</span> <span className="break-all">{r.text}</span>
              </li>
            ),
          )}
        </ul>
      )}
      <button type="button" disabled={!good.length} onClick={() => onAdd(plan.catalog, summary())} className={primary}>
        Agregar {plural(good.length, "renglón", "renglones")} al borrador
      </button>
    </section>
  );
}

export function UsersSection({ draft, set }: Props) {
  const rows = draft.users;
  const up = (key: string, change: Partial<Draft["users"][number]>) => set("users", rows.map((u) => (u.key === key ? { ...u, ...change } : u)));
  return (
    <div data-setting="users" className="space-y-3">
      {rows.map((u) => (
        <fieldset key={u.key} data-row={u.key} aria-label={u.full_name || "Usuario nuevo"} className={`${card} grid gap-3 sm:grid-cols-2`}>
          <Field label="Nombre completo" value={u.full_name} onChange={(v) => up(u.key, { full_name: v })} data-field="full_name" autoComplete="off" />
          <Field label="Correo" type="email" value={u.email} onChange={(v) => up(u.key, { email: v })} data-field="email" autoComplete="off" />
          <label className="space-y-1">
            <span className="block text-label text-on-surface-variant">Puesto</span>
            <select data-field="role" value={u.role} onChange={(e) => up(u.key, { role: e.target.value as "ADMIN" | "SALES" })} className={inputCls}>
              <option value="ADMIN">{ROLE_LABEL.ADMIN}</option>
              <option value="SALES">{ROLE_LABEL.SALES}</option>
            </select>
          </label>
          <Field label={u.id ? "Contraseña nueva (opcional)" : "Contraseña inicial"} type="password" autoComplete="new-password" data-field="password"
            placeholder={u.id ? "Sin cambio" : "8 caracteres o más"} value={u.password} onChange={(v) => up(u.key, { password: v })} />
          {!u.id && <button type="button" onClick={() => set("users", rows.filter((x) => x.key !== u.key))} className="justify-self-start font-semibold text-error hover:underline">Quitar</button>}
        </fieldset>
      ))}
      <button type="button" className={ghost} onClick={() => set("users", [...rows, { key: newKey(), full_name: "", email: "", role: "SALES", password: "" }])}>
        + Agregar usuario
      </button>
    </div>
  );
}
