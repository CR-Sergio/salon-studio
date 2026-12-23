"use client";

// Recintos, catálogo y usuarios: listas que se editan como filas.
import { useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { CATEGORY_LABEL, CHARGE_UNIT_LABEL, ROLE_LABEL, type CatalogCategory, type ChargeUnit } from "@/lib/api";
import { newKey, type Draft } from "./draft";
import { Field, Icon, card, ghost, type Set } from "./fields";

type Props = { draft: Draft; set: Set };

export function LocationsSection({ draft, set }: Props) {
  const rows = draft.locations;
  const up = (key: string, change: Partial<Draft["locations"][number]>) => set("locations", rows.map((l) => (l.key === key ? { ...l, ...change } : l)));
  return (
    <div data-setting="locations" className="space-y-3">
      {rows.length === 0 && <p className={`${card} text-on-surface-variant`}>Todavía no hay recintos. Agrega el primero.</p>}
      {rows.map((l) => (
        <fieldset key={l.key} aria-label={l.name || "Recinto nuevo"} className={`${card} grid gap-3 sm:grid-cols-[2fr_1fr_1fr]`}>
          <Field label="Nombre del recinto" value={l.name} onChange={(v) => up(l.key, { name: v })} data-field="name" />
          <Field label="Sentados" type="number" min={0} suffix="pers." value={l.banquet_capacity} onChange={(v) => up(l.key, { banquet_capacity: v })} data-field="banquet" />
          <Field label="De pie (cóctel)" type="number" min={0} suffix="pers." value={l.cocktail_capacity} onChange={(v) => up(l.key, { cocktail_capacity: v })} data-field="cocktail" />
          <Field label="Dirección (opcional)" value={l.address} onChange={(v) => up(l.key, { address: v })} span="sm:col-span-3" />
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

export function CatalogSection({ draft, set }: Props) {
  const [mode, setMode] = useState<"prices" | "items">("prices");
  const rows = draft.catalog;
  const live = rows.filter((i) => !i.archived);
  const up = (key: string, change: Partial<Draft["catalog"][number]>) => set("catalog", rows.map((i) => (i.key === key ? { ...i, ...change } : i)));
  // Capturar un precio lo mete al cotizador; borrarlo lo saca
  const price = (key: string, v: string) => {
    const had = Number(rows.find((i) => i.key === key)?.unit_price) > 0;
    const has = Number(v) > 0;
    up(key, { unit_price: v, ...(had !== has && { available_in_quoter: has }) });
  };
  const categories = (Object.keys(CATEGORY_LABEL) as CatalogCategory[]).filter((c) => live.some((i) => i.category === c));
  const ready = live.filter((i) => i.available_in_quoter && Number(i.unit_price) > 0).length;

  function add() {
    set("catalog", [...rows, { key: newKey(), category: "BANQUETE", item_name: "", sku: `NVO-${rows.length + 1}`, charge_unit: "POR_EVENTO", unit_price: "", available_in_quoter: false }]);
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
      <div data-setting="catalog" className={`${card} space-y-4`}>
        {live.length === 0 && <p className="text-on-surface-variant">Catálogo vacío.</p>}
        {categories.map((c) => (
          <section key={c} aria-label={CATEGORY_LABEL[c]}>
            <h3 className="border-b border-outline/60 pb-1 text-label uppercase tracking-wider text-on-surface-variant">{CATEGORY_LABEL[c]}</h3>
            <ul className="divide-y divide-outline/40">
              {live.filter((i) => i.category === c).map((i) => (
                <li key={i.key} data-sku={i.sku} className="py-2">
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
                      <Field label="Concepto" value={i.item_name} onChange={(v) => up(i.key, { item_name: v })} span="lg:col-span-2" />
                      <Field label="Clave" value={i.sku} onChange={(v) => up(i.key, { sku: v })} />
                      <Field label="Precio (MXN)" type="number" min={0} step="0.01" value={i.unit_price} onChange={(v) => price(i.key, v)} />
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
                          <input type="checkbox" className="h-5 w-5 accent-gold" checked={i.available_in_quoter} disabled={!Number(i.unit_price)}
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

export function UsersSection({ draft, set }: Props) {
  const rows = draft.users;
  const up = (key: string, change: Partial<Draft["users"][number]>) => set("users", rows.map((u) => (u.key === key ? { ...u, ...change } : u)));
  return (
    <div data-setting="users" className="space-y-3">
      {rows.map((u) => (
        <fieldset key={u.key} aria-label={u.full_name || "Usuario nuevo"} className={`${card} grid gap-3 sm:grid-cols-2`}>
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
