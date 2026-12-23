"use client";

// Las mismas reglas que edita el salón en /reglas (SRS §4 BUSINESS_RULES · Operativo §3.1), por empresa.
import { useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { CATEGORY_LABEL, type BusinessRules, type CatalogCategory } from "@/lib/api";
import { shortDate } from "@/lib/format";
import type { Draft, SectionId } from "./draft";
import { Card, Field, Icon, ghost, type Set } from "./fields";

const LEGAL: [string, string][] = [
  ["ANIO_NUEVO", "Año Nuevo"], ["CONSTITUCION", "Día de la Constitución"], ["BENITO_JUAREZ", "Natalicio de Benito Juárez"],
  ["TRABAJO", "Día del Trabajo"], ["INDEPENDENCIA", "Día de la Independencia"], ["TRANSMISION_PODER", "Transmisión del Poder Ejecutivo"],
  ["REVOLUCION", "Día de la Revolución"], ["NAVIDAD", "Navidad"], ["FIN_DE_ANIO", "Fin de año"],
];

type Props = { section: SectionId; draft: Draft; set: Set };

export function RulesSection({ section, draft, set }: Props) {
  const r = draft.rules;
  const up = <K extends keyof BusinessRules>(k: K, v: BusinessRules[K]) => set("rules", (now) => ({ ...now, [k]: v }));
  const pct = (k: keyof BusinessRules, label: string, hint?: string) => (
    <Field label={label} hint={hint} setting={`rules.${k}`} type="number" min={0} max={100} step="0.01" suffix="%" value={r[k] as string} onChange={(v) => up(k, v)} />
  );
  const whole = (k: keyof BusinessRules, label: string, suffix: string) => (
    <Field label={label} setting={`rules.${k}`} type="number" min={0} suffix={suffix} value={r[k] as number} onChange={(v) => up(k, Number(v))} />
  );
  // Cambiar anticipo o 2.º pago acomoda la liquidación para que siempre sumen 100
  const share = (k: "deposit_percentage" | "second_payment_percentage", v: string) =>
    set("rules", (now) => {
      const next = { ...now, [k]: v };
      const rest = 100 - Number(next.deposit_percentage) - Number(next.second_payment_percentage);
      return { ...next, final_payment_percentage: String(+rest.toFixed(2)) };
    });

  if (section === "pagos") {
    const sum = Number(r.deposit_percentage) + Number(r.second_payment_percentage) + Number(r.final_payment_percentage);
    const share_ = (k: "deposit_percentage" | "second_payment_percentage", label: string, hint: string) => (
      <Field label={label} hint={hint} setting={`rules.${k}`} type="number" min={0} max={100} suffix="%" value={r[k]} onChange={(v) => share(k, v)} />
    );
    return (
      <div className="space-y-4">
        <Card title="Los tres pagos">
          <p className={`mb-3 inline-block rounded-full px-3 py-1 font-semibold ${sum === 100 ? "bg-success-bg text-success" : "bg-error-bg text-error"}`}>Suman {sum} %</p>
          <div className="grid gap-4 sm:grid-cols-2">
            {share_("deposit_percentage", "Anticipo", "Se paga al aceptar.")}
            <span className="hidden sm:block" />
            {share_("second_payment_percentage", "Segundo pago", "La liquidación se ajusta sola.")}
            {whole("second_payment_days_before", "Vence antes del evento", "días")}
            {pct("final_payment_percentage", "Liquidación")}
            {whole("final_payment_days_before", "Vence antes del evento", "días")}
          </div>
        </Card>
        <Card title="Plazos de la cotización">
          <div className="grid gap-4 sm:grid-cols-2">
            {whole("tentative_hold_hours", "Apartar la fecha sin anticipo", "horas")}
            {whole("quote_validity_days", "Vigencia de la cotización", "días")}
          </div>
        </Card>
      </div>
    );
  }

  if (section === "cancelacion")
    return (
      <Card title="Reembolso por anticipación" note="Se usa el primer renglón que se cumple." setting="rules.cancellation_policy_json">
        <Tiers rows={r.cancellation_policy_json.map((t) => [t.min_days_before, t.refund_percentage])} labels={["Desde (días antes)", "Reembolso (%)"]}
          onChange={(rows) => up("cancellation_policy_json", rows.map(([a, b]) => ({ min_days_before: Number(a), refund_percentage: b })))} />
      </Card>
    );

  if (section === "invitados")
    return (
      <div className="space-y-4">
        <Card title="Invitados de más">
          <div className="grid gap-4 sm:grid-cols-2">
            {pct("guest_tolerance_percentage", "Tolerancia sin costo")}
            <Field label="Precio por invitado extra" setting="rules.extra_guest_price" type="number" min={0} step="0.01" suffix="MXN" value={r.extra_guest_price}
              onChange={(v) => up("extra_guest_price", v)} />
          </div>
        </Card>
        <Card title="Descuentos por volumen" note="Se aplica el renglón más alto que se alcance." setting="rules.volume_discount_tiers">
          <Tiers rows={r.volume_discount_tiers.map((t) => [t.min_guests, t.discount_percentage])} labels={["Desde (invitados)", "Descuento (%)"]}
            onChange={(rows) => up("volume_discount_tiers", rows.map(([a, b]) => ({ min_guests: Number(a), discount_percentage: b })))} />
        </Card>
        <Card title="El descuento se aplica a" setting="rules.volume_discount_categories">
          <div className="grid gap-2 sm:grid-cols-2">
            {(Object.keys(CATEGORY_LABEL) as CatalogCategory[]).map((c) => (
              <label key={c} className="flex items-center gap-2">
                <input type="checkbox" className="h-5 w-5 accent-gold" checked={r.volume_discount_categories.includes(c)}
                  onChange={(e) => up("volume_discount_categories", e.target.checked ? [...r.volume_discount_categories, c] : r.volume_discount_categories.filter((x) => x !== c))} />
                {CATEGORY_LABEL[c]}
              </label>
            ))}
          </div>
        </Card>
      </div>
    );

  return (
    <div className="space-y-4">
      <Card title="Impuesto y recargo">
        <div className="grid gap-4 sm:grid-cols-2">
          {pct("tax_percentage", "IVA", "Se suma al subtotal ya con descuentos.")}
          {pct("holiday_surcharge_percentage", "Recargo en día festivo", "Sobre la renta del recinto.")}
        </div>
      </Card>
      <CustomHolidays dates={r.custom_holidays} onChange={(v) => up("custom_holidays", v)} />
      <Card title="Festivos de ley que sí cobran recargo" note="Desmarca los que no aplican." setting="rules.excluded_legal_holidays">
        <div className="grid gap-2 sm:grid-cols-2">
          {LEGAL.map(([key, name]) => (
            <label key={key} className="flex items-center gap-2">
              <input type="checkbox" className="h-5 w-5 accent-gold" checked={!r.excluded_legal_holidays.includes(key)}
                onChange={(e) => up("excluded_legal_holidays", e.target.checked ? r.excluded_legal_holidays.filter((k) => k !== key) : [...r.excluded_legal_holidays, key])} />
              {name}
            </label>
          ))}
        </div>
      </Card>
    </div>
  );
}

function CustomHolidays({ dates, onChange }: { dates: string[]; onChange: (v: string[]) => void }) {
  const [next, setNext] = useState("");
  const [yearly, setYearly] = useState(true);
  const value = next && (yearly ? next.slice(5) : next);
  return (
    <Card title="Fechas especiales de la empresa" note="Por ejemplo 14 de febrero. Cobran el mismo recargo." setting="rules.custom_holidays">
      <ul className="mb-3 flex flex-wrap gap-2">
        {dates.map((d) => (
          <li key={d} className="flex items-center gap-1 rounded-full bg-gold-soft/50 py-1 pl-3 pr-1 text-gold-ink">
            {d.length === 5 ? `${d.slice(3)}/${d.slice(0, 2)} · cada año` : shortDate(d)}
            <button type="button" aria-label={`Quitar ${d}`} onClick={() => onChange(dates.filter((x) => x !== d))} className="grid h-6 w-6 place-items-center rounded-full hover:bg-surface">
              <Icon name="close" className="text-base" />
            </button>
          </li>
        ))}
        {dates.length === 0 && <li className="text-on-surface-variant">Ninguna todavía.</li>}
      </ul>
      <div className="flex flex-wrap items-end gap-3">
        <label className="space-y-1">
          <span className="block text-label text-on-surface-variant">Fecha</span>
          <input type="date" value={next} onChange={(e) => setNext(e.target.value)} className={inputCls} />
        </label>
        <label className="flex h-10 items-center gap-2">
          <input type="checkbox" className="h-5 w-5 accent-gold" checked={yearly} onChange={(e) => setYearly(e.target.checked)} />
          Cada año
        </label>
        <button type="button" disabled={!value || dates.includes(value)} onClick={() => { onChange([...dates, value]); setNext(""); }} className={ghost}>Agregar fecha</button>
      </div>
    </Card>
  );
}

function Tiers({ rows, labels, onChange }: { rows: (string | number)[][]; labels: [string, string]; onChange: (rows: (string | number)[][]) => void }) {
  const update = (i: number, j: number, v: string) => onChange(rows.map((r, k) => (k === i ? r.map((x, m) => (m === j ? v : x)) : r)));
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-[1fr_1fr_44px] gap-3 text-label text-on-surface-variant">
        <span>{labels[0]}</span><span>{labels[1]}</span><span />
      </div>
      {rows.map((r, i) => (
        <div key={i} className="grid grid-cols-[1fr_1fr_44px] gap-3">
          <input aria-label={`${labels[0]}, renglón ${i + 1}`} type="number" min={0} value={r[0]} onChange={(e) => update(i, 0, e.target.value)} className={inputCls} />
          <input aria-label={`${labels[1]}, renglón ${i + 1}`} type="number" min={0} max={100} step="0.01" value={r[1]} onChange={(e) => update(i, 1, e.target.value)} className={inputCls} />
          <button type="button" aria-label={`Quitar renglón ${i + 1}`} onClick={() => onChange(rows.filter((_, k) => k !== i))} className="rounded-control text-error hover:bg-error-bg">
            <Icon name="delete" />
          </button>
        </div>
      ))}
      <button type="button" onClick={() => onChange([...rows, [0, 0]])} className="font-semibold text-gold hover:underline">+ Agregar renglón</button>
    </div>
  );
}
