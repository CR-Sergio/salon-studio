"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { Tiers } from "@/components/Tiers";
import { Workers } from "@/components/Workers";
import { usePortal } from "@/components/PortalContext";
import {
  api, CATEGORY_LABEL, CHARGE_UNIT_LABEL,
  type BusinessRules, type CatalogCategory, type CatalogItem, type Coupon,
} from "@/lib/api";
import { mergeRules, paymentsSum } from "@/lib/rules-merge";
import { cents, dateTime, salonYear, shortDate } from "@/lib/format";

// Mockup A07 · Reglas de negocio · SRS §4 BUSINESS_RULES · Operativo §3.1 "parametrizar sin programar" · DEC P-9, P-11, P-13
const TABS = [
  { id: "pagos", label: "Pagos y apartados", icon: "payments" },
  { id: "cancelacion", label: "Cancelación", icon: "event_busy" },
  { id: "descuentos", label: "Descuentos y cupones", icon: "loyalty" },
  { id: "aforo", label: "Aforo y extras", icon: "groups" },
  { id: "impuestos", label: "Impuestos y recargos", icon: "receipt_long" },
  { id: "invitados", label: "Invitados y recepción", icon: "how_to_reg" },
] as const;
type Tab = (typeof TABS)[number]["id"];

// Un campo borrado se queda vacío: Number("") es 0 y luego se ve «072». Si se guarda así, el core-api lo rechaza.
const whole = (v: string | number) => (v === "" ? "" : Number(v)) as number;

export default function RulesPage() {
  const { isAdmin, hasModule } = usePortal();
  const [saved, setSaved] = useState<BusinessRules | null>(null);
  const [rules, setRules] = useState<BusinessRules | null>(null);
  const [tab, setTab] = useState<Tab>("pagos");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  const load = useCallback(() => {
    api<BusinessRules>("/business-rules").then((r) => { setSaved(r); setRules(r); }).catch((e) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  if (!rules || !saved) return <main className="p-4 md:p-8 text-on-surface-variant">{error || "Cargando reglas…"}</main>;

  const dirty = JSON.stringify(rules) !== JSON.stringify(saved);
  const set = <K extends keyof BusinessRules>(k: K, v: BusinessRules[K]) => { setError(""); setRules({ ...rules, [k]: v }); };
  const sum = paymentsSum(rules);

  async function save() {
    setBusy(true);
    setError("");
    try {
      const now = await api<BusinessRules>("/business-rules");
      const merged = mergeRules(rules!, saved!, now);
      if (merged.conflicts.length) {
        setSaved(now);
        setRules(merged.rules);
        setNotice("");
        setError("Otra persona cambió estas mismas reglas mientras tanto. Ya ves lo que guardó; revisa y vuelve a poner lo tuyo si hace falta.");
        return;
      }
      const { updated_at: _, ...body } = merged.rules;
      const r = await api<BusinessRules>("/business-rules", { method: "PUT", body: JSON.stringify(body) });
      setSaved(r);
      setRules(r);
      setNotice("Reglas guardadas. Los borradores de cotización se recalculan con ellas.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo guardar");
    } finally {
      setBusy(false);
    }
  }

  const card = "rounded-card border border-outline bg-surface p-6 shadow-card";
  const num = (value: string | number, onChange: (v: string) => void, label: string, suffix = "", step = "1") => (
    <label className="block space-y-1">
      <span className="text-label text-on-surface-variant">{label}</span>
      <span className="relative block">
        <input type="number" min={0} step={step} value={value} onChange={(e) => onChange(e.target.value)} className={`${inputCls} h-11 pr-14 text-lg font-semibold`} />
        {suffix && <span className="absolute right-3 top-2.5 text-on-surface-variant">{suffix}</span>}
      </span>
    </label>
  );

  return (
    <main className="flex-1 overflow-y-auto bg-background px-4 pb-28 pt-6 md:px-8">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-outline/60 pb-5">
        <div>
          <h1 className="font-display text-[32px] leading-10 text-on-surface">Reglas de negocio</h1>
          <p className="mt-1 text-on-surface-variant">Se aplican automáticamente en el cotizador. {!isAdmin && "Solo el administrador las cambia."}</p>
        </div>
        {saved.updated_at && <p className="text-label text-on-surface-variant">Última modificación: {dateTime(saved.updated_at)}</p>}
      </div>

      <div role="tablist" aria-label="Secciones de reglas" className="mt-4 flex gap-1 overflow-x-auto border-b border-outline/60">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`flex items-center gap-2 whitespace-nowrap border-b-2 px-3 py-3 font-semibold 2xl:px-4 ${tab === t.id ? "border-navy text-on-surface" : "border-transparent text-on-surface-variant hover:text-on-surface"}`}
          >
            <span className="material-symbols-outlined text-xl" aria-hidden>{t.icon}</span>
            {t.label}
          </button>
        ))}
      </div>

      <fieldset disabled={!isAdmin} className="mt-6 space-y-6">
        {tab === "pagos" && (
          <>
            <section className={card} aria-label="Esquema de pagos">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-xl font-bold">Esquema de pagos predeterminado</h2>
                  <p className="text-on-surface-variant">Anticipo, segundo pago y liquidación.</p>
                </div>
                <span className={`rounded-full px-3 py-1 font-semibold ${sum === 100 ? "bg-success-bg text-success" : "bg-error-bg text-error"}`}>
                  Suma total: {sum}% de la cotización
                </span>
              </div>
              <div className="mt-5 flex h-2 gap-1 overflow-hidden rounded-full bg-surface-high" aria-hidden>
                <div className="bg-gold" style={{ width: `${rules.deposit_percentage}%` }} />
                <div className="bg-navy" style={{ width: `${rules.second_payment_percentage}%` }} />
                <div className="bg-gold-soft" style={{ width: `${rules.final_payment_percentage}%` }} />
              </div>
              <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-3">
                <div className="space-y-3 rounded-card border border-outline p-5">
                  <p className="text-label uppercase tracking-wider text-on-surface-variant">Paso 1 · Anticipo · al aceptar</p>
                  {num(rules.deposit_percentage, (v) => set("deposit_percentage", v), "Porcentaje", "%")}
                  <p className="text-label text-on-surface-variant">Bloquea la fecha en definitiva.</p>
                </div>
                <div className="space-y-3 rounded-card border border-outline p-5">
                  <p className="text-label uppercase tracking-wider text-on-surface-variant">Paso 2 · Segundo pago</p>
                  {num(rules.second_payment_percentage, (v) => set("second_payment_percentage", v), "Porcentaje", "%")}
                  {num(rules.second_payment_days_before, (v) => set("second_payment_days_before", whole(v)), "Días antes del evento", "días")}
                </div>
                <div className="space-y-3 rounded-card border border-outline p-5">
                  <p className="text-label uppercase tracking-wider text-on-surface-variant">Paso 3 · Liquidación</p>
                  {num(rules.final_payment_percentage, (v) => set("final_payment_percentage", v), "Porcentaje", "%")}
                  {num(rules.final_payment_days_before, (v) => set("final_payment_days_before", whole(v)), "Días antes del evento", "días")}
                </div>
              </div>
            </section>
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <section className={card} aria-label="Apartado tentativo">
                <h2 className="text-xl font-bold">Apartado tentativo</h2>
                <p className="mb-4 text-on-surface-variant">Tiempo que un lead puede reservar una fecha sin anticipo.</p>
                {num(rules.tentative_hold_hours, (v) => set("tentative_hold_hours", whole(v)), "Mantener la fecha apartada", "horas")}
              </section>
              <section className={card} aria-label="Vigencia de cotización">
                <h2 className="text-xl font-bold">Vigencia de cotización</h2>
                <p className="mb-4 text-on-surface-variant">Días que se garantizan los precios de una propuesta.</p>
                {num(rules.quote_validity_days, (v) => set("quote_validity_days", whole(v)), "Días de validez", "días")}
              </section>
            </div>
          </>
        )}

        {tab === "cancelacion" && (
          <section className={card} aria-label="Política de cancelación">
            <h2 className="text-xl font-bold">Política de cancelación</h2>
            <p className="mb-4 text-on-surface-variant">Reembolso según los días de anticipación con que se cancela. Se usa el primer tramo que se cumple.</p>
            <Tiers
              rows={rules.cancellation_policy_json.map((t) => [t.min_days_before, t.refund_percentage])}
              labels={["Desde (días antes del evento)", "Reembolso (%)"]}
              onChange={(rows) => set("cancellation_policy_json", rows.map(([a, b]) => ({ min_days_before: whole(a), refund_percentage: b })))}
              blank={[0, 0]}
            />
          </section>
        )}

        {tab === "descuentos" && (
          <>
            <section className={card} aria-label="Descuentos por volumen">
              <h2 className="text-xl font-bold">Descuentos por volumen de invitados</h2>
              <p className="mb-4 text-on-surface-variant">Se aplica el tramo más alto alcanzado. No se acumula con un cupón: gana el mayor.</p>
              <Tiers
                rows={rules.volume_discount_tiers.map((t) => [t.min_guests, t.discount_percentage])}
                labels={["Desde (invitados)", "Descuento (%)"]}
                onChange={(rows) => set("volume_discount_tiers", rows.map(([a, b]) => ({ min_guests: whole(a), discount_percentage: b })))}
                blank={[1, 0]}
              />
              <fieldset className="mt-5">
                <legend className="font-semibold">Se aplica sobre los conceptos de</legend>
                <p className="text-label text-on-surface-variant">Por defecto, lo que se cobra por persona: banquete y bebidas.</p>
                <div className="mt-2 grid grid-cols-2 gap-2 md:grid-cols-3">
                  {(Object.keys(CATEGORY_LABEL) as CatalogCategory[]).map((c) => (
                    <label key={c} className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        className="h-5 w-5 accent-gold"
                        checked={rules.volume_discount_categories.includes(c)}
                        onChange={(e) => set("volume_discount_categories", e.target.checked ? [...rules.volume_discount_categories, c] : rules.volume_discount_categories.filter((x) => x !== c))}
                      />
                      {CATEGORY_LABEL[c]}
                    </label>
                  ))}
                </div>
              </fieldset>
            </section>
            <Coupons isAdmin={isAdmin} onError={setNotice} />
          </>
        )}

        {tab === "aforo" && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section className={card} aria-label="Aforo">
              <h2 className="text-xl font-bold">Tolerancia de aforo</h2>
              <p className="mb-4 text-on-surface-variant">Invitados de cortesía sin costo y cobro por persona excedente.</p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {num(rules.guest_tolerance_percentage, (v) => set("guest_tolerance_percentage", v), "Tolerancia", "%", "0.01")}
                {num(rules.extra_guest_price, (v) => set("extra_guest_price", v), "Costo por persona excedente", "MXN", "0.01")}
              </div>
            </section>
            <OvertimeItems />
          </div>
        )}

        {tab === "impuestos" && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section className={card} aria-label="Impuestos">
              <h2 className="text-xl font-bold">IVA</h2>
              <p className="mb-4 text-on-surface-variant">Se desglosa en la cotización sobre el subtotal neto.</p>
              {num(rules.tax_percentage, (v) => set("tax_percentage", v), "Tasa de IVA", "%", "0.01")}
            </section>
            <section className={card} aria-label="Recargo por fecha festiva">
              <h2 className="text-xl font-bold">Recargo por fecha festiva</h2>
              <p className="mb-4 text-on-surface-variant">Se aplica a la renta del recinto en días festivos.</p>
              {num(rules.holiday_surcharge_percentage, (v) => set("holiday_surcharge_percentage", v), "Recargo", "%", "0.01")}
            </section>
            <Holidays
              custom={rules.custom_holidays}
              excluded={rules.excluded_legal_holidays}
              onChange={(custom, excluded) => setRules({ ...rules, custom_holidays: custom, excluded_legal_holidays: excluded })}
            />
          </div>
        )}

        {tab === "invitados" && (
          <>
            <section className={card} aria-label="Listas de invitados">
              <h2 className="text-xl font-bold">Listas de invitados</h2>
              <p className="mb-4 text-on-surface-variant">Se revisan al subir el Excel y al editar una fila. Las filas que ya existen no cambian.</p>
              <div className="max-w-xs">
                <label className="block space-y-1">
                  <span className="text-label text-on-surface-variant">Máximo de pases por invitación</span>
                  <input type="number" min={1} max={20} value={rules.max_party_size || ""} onChange={(e) => set("max_party_size", Number(e.target.value))} aria-describedby="max-pases" className={`${inputCls} h-11 text-lg font-semibold`} />
                  <span id="max-pases" className="block text-label font-normal text-on-surface-variant">De 1 a 20.</span>
                </label>
              </div>
              <label className="mt-4 flex items-start gap-2">
                <input type="checkbox" className="mt-0.5 h-5 w-5 accent-gold" checked={rules.warn_over_capacity} onChange={(e) => set("warn_over_capacity", e.target.checked)} />
                Avisar al subir la lista si trae más personas que el aforo contratado
              </label>
            </section>
            {isAdmin && hasModule("CHECKIN_QR") && <Workers />}
          </>
        )}
      </fieldset>

      {/* sin cambios pendientes no hay barra: el aviso de que otra persona cambió lo mismo va solo */}
      {error && !dirty && (
        <div role="alert" className="fixed bottom-6 right-6 z-40 max-w-sm rounded-card border border-error/40 bg-error-bg px-4 py-3 text-error shadow-card">
          {error}
          <button type="button" className="ml-3 font-semibold underline" onClick={() => setError("")}>Entendido</button>
        </div>
      )}
      {isAdmin && dirty && (
        <div className="fixed inset-x-0 bottom-0 z-20 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t border-outline bg-surface px-4 py-4 md:left-sidebar md:px-8 shadow-card">
          <div>
            <p className="font-semibold">Tienes cambios sin guardar</p>
            {error ? <p role="alert" className="text-error">{error}</p> : <p className="text-label text-on-surface-variant">Al guardar se recalculan las cotizaciones en borrador.</p>}
          </div>
          <div className="flex gap-3">
            <button type="button" onClick={() => { setRules(saved); setError(""); }} className="h-11 rounded-control border border-outline px-5 font-semibold hover:bg-surface-low">Descartar</button>
            <button type="button" disabled={busy} onClick={save} className="flex h-11 items-center gap-2 rounded-control bg-gold px-6 font-semibold text-white hover:bg-gold-ink disabled:opacity-60">
              <span className="material-symbols-outlined" aria-hidden>check</span>
              {busy ? "Guardando…" : "Guardar cambios"}
            </button>
          </div>
        </div>
      )}

      {notice && (
        <div role="status" className="fixed bottom-24 right-6 z-40 max-w-sm rounded-card bg-navy px-4 py-3 text-white shadow-card">
          {notice}
          <button className="ml-3 underline" onClick={() => setNotice("")}>Cerrar</button>
        </div>
      )}
    </main>
  );
}

// Tabla de tramos editable (cancelación y volumen)
// DEC 05/11/2026: festivos de ley calculados por año (la API los da) + fechas propias del salón y exclusiones
function Holidays({ custom, excluded, onChange }: { custom: string[]; excluded: string[]; onChange: (custom: string[], excluded: string[]) => void }) {
  const [year, setYear] = useState(salonYear());
  const [legal, setLegal] = useState<{ date: string; name: string; key: string }[]>([]);
  const [next, setNext] = useState("");
  const [yearly, setYearly] = useState(true);

  useEffect(() => {
    api<{ date: string; name: string; source: string; key: string }[]>(`/business-rules/holidays?year=${year}`)
      .then((days) => setLegal(days.filter((d) => d.source === "LEY")))
      .catch(() => setLegal([]));
  }, [year]);

  // las fechas propias se muestran con el estado local (incluye cambios sin guardar)
  const own = custom
    .map((v) => ({ value: v, date: v.length === 5 ? `${year}-${v}` : v }))
    // ida y vuelta: descarta el 29/02 en años no bisiestos (Date lo correría al 1/03)
    .filter((o) => o.date.startsWith(`${year}-`) && new Date(`${o.date}T00:00:00Z`).toISOString().startsWith(o.date));
  const rows = [
    ...legal.map((d) => ({ ...d, own: false, value: d.key })),
    ...own.map((o) => ({ date: o.date, name: o.value.length === 5 ? "Fecha del salón · cada año" : "Fecha del salón · una vez", key: o.value, own: true, value: o.value })),
  ].sort((a, b) => a.date.localeCompare(b.date));
  const toAdd = next ? (yearly ? next.slice(5) : next) : "";

  return (
    <section className="rounded-card border border-outline bg-surface p-6 shadow-card lg:col-span-2" aria-label="Días festivos">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold">Días festivos</h2>
          <p className="text-on-surface-variant">Los de ley (art. 74 LFT) + 31 de diciembre se calculan solos para cada año. Agrega fechas propias o desactiva las que no te apliquen.</p>
        </div>
        <div className="flex items-center gap-1" role="group" aria-label="Año">
          <button type="button" aria-label="Año anterior" onClick={() => setYear(year - 1)} className="rounded-control p-2 hover:bg-surface-low"><span className="material-symbols-outlined" aria-hidden>chevron_left</span></button>
          <span className="w-16 text-center text-lg font-bold" aria-live="polite">{year}</span>
          <button type="button" aria-label="Año siguiente" onClick={() => setYear(year + 1)} className="rounded-control p-2 hover:bg-surface-low"><span className="material-symbols-outlined" aria-hidden>chevron_right</span></button>
        </div>
      </div>
      <ul className="mt-4 divide-y divide-outline/60">
        {rows.map((r) => {
          const off = !r.own && excluded.includes(r.key);
          return (
            <li key={`${r.date}-${r.key}`} className={`flex items-center justify-between gap-3 py-2 ${off ? "text-on-surface-variant line-through" : ""}`}>
              <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="w-24 font-semibold">{shortDate(r.date)}</span>
                {r.name}
                <span className={`rounded-full px-2 py-0.5 text-label no-underline ${r.own ? "bg-gold-soft/40 text-gold-ink" : "bg-surface-high"}`}>{r.own ? "Del salón" : "Ley"}</span>
              </span>
              {r.own ? (
                <button type="button" onClick={() => onChange(custom.filter((v) => v !== r.value), excluded)} className="font-semibold text-error hover:underline">Quitar</button>
              ) : (
                <label className="flex items-center gap-2 no-underline">
                  <input
                    type="checkbox"
                    className="h-5 w-5 accent-gold"
                    checked={!off}
                    aria-label={`Aplicar ${r.name}`}
                    onChange={(e) => onChange(custom, e.target.checked ? excluded.filter((k) => k !== r.key) : [...excluded, r.key])}
                  />
                  Aplica
                </label>
              )}
            </li>
          );
        })}
      </ul>
      <div className="mt-4 flex flex-wrap items-end gap-3 rounded-card bg-surface-low p-4">
        <label className="space-y-1">
          <span className="text-label text-on-surface-variant">Nueva fecha del salón</span>
          <input type="date" value={next} onChange={(e) => setNext(e.target.value)} className={inputCls} />
        </label>
        <label className="flex h-10 items-center gap-2">
          <input type="checkbox" className="h-5 w-5 accent-gold" checked={yearly} onChange={(e) => setYearly(e.target.checked)} />
          Repetir cada año
        </label>
        <button
          type="button"
          disabled={!toAdd || custom.includes(toAdd)}
          onClick={() => { onChange([...custom, toAdd], excluded); setNext(""); }}
          className="h-10 rounded-control border border-outline bg-surface px-4 font-semibold disabled:opacity-50"
        >
          Agregar fecha
        </button>
      </div>
    </section>
  );
}

// Horas extra = insumos del catálogo cobrados POR_HORA (DEC "Unidades de cobro: 6")
function OvertimeItems() {
  const [items, setItems] = useState<CatalogItem[]>([]);
  useEffect(() => { api<CatalogItem[]>("/catalog/items").then(setItems).catch(() => {}); }, []);
  const overtime = items.filter((i) => i.charge_unit === "POR_HORA" || /desalojo/i.test(i.item_name));
  return (
    <section className="rounded-card border border-outline bg-surface p-6 shadow-card" aria-label="Horas extra">
      <h2 className="text-xl font-bold">Horas extra y penalizaciones</h2>
      <p className="mb-4 text-on-surface-variant">Viven en el catálogo como insumos por hora y se agregan a la cotización como cualquier concepto.</p>
      <ul className="divide-y divide-outline/60">
        {overtime.map((i) => (
          <li key={i.id} className="flex items-center justify-between gap-3 py-2">
            <span>{i.item_name}</span>
            <span className="whitespace-nowrap font-semibold">{cents(i.unit_price)} <span className="text-label font-medium text-on-surface-variant">{CHARGE_UNIT_LABEL[i.charge_unit]}</span></span>
          </li>
        ))}
        {overtime.length === 0 && <li className="py-2 text-on-surface-variant">Aún no hay insumos por hora en el catálogo.</li>}
      </ul>
      <Link href="/catalogo" className="mt-3 inline-block font-semibold text-gold hover:underline">Modificar tarifas en el catálogo →</Link>
    </section>
  );
}

// Cupones (tabla COUPONS, P-9): se guardan al momento, no con la barra de cambios
function Coupons({ isAdmin, onError }: { isAdmin: boolean; onError: (m: string) => void }) {
  const [coupons, setCoupons] = useState<Coupon[]>([]);
  const load = useCallback(() => { api<Coupon[]>("/coupons").then(setCoupons).catch(() => {}); }, []);
  useEffect(load, [load]);
  const inFlight = useRef(false);

  async function create(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (inFlight.current) return;
    inFlight.current = true;
    const form = e.currentTarget;
    const f = new FormData(form);
    try {
      await api("/coupons", {
        method: "POST",
        body: JSON.stringify({
          code: String(f.get("code")).trim(),
          discount_percentage: String(f.get("discount_percentage")),
          valid_until: String(f.get("valid_until")) || null,
          max_uses: f.get("max_uses") ? Number(f.get("max_uses")) : null,
        }),
      });
      form.reset();
      load();
    } catch (err) {
      onError(err instanceof Error ? err.message : "No se pudo crear el cupón");
    } finally {
      inFlight.current = false;
    }
  }

  async function toggle(c: Coupon) {
    try {
      await api(`/coupons/${c.id}`, { method: "PATCH", body: JSON.stringify({ active: !c.active }) });
      load();
    } catch (err) {
      onError(err instanceof Error ? err.message : "No se pudo actualizar el cupón");
    }
  }

  return (
    <section className="rounded-card border border-outline bg-surface p-6 shadow-card" aria-label="Cupones">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-bold">Cupones</h2>
        <span className="rounded-full bg-gold-soft px-3 py-0.5 text-label text-gold-ink">{coupons.filter((c) => c.active).length} activos</span>
      </div>
      <p className="mb-4 text-on-surface-variant">Código promocional en la cotización. No acumulables entre sí ni con el volumen.</p>
      <ul className="space-y-2">
        {coupons.map((c) => (
          <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 rounded-control border border-outline/70 p-3">
            <div>
              <p className="font-mono font-bold">{c.code} <span className="ml-2 font-sans text-gold">{Number(c.discount_percentage)}% OFF</span></p>
              <p className="text-label text-on-surface-variant">
                {c.valid_until ? `Vigencia: ${shortDate(c.valid_until)}` : "Sin vencimiento"} · {c.uses}{c.max_uses ? ` de ${c.max_uses}` : ""} usados
              </p>
            </div>
            <label className="flex items-center gap-2">
              <input type="checkbox" className="h-5 w-5 accent-gold" checked={c.active} disabled={!isAdmin} onChange={() => toggle(c)} />
              Activo
            </label>
          </li>
        ))}
        {coupons.length === 0 && <li className="text-on-surface-variant">Sin cupones.</li>}
      </ul>
      {isAdmin && (
        <form onSubmit={create} className="mt-4 grid grid-cols-2 gap-3 rounded-card bg-surface-low p-4 md:grid-cols-4">
          <label className="space-y-1"><span className="text-label text-on-surface-variant">Código *</span>
            <input name="code" required minLength={3} maxLength={40} pattern="[A-Za-z0-9_\-]+" className={inputCls} /></label>
          <label className="space-y-1"><span className="text-label text-on-surface-variant">Descuento (%) *</span>
            <input name="discount_percentage" required type="number" min={0} max={100} step="0.01" className={inputCls} /></label>
          <label className="space-y-1"><span className="text-label text-on-surface-variant">Vigencia</span>
            <input name="valid_until" type="date" className={inputCls} /></label>
          <label className="space-y-1"><span className="text-label text-on-surface-variant">Usos máximos</span>
            <input name="max_uses" type="number" min={1} className={inputCls} /></label>
          <button className="col-span-2 h-10 rounded-control bg-gold font-semibold text-white hover:bg-gold-ink md:col-span-4">+ Crear cupón</button>
        </form>
      )}
    </section>
  );
}
