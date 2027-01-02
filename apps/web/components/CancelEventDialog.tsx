"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { api, ApiError, type CancelResult, type CancellationQuote } from "@/lib/api";
import { cents, plural } from "@/lib/format";

// P-42 · Cancelar desde el portal (SPRINT11B_DISENO §5.1; Q12, Q13): el cálculo va antes de confirmar y el servidor lo repite al guardar
type Props = { eventId: string; title: string; onClose: () => void; onCancelled: (result: CancelResult) => void };

export function CancelEventDialog({ eventId, title, onClose, onCancelled }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const [quote, setQuote] = useState<CancellationQuote | null>(null);
  const [reason, setReason] = useState("");
  const [notify, setNotify] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const fetchQuote = useCallback(() => api<CancellationQuote>(`/events/${eventId}/cancellation`, { cache: "no-store" }).then(setQuote), [eventId]);
  useEffect(() => {
    if (!ref.current?.open) ref.current?.showModal();
    fetchQuote().catch((e) => setError(e instanceof ApiError ? e.message : "No se pudo calcular el reembolso"));
  }, [fetchQuote]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!quote) return;
    setBusy(true);
    setError("");
    try {
      const r = await api<CancelResult>(`/events/${eventId}/cancel`, { method: "POST", body: JSON.stringify({
        reason, notify_guests: notify, shown: { paid_total: quote.paid_total, refund_amount: quote.refund_amount },
      }) });
      onCancelled(r);
    } catch (err) {
      if (err instanceof ApiError && err.code === "REFUND_CHANGED") await fetchQuote().catch(() => setQuote(null));
      setError(err instanceof ApiError ? err.message : "No se pudo cancelar el evento");
      setBusy(false);
    }
  }

  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="cancel-title"
      className="w-[calc(100%-2rem)] max-w-lg rounded-card border border-outline bg-surface p-6 shadow-card backdrop:bg-black/50">
      <form onSubmit={submit} className="space-y-4">
        <div>
          <h2 id="cancel-title" className="font-display text-2xl text-on-surface">Cancelar evento</h2>
          <p className="text-on-surface-variant">{title}</p>
        </div>
        {quote && (
          <dl className="space-y-2 rounded-card bg-surface-low p-4">
            <div className="flex justify-between"><dt>Días de anticipación</dt><dd className="font-semibold">{quote.days_before}</dd></div>
            <div className="flex justify-between"><dt>Pagado</dt><dd className="font-semibold">{cents(quote.paid_total)}</dd></div>
            <div className="flex justify-between"><dt>Porcentaje según la política</dt><dd className="font-semibold">{Number(quote.refund_percentage)} %</dd></div>
            <div className="flex justify-between border-t border-outline pt-2 text-card"><dt>Reembolso</dt><dd data-testid="p42-reembolso">{cents(quote.refund_amount)}</dd></div>
          </dl>
        )}
        <label className="block space-y-1">
          <span className="text-label text-on-surface-variant">Motivo de la cancelación</span>
          <textarea required maxLength={500} rows={3} value={reason} onChange={(e) => setReason(e.target.value)} className={`${inputCls} h-auto py-2`} />
        </label>
        {!!quote?.invited_guests && (
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={notify} onChange={(e) => setNotify(e.target.checked)} />
            <span>Avisar por WhatsApp a {plural(quote.invited_guests, "invitado que ya recibió", "invitados que ya recibieron")} invitación</span>
          </label>
        )}
        <p className="rounded-control bg-error-bg p-3 text-error">La cancelación es definitiva: libera la fecha y avisa al anfitrión por WhatsApp con el monto del reembolso.</p>
        {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={() => ref.current?.close()} className="h-10 rounded-control border border-outline px-4 font-semibold">Volver</button>
          <button type="submit" disabled={busy || !quote || !reason.trim()} className="h-10 rounded-control bg-error px-4 font-semibold text-white disabled:opacity-60">Cancelar evento</button>
        </div>
      </form>
    </dialog>
  );
}
