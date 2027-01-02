"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { useConfirm } from "@/components/ConfirmDialog";
import { usePortal } from "@/components/PortalContext";
import { changedFields } from "@/lib/changes";
import { api, CATEGORY_LABEL, CHARGE_UNIT_LABEL, type CatalogCategory, type CatalogItem } from "@/lib/api";
import { cents } from "@/lib/format";

// Mockup A08 · Catálogo · SRS §4 DECORATION_CATALOG, §6 Fase 1 "catálogo de banquetes/servicios" · DEC P-7, P-8
const CATEGORY_ICON: Record<CatalogCategory, string> = {
  MANTELERIA_TEXTILES: "texture", SILLERIA_MOBILIARIO: "chair", VAJILLA_CRISTALERIA: "wine_bar", DISENO_FLORAL: "local_florist",
  ILUMINACION: "light", PISTA_ESCENARIO: "nightlife", ENTRADA_RECEPCION: "door_front", EXTERIORES: "park",
  RENTA_RECINTO: "apartment", BANQUETE: "restaurant", BEBIDAS: "local_bar", LOGISTICA_PERSONAL: "badge",
};

export default function CatalogPage() {
  const { isAdmin } = usePortal();
  const [items, setItems] = useState<CatalogItem[] | null>(null);
  const [error, setError] = useState("");
  const [category, setCategory] = useState<CatalogCategory | "">("");
  const [q, setQ] = useState("");
  const [view, setView] = useState<"gallery" | "table">("gallery");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editing, setEditing] = useState<CatalogItem | "new" | null>(null);
  const [notice, setNotice] = useState("");
  const [confirm, confirmDialog] = useConfirm();

  const load = useCallback(() => {
    api<CatalogItem[]>("/catalog/items").then(setItems).catch((e) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  const all = items ?? [];
  const counts = all.reduce((m, i) => m.set(i.category, (m.get(i.category) ?? 0) + 1), new Map<CatalogCategory, number>());
  const term = q.trim().toLowerCase();
  const visible = all.filter((i) => (!category || i.category === category) && (!term || `${i.item_name} ${i.sku}`.toLowerCase().includes(term)));
  const selected = all.find((i) => i.id === selectedId) ?? null;

  async function toggleAvailable(item: CatalogItem) {
    const next = !item.available_in_quoter;
    if (next && !Number(item.unit_price) && !(await confirm(askFree(item.item_name)))) return;
    setItems((xs) => xs!.map((x) => (x.id === item.id ? { ...x, available_in_quoter: next } : x)));
    try {
      await api(`/catalog/items/${item.id}`, { method: "PATCH", body: JSON.stringify({ available_in_quoter: next }) });
    } catch (e) {
      setItems((xs) => xs!.map((x) => (x.id === item.id ? item : x)));
      setNotice(e instanceof Error ? e.message : "No se pudo actualizar");
    }
  }

  const chip = (active: boolean) =>
    `whitespace-nowrap rounded-full border px-4 py-1.5 font-semibold transition ${active ? "border-navy bg-navy text-white" : "border-outline bg-surface text-on-surface hover:border-on-surface-variant"}`;

  return (
    <main className="flex-1 overflow-y-auto bg-background px-4 pb-10 pt-6 md:px-8">
      <div className="flex flex-wrap items-start justify-between gap-6 border-b border-outline/60 pb-5">
        <div>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h1 className="font-display text-[32px] leading-10 text-on-surface">Catálogo de decoración</h1>
            <span className="whitespace-nowrap rounded-full bg-gold-soft px-3 py-1 text-label text-gold-ink">
              {all.filter((i) => i.available_in_quoter).length} insumos activos
            </span>
          </div>
          <p className="mt-1 max-w-2xl text-on-surface-variant">
            Banquete, servicios, mobiliario y decoración disponibles para cotizar y para la ambientación con IA.
          </p>
        </div>
        <div className="flex w-full flex-wrap items-center gap-3 2xl:w-auto">
          <div className="relative min-w-56 flex-1 sm:max-w-80 2xl:w-80">
            <span className="material-symbols-outlined absolute left-3 top-2.5 text-lg text-on-surface-variant" aria-hidden>search</span>
            <input aria-label="Buscar insumo" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar por nombre o SKU" className={`${inputCls} pl-9`} />
          </div>
          <div className="flex flex-wrap items-center gap-3 sm:ml-auto">
            <div className="flex items-center gap-1 rounded-control border border-outline bg-surface-low p-1" role="group" aria-label="Vista">
              {(["gallery", "table"] as const).map((v) => (
                <button
                  key={v}
                  type="button"
                  aria-pressed={view === v}
                  onClick={() => setView(v)}
                  className={`flex items-center gap-1.5 rounded-md px-3 py-1 font-semibold ${view === v ? "bg-surface text-on-surface shadow-card" : "text-on-surface-variant"}`}
                >
                  <span className="material-symbols-outlined text-base" aria-hidden>{v === "gallery" ? "grid_view" : "table_rows"}</span>
                  {v === "gallery" ? "Galería" : "Tabla"}
                </button>
              ))}
            </div>
            {isAdmin && (
              <button type="button" onClick={() => setEditing("new")} className="flex h-10 items-center gap-2 whitespace-nowrap rounded-control bg-gold px-4 font-semibold text-white shadow-card hover:bg-gold-ink">
                <span className="material-symbols-outlined text-lg" aria-hidden>add_circle</span>
                Nuevo insumo
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="my-5 flex gap-2 overflow-x-auto pb-1" role="group" aria-label="Categoría">
        <button type="button" aria-pressed={!category} className={chip(!category)} onClick={() => setCategory("")}>Todos ({all.length})</button>
        {(Object.keys(CATEGORY_LABEL) as CatalogCategory[])
          .filter((c) => counts.get(c))
          .map((c) => (
            <button key={c} type="button" aria-pressed={category === c} className={chip(category === c)} onClick={() => setCategory(c)}>
              {CATEGORY_LABEL[c]} ({counts.get(c)})
            </button>
          ))}
      </div>

      {error && <p role="alert" className="rounded-card bg-error-bg p-4 text-error">No se pudo cargar el catálogo: {error}</p>}
      {!error && items === null && <p className="text-on-surface-variant">Cargando catálogo…</p>}
      {items !== null && visible.length === 0 && (
        <div className="rounded-card border border-dashed border-outline bg-surface p-10 text-center">
          <span className="material-symbols-outlined text-4xl text-on-surface-variant" aria-hidden>inventory_2</span>
          <p className="mt-2 font-semibold">{all.length ? "Ningún insumo coincide con el filtro" : "Aún no hay insumos en el catálogo"}</p>
          {isAdmin && !all.length && <p className="text-on-surface-variant">Empieza con «Nuevo insumo».</p>}
        </div>
      )}

      {visible.length > 0 && (
        <div className={`grid gap-6 ${selected ? "lg:grid-cols-[minmax(0,1fr)_340px] 2xl:grid-cols-[minmax(0,1fr)_380px]" : "grid-cols-[minmax(0,1fr)]"}`}>
          {view === "gallery" ? (
            <div className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,250px),1fr))] content-start gap-5">
              {visible.map((item) => (
                <article
                  key={item.id}
                  className={`flex flex-col overflow-hidden rounded-card border bg-surface shadow-card transition ${selectedId === item.id ? "border-2 border-gold" : "border-outline hover:border-gold"}`}
                >
                  <button type="button" onClick={() => setSelectedId(item.id)} className="flex w-full flex-1 flex-col text-left" aria-label={`Ver detalle de ${item.item_name}`}>
                    <div className="relative w-full">
                      <Thumb item={item} className="h-44" />
                      <span className="absolute right-3 top-3 rounded-full bg-surface px-2.5 py-0.5 text-label text-on-surface">{CATEGORY_LABEL[item.category]}</span>
                    </div>
                    <div className="flex w-full flex-1 flex-col gap-2 p-4">
                      <p className="text-label uppercase tracking-wider text-on-surface-variant">SKU: {item.sku}</p>
                      <h2 className="text-card text-on-surface">{item.item_name}</h2>
                      <div className="mt-auto rounded-control bg-surface-low px-3 py-2">
                        <span className="block text-label text-on-surface-variant">Inversión unitaria</span>
                        <span className="whitespace-nowrap">
                          <strong className="text-card">{cents(item.unit_price)}</strong>{" "}
                          <span className="text-label text-on-surface-variant">{CHARGE_UNIT_LABEL[item.charge_unit]}</span>
                        </span>
                      </div>
                    </div>
                  </button>
                  <div className="flex items-center justify-between border-t border-outline/60 px-4 py-3">
                    <span className="flex items-center gap-2 font-semibold">
                      <span className={`h-2 w-2 rounded-full ${item.available_in_quoter ? "bg-gold" : "bg-outline"}`} />
                      Disponible en cotizador
                    </span>
                    <Toggle checked={item.available_in_quoter} disabled={!isAdmin} label={`Disponible en cotizador: ${item.item_name}`} onChange={() => toggleAvailable(item)} />
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <div className="overflow-x-auto rounded-card border border-outline bg-surface shadow-card">
              <table className="w-full text-left">
                <thead className="bg-surface-low text-label uppercase tracking-wider text-on-surface-variant">
                  <tr>
                    <th className="px-4 py-3">SKU</th>
                    <th className="px-4 py-3">Insumo</th>
                    <th className="px-4 py-3">Categoría</th>
                    <th className="px-4 py-3 text-right">Precio</th>
                    <th className="px-4 py-3">Unidad</th>
                    <th className="px-4 py-3">En cotizador</th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((item) => (
                    <tr key={item.id} className={`border-t border-outline/60 ${selectedId === item.id ? "bg-gold-soft/20" : "hover:bg-surface-low"}`}>
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-label">{item.sku}</td>
                      <td className="px-4 py-3">
                        <button type="button" onClick={() => setSelectedId(item.id)} className="min-w-40 text-left font-semibold hover:text-gold hover:underline">{item.item_name}</button>
                      </td>
                      <td className="px-4 py-3">{CATEGORY_LABEL[item.category]}</td>
                      <td className="whitespace-nowrap px-4 py-3 text-right font-semibold">{cents(item.unit_price)}</td>
                      <td className="whitespace-nowrap px-4 py-3">{CHARGE_UNIT_LABEL[item.charge_unit]}</td>
                      <td className="px-4 py-3">
                        <Toggle checked={item.available_in_quoter} disabled={!isAdmin} label={`Disponible en cotizador: ${item.item_name}`} onChange={() => toggleAvailable(item)} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {selected && (
            <aside className="self-start overflow-hidden rounded-card max-lg:fixed max-lg:inset-x-4 max-lg:bottom-4 md:max-lg:left-[calc(theme(spacing.sidebar)+1rem)] max-lg:z-30 max-lg:max-h-[80vh] max-lg:overflow-y-auto lg:sticky lg:top-0 border border-outline bg-surface shadow-card" aria-label="Detalle del insumo">
              <div className="flex items-center justify-between gap-2 border-b border-outline/60 bg-surface-low px-5 py-3">
                <span className="flex items-center gap-2 text-label uppercase tracking-wider">
                  <span className={`h-2 w-2 rounded-full ${selected.available_in_quoter ? "bg-success" : "bg-outline"}`} />
                  {selected.available_in_quoter ? "Activo en catálogo" : "No disponible en cotizador"}
                </span>
                <div className="flex items-center gap-1">
                  <span className="whitespace-nowrap text-label text-on-surface-variant">SKU #{selected.sku}</span>
                  <button type="button" onClick={() => setSelectedId(null)} aria-label="Cerrar detalle" className="rounded-control p-1.5 hover:bg-surface-high">
                    <span className="material-symbols-outlined" aria-hidden>close</span>
                  </button>
                </div>
              </div>
              <div className="space-y-4 p-5">
                <div>
                  <h2 className="text-xl font-bold text-on-surface">{selected.item_name}</h2>
                  <p className="text-on-surface-variant">{CATEGORY_LABEL[selected.category]}</p>
                </div>
                <Thumb item={selected} className="h-48 rounded-card" />
                <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-card border border-outline bg-outline">
                  <div className="bg-surface-low p-3">
                    <dt className="text-label text-on-surface-variant">Precio</dt>
                    <dd className="whitespace-nowrap text-lg font-bold">{cents(selected.unit_price)}</dd>
                  </div>
                  <div className="bg-surface-low p-3">
                    <dt className="text-label text-on-surface-variant">Unidad de cobro</dt>
                    <dd className="text-lg font-bold capitalize">{CHARGE_UNIT_LABEL[selected.charge_unit]}</dd>
                  </div>
                </dl>
                <p className="flex items-center gap-2 rounded-control bg-surface-low p-3 text-label text-on-surface-variant">
                  <span className="material-symbols-outlined text-base" aria-hidden>auto_awesome</span>
                  Se usa en los renders de Ambientación IA.
                </p>
                {isAdmin && (
                  <button type="button" onClick={() => setEditing(selected)} className="flex h-10 w-full items-center justify-center gap-2 rounded-control border border-outline font-semibold hover:bg-surface-low">
                    <span className="material-symbols-outlined text-lg" aria-hidden>edit</span>
                    Editar insumo
                  </button>
                )}
              </div>
            </aside>
          )}
        </div>
      )}

      <ItemDialog
        item={editing}
        onClose={() => setEditing(null)}
        onSaved={(saved, deleted) => {
          setEditing(null);
          load();
          setSelectedId(deleted ? null : saved);
        }}
      />

      {notice && (
        <div role="status" className="fixed bottom-6 right-6 z-40 max-w-sm rounded-card bg-navy px-4 py-3 text-white shadow-card">
          {notice}
          <button className="ml-3 underline" onClick={() => setNotice("")}>Cerrar</button>
        </div>
      )}
      {confirmDialog}
    </main>
  );
}

function Thumb({ item, className }: { item: CatalogItem; className: string }) {
  const [failed, setFailed] = useState<string | null>(null); // la dirección que no cargó: al cambiar la foto se reintenta
  return item.texture_sample_url && failed !== item.texture_sample_url ? (
    <img src={item.texture_sample_url} alt={item.item_name} onError={() => setFailed(item.texture_sample_url)} className={`w-full object-cover ${className}`} />
  ) : (
    <div className={`flex w-full items-center justify-center bg-surface-high ${className}`} aria-hidden>
      <span className="material-symbols-outlined text-5xl text-on-surface-variant">{CATEGORY_ICON[item.category]}</span>
    </div>
  );
}

const askFree = (name: string) => ({
  title: "Este insumo no tiene precio", message: `«${name}» se cotizará en $0.00. Hazlo solo si es una cortesía.`, confirmLabel: "Cotizar en $0.00",
});

function Toggle({ checked, disabled, label, onChange }: { checked: boolean; disabled: boolean; label: string; onChange: () => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      title={disabled ? "Solo el administrador cambia el catálogo" : undefined}
      onClick={onChange}
      className={`relative h-6 w-11 shrink-0 rounded-full transition disabled:cursor-not-allowed disabled:opacity-60 ${checked ? "bg-gold" : "bg-outline"}`}
    >
      <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all ${checked ? "left-[22px]" : "left-0.5"}`} />
    </button>
  );
}

// Alta y edición (solo ADMIN, Operativo §1.1)
function ItemDialog({ item, onClose, onSaved }: { item: CatalogItem | "new" | null; onClose: () => void; onSaved: (id: string, deleted?: boolean) => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [ask, confirmDialog] = useConfirm();
  const existing = item && item !== "new" ? item : null;

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (item && !d.open) {
      setError("");
      d.showModal();
    }
    if (!item && d.open) d.close();
  }, [item]);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const body = {
      category: f.get("category"),
      item_name: String(f.get("item_name")).trim(),
      sku: String(f.get("sku")).trim(),
      unit_price: String(f.get("unit_price")),
      charge_unit: f.get("charge_unit"),
      texture_sample_url: String(f.get("texture_sample_url") ?? "").trim() || null,
      available_in_quoter: f.get("available_in_quoter") === "on",
    };
    const free = body.available_in_quoter && !Number(body.unit_price) && !(existing?.available_in_quoter && !Number(existing.unit_price));
    if (free && !(await ask(askFree(body.item_name)))) return;
    setBusy(true);
    setError("");
    try {
      const saved = await api<CatalogItem>(existing ? `/catalog/items/${existing.id}` : "/catalog/items", {
        method: existing ? "PATCH" : "POST",
        body: JSON.stringify(existing ? changedFields(body, existing) : body),
      });
      onSaved(saved.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo guardar");
    } finally {
      setBusy(false);
    }
  }

  async function onDelete() {
    // DEC: borrar = archivar; las cotizaciones que ya lo usan lo conservan
    if (!existing || !(await ask({ title: "Archivar insumo", message: `¿Archivar «${existing.item_name}»? Sale del catálogo, pero las cotizaciones que ya lo usan lo conservan.`, confirmLabel: "Archivar" }))) return;
    try {
      await api(`/catalog/items/${existing.id}`, { method: "DELETE" });
      onSaved(existing.id, true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo archivar");
    }
  }

  const label = (text: string, el: React.ReactNode, span = "") => (
    <label className={`block space-y-1 ${span}`}>
      <span className="text-label text-on-surface-variant">{text}</span>
      {el}
    </label>
  );

  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="item-title" className="w-[calc(100%-2rem)] max-w-xl rounded-card border border-outline bg-surface p-0 shadow-card backdrop:bg-black/50">
      {confirmDialog}
      {item && (
        <form key={existing?.id ?? "new"} onSubmit={onSubmit} className="space-y-5 p-6">
          <div className="flex items-start justify-between">
            <h2 id="item-title" className="font-display text-2xl">{existing ? "Editar insumo" : "Nuevo insumo"}</h2>
            <button type="button" onClick={onClose} aria-label="Cerrar" className="rounded-control p-2 hover:bg-surface-low">
              <span className="material-symbols-outlined" aria-hidden>close</span>
            </button>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            {label("Nombre *", <input name="item_name" required maxLength={200} defaultValue={existing?.item_name} className={inputCls} />, "sm:col-span-2")}
            {label(
              "Categoría *",
              <select name="category" required defaultValue={existing?.category ?? ""} className={inputCls}>
                <option value="" disabled>Elige una categoría</option>
                {Object.entries(CATEGORY_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>,
            )}
            {label("SKU *", <input name="sku" required maxLength={50} defaultValue={existing?.sku} className={inputCls} />)}
            {label("Precio unitario (MXN) *", <input name="unit_price" required type="number" min={0} step="0.01" defaultValue={existing?.unit_price} className={inputCls} />)}
            {label(
              "Unidad de cobro *",
              <select name="charge_unit" required defaultValue={existing?.charge_unit ?? ""} className={inputCls}>
                <option value="" disabled>Elige una unidad</option>
                {Object.entries(CHARGE_UNIT_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>,
            )}
            {label("URL de la foto o muestra de textura", <input name="texture_sample_url" type="url" placeholder="https://…" defaultValue={existing?.texture_sample_url ?? ""} className={inputCls} />, "sm:col-span-2")}
            <label className="flex items-center gap-2 sm:col-span-2">
              <input name="available_in_quoter" type="checkbox" defaultChecked={existing?.available_in_quoter ?? true} className="h-5 w-5 accent-gold" />
              Disponible en cotizador
            </label>
          </div>
          {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
          <div className="flex items-center justify-between">
            {existing ? (
              <button type="button" onClick={onDelete} className="h-10 rounded-control px-3 font-semibold text-error hover:bg-error-bg">Archivar</button>
            ) : <span />}
            <div className="flex gap-3">
              <button type="button" onClick={onClose} className="h-10 rounded-control border border-outline px-4 font-semibold hover:bg-surface-low">Cancelar</button>
              <button disabled={busy} className="h-10 rounded-control bg-gold px-5 font-semibold text-white hover:bg-gold-ink disabled:opacity-60">
                {busy ? "Guardando…" : "Guardar"}
              </button>
            </div>
          </div>
        </form>
      )}
    </dialog>
  );
}
