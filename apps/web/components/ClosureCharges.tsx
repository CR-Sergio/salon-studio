"use client";

import { useEffect, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { api, type CatalogItem, type ChargeUnit, type ClosureResult } from "@/lib/api";
import { cents } from "@/lib/format";

// A10 · Conciliación de consumos y cargos extraordinarios (Operativo §2.6, Q32): los extras salen del catálogo del salón, al precio de hoy
export interface ExtraLine { item: Pick<CatalogItem, "id" | "item_name" | "charge_unit">; quantity: string }

const UNIT: Record<ChargeUnit, string> = {
  POR_EVENTO: "evento", POR_PERSONA: "pax", POR_PIEZA: "pzas", POR_SERVICIO: "servicio", POR_HORA: "h", POR_MESA: "mesas",
};

type Props = { result: ClosureResult | null; editable: boolean; extras: ExtraLine[]; onChange: (x: ExtraLine[]) => void };

export function ClosureCharges({ result, editable, extras, onChange }: Props) {
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    if (editable) api<CatalogItem[]>("/catalog/items").then(setCatalog).catch(() => setError("No se pudo cargar el catálogo"));
  }, [editable]);
  const available = catalog.filter((c) => !c.archived_at && (Number(c.unit_price) > 0 || c.available_in_quoter) && !extras.some((x) => x.item.id === c.id));

  return (
    <section aria-labelledby="cargos-title" className="rounded-card border border-outline bg-surface p-6 shadow-card">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-outline/60 pb-4">
        <h2 id="cargos-title" className="flex items-center gap-3 text-card text-on-surface">
          <span className="material-symbols-outlined rounded-control bg-surface-low p-2 text-gold" aria-hidden>receipt_long</span>
          Conciliación de Consumos y Cargos Extraordinarios
        </h2>
        <span className="rounded-control bg-surface-low px-3 py-1 text-label text-on-surface-variant">Moneda: Pesos Mexicanos (MXN)</span>
      </div>

      {editable && (
        <div className="mt-4 space-y-3">
          {error && <p role="alert" className="text-error">{error}</p>}
          <label className="block space-y-1">
            <span className="text-label text-on-surface-variant">Agregar consumo del catálogo</span>
            <select value="" className={inputCls} onChange={(e) => {
              const item = catalog.find((c) => c.id === e.target.value);
              if (item) onChange([...extras, { item, quantity: "1" }]);
            }}>
              <option value="">Elige un concepto…</option>
              {available.map((c) => <option key={c.id} value={c.id}>{c.item_name} · {cents(c.unit_price)} / {UNIT[c.charge_unit]}</option>)}
            </select>
          </label>
          {extras.map((x) => (
            <div key={x.item.id} className="flex flex-wrap items-center gap-3 rounded-control bg-surface-low p-3">
              <span className="min-w-0 flex-1 font-semibold text-on-surface">{x.item.item_name}</span>
              <div className="w-28">
                <input type="number" min={0.01} step="0.01" required value={x.quantity} aria-label={`Cantidad de ${x.item.item_name}`}
                  onChange={(e) => onChange(extras.map((y) => (y.item.id === x.item.id ? { ...y, quantity: e.target.value } : y)))} className={inputCls} />
              </div>
              <span className="w-16 text-on-surface-variant">{UNIT[x.item.charge_unit]}</span>
              <button type="button" aria-label={`Quitar ${x.item.item_name}`} onClick={() => onChange(extras.filter((y) => y.item.id !== x.item.id))}
                className="rounded-control p-2 text-error hover:bg-error-bg">
                <span className="material-symbols-outlined" aria-hidden>delete</span>
              </button>
            </div>
          ))}
        </div>
      )}

      {!result ? (
        <p className="mt-4 text-on-surface-variant">{editable ? "Captura los asistentes reales para calcular los cargos." : "Se calculan al cerrar el evento."}</p>
      ) : (
        <>
          <div className="mt-5 overflow-x-auto rounded-card border border-outline">
            <table className="w-full text-left" aria-label="Cargos extraordinarios">
              <thead className="bg-surface-low text-label uppercase text-on-surface-variant">
                <tr>
                  <th scope="col" className="px-4 py-3">Concepto</th>
                  <th scope="col" className="px-4 py-3 text-center">Cant. / tiempo</th>
                  <th scope="col" className="px-4 py-3 text-right">Tarifa unitaria</th>
                  <th scope="col" className="px-4 py-3 text-right">Importe total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-outline/60">
                {result.lines.map((l) => (
                  <tr key={l.catalog_item_id ?? "excedente"}>
                    <td className="px-4 py-4 font-semibold">{l.name}</td>
                    <td className="px-4 py-4 text-center">{Number(l.quantity)} {UNIT[l.charge_unit]}</td>
                    <td className="px-4 py-4 text-right">{cents(l.unit_price)}</td>
                    <td className="px-4 py-4 text-right font-semibold">{cents(l.total)}</td>
                  </tr>
                ))}
                {result.lines.length === 0 && <tr><td colSpan={4} className="px-4 py-4 text-on-surface-variant">Sin cargos extraordinarios.</td></tr>}
              </tbody>
            </table>
          </div>
          <dl className="ml-auto mt-4 max-w-md space-y-2 rounded-card bg-surface-low p-4">
            <div className="flex justify-between"><dt className="text-on-surface-variant">Subtotal cargos extra</dt><dd>{cents(result.subtotal)}</dd></div>
            <div className="flex justify-between"><dt className="text-on-surface-variant">IVA trasladado ({Number(result.tax_percentage)} %)</dt><dd>{cents(result.tax)}</dd></div>
            <div className="flex justify-between border-t border-outline pt-2 font-semibold"><dt>Total cargos extraordinarios</dt><dd data-testid="a10-total">{cents(result.total)}</dd></div>
          </dl>
        </>
      )}
    </section>
  );
}
