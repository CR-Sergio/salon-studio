"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { api, leadName, QUOTATION_STATUS_CLS, QUOTATION_STATUS_LABEL, type Lead, type QuotationSummary } from "@/lib/api";
import { cents, shortDate } from "@/lib/format";

// Cotizador · lista de cotizaciones del tenant y alta desde un lead (SRS §6 Fase 1 · Operativo §2.2)
export default function QuotationsPage() {
  const router = useRouter();
  const [quotes, setQuotes] = useState<QuotationSummary[] | null>(null);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [error, setError] = useState("");
  const inFlight = useRef(false);

  useEffect(() => {
    api<QuotationSummary[]>("/quotations").then(setQuotes).catch((e) => setError(e.message));
    api<Lead[]>("/crm/leads").then(setLeads).catch(() => {});
  }, []);

  const name = (id: string) => {
    const l = leads.find((x) => x.id === id);
    return l ? leadName(l) : "Lead archivado";
  };

  async function create(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (inFlight.current) return;
    inFlight.current = true; // si sale bien se queda puesto: la pantalla ya va a la cotización
    try {
      const q = await api<QuotationSummary>("/quotations", { method: "POST", body: JSON.stringify({ lead_id: new FormData(e.currentTarget).get("lead_id") }) });
      router.push(`/cotizador/${q.id}`);
    } catch (err) {
      inFlight.current = false;
      setError(err instanceof Error ? err.message : "No se pudo crear la cotización");
    }
  }

  return (
    <main className="flex-1 overflow-y-auto bg-background px-4 pb-10 pt-6 md:px-8">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-outline/60 pb-5">
        <div>
          <h1 className="font-display text-[32px] leading-10 md:text-[40px] md:leading-[48px] text-on-surface">Cotizador</h1>
          <p className="mt-1 text-on-surface-variant">Propuestas armadas desde el catálogo activo con las reglas de negocio aplicadas.</p>
        </div>
        <form onSubmit={create} className="flex w-full items-end gap-2 sm:w-auto">
          <label className="min-w-0 flex-1 space-y-1 sm:w-72">
            <span className="text-label text-on-surface-variant">Nueva cotización para</span>
            <select name="lead_id" required defaultValue="" className={inputCls}>
              <option value="" disabled>Elige un lead</option>
              {leads.map((l) => <option key={l.id} value={l.id}>{leadName(l)}</option>)}
            </select>
          </label>
          <button className="flex h-10 items-center gap-2 rounded-full bg-gold px-5 font-medium text-white hover:bg-gold-ink">
            Crear
          </button>
        </form>
      </div>

      {error && <p role="alert" className="mt-4 rounded-card bg-error-bg p-3 text-error">{error}</p>}
      {quotes === null && !error && <p className="mt-6 text-on-surface-variant">Cargando cotizaciones…</p>}
      {quotes?.length === 0 && <p className="mt-6 rounded-card border border-dashed border-outline bg-surface p-10 text-center">Aún no hay cotizaciones.</p>}
      {!!quotes?.length && (
        <div className="mt-6 overflow-x-auto rounded-card border border-outline bg-surface shadow-card">
          <table className="w-full whitespace-nowrap text-left">
            <thead className="text-label text-on-surface-variant">
              <tr>
                <th className="px-5 py-3.5">Folio</th><th className="px-5 py-3.5">Cliente</th><th className="px-5 py-3.5">Fecha del evento</th>
                <th className="px-5 py-3.5">Estado</th><th className="px-5 py-3.5">Vigencia</th><th className="px-5 py-3.5 text-right">Total</th>
              </tr>
            </thead>
            <tbody>
              {quotes.map((q) => (
                <tr key={q.id} className="border-t border-outline/60 hover:bg-surface-low">
                  <td className="px-5 py-3.5"><Link href={`/cotizador/${q.id}`} className="font-medium text-gold hover:underline">{q.quote_number}</Link></td>
                  <td className="min-w-48 whitespace-normal px-5 py-3.5 [overflow-wrap:anywhere]">{name(q.lead_id)}</td>
                  <td className="px-5 py-3.5">{q.event_date ? shortDate(q.event_date) : "—"}</td>
                  <td className="px-5 py-3.5"><span className={`rounded-full px-2.5 py-1 text-label ${QUOTATION_STATUS_CLS[q.status]}`}>{QUOTATION_STATUS_LABEL[q.status]}</span></td>
                  <td className="px-5 py-3.5">{q.valid_until ? shortDate(q.valid_until) : "—"}</td>
                  <td className="px-5 py-3.5 text-right font-medium">{cents(q.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
