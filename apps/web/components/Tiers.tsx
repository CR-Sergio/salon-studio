import { inputCls } from "@/components/LeadForm";

// Un campo borrado se queda vacío: Number("") es 0 y luego se ve «072». Si se guarda así, el core-api lo rechaza.
export const whole = (v: string | number) => (v === "" ? "" : Number(v)) as number;

/** Renglones «desde N → tanto %» de cancelación y descuentos: /reglas y la configuración de una empresa. */
export function Tiers({ rows, labels, onChange, blank }: {
  rows: (string | number)[][]; labels: [string, string]; onChange: (rows: (string | number)[][]) => void; blank: [number, number];
}) {
  const update = (i: number, j: number, v: string) => onChange(rows.map((r, k) => (k === i ? r.map((x, m) => (m === j ? v : x)) : r)));
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_44px] items-end gap-3 text-label uppercase tracking-wider text-on-surface-variant">
        <span>{labels[0]}</span><span>{labels[1]}</span><span />
      </div>
      {rows.map((r, i) => (
        <div key={i} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_44px] gap-3">
          <input aria-label={`${labels[0]} (tramo ${i + 1})`} type="number" min={0} value={r[0]} onChange={(e) => update(i, 0, e.target.value)} className={inputCls} />
          <input aria-label={`${labels[1]} (tramo ${i + 1})`} type="number" min={0} max={100} step="0.01" value={r[1]} onChange={(e) => update(i, 1, e.target.value)} className={inputCls} />
          <button type="button" aria-label={`Quitar tramo ${i + 1}`} onClick={() => onChange(rows.filter((_, k) => k !== i))} className="rounded-control text-error hover:bg-error-bg">
            <span className="material-symbols-outlined" aria-hidden>delete</span>
          </button>
        </div>
      ))}
      <button type="button" onClick={() => onChange([...rows, blank])} className="font-semibold text-gold hover:underline">+ Agregar tramo</button>
    </div>
  );
}
