"use client";

import { useEffect, useRef, useState } from "react";
import { api, STAGES, type LeadRef, type LeadWrite, type User } from "@/lib/api";
import { DuplicatesWarning, LeadFormFields, leadPayload } from "./LeadForm";

export const LEADS_CHANGED = "leads:changed";

// Captura de lead · SRS §5 POST /api/v1/crm/leads · campos SRS §4 LEADS + DEC P-1
export function NewLeadDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [duplicates, setDuplicates] = useState<LeadRef[]>([]);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      setError("");
      setDuplicates([]);
      formRef.current?.reset();
      dialog.showModal();
      api<User[]>("/users").then(setUsers).catch(() => setUsers([]));
    }
    if (!open && dialog.open) dialog.close();
  }, [open]);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const lead = await api<LeadWrite>("/crm/leads", { method: "POST", body: JSON.stringify(leadPayload(e.currentTarget)) });
      window.dispatchEvent(new Event(LEADS_CHANGED));
      if (lead.possible_duplicates.length) setDuplicates(lead.possible_duplicates);  // se queda abierto para avisar
      else onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo guardar");
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      aria-labelledby="new-lead-title"
      className="w-[calc(100%-2rem)] max-w-2xl rounded-card border border-outline bg-surface p-0 shadow-card backdrop:bg-black/50"
    >
      <form ref={formRef} onSubmit={onSubmit} className="space-y-5 p-6">
        <div className="flex items-start justify-between">
          <div>
            <h2 id="new-lead-title" className="font-display text-2xl text-on-surface">Nuevo lead</h2>
            <p className="text-on-surface-variant">Entra en la etapa {STAGES[0].label} del embudo.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Cerrar" className="rounded-control p-2 hover:bg-surface-low">
            <span className="material-symbols-outlined" aria-hidden>close</span>
          </button>
        </div>

        {duplicates.length > 0 ? (
          <>
            <p className="font-semibold text-success">Lead guardado.</p>
            <DuplicatesWarning duplicates={duplicates} />
            <div className="flex justify-end">
              <button type="button" onClick={onClose} className="h-10 rounded-control bg-gold px-5 font-semibold text-white hover:bg-gold-ink">
                Entendido
              </button>
            </div>
          </>
        ) : (
          <>
            <LeadFormFields users={users} />
            {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
            <div className="flex justify-end gap-3">
              <button type="button" onClick={onClose} className="h-10 rounded-control border border-outline px-4 font-semibold hover:bg-surface-low">
                Cancelar
              </button>
              <button disabled={busy} className="h-10 rounded-control bg-gold px-5 font-semibold text-white hover:bg-gold-ink disabled:opacity-60">
                {busy ? "Guardando…" : "Guardar lead"}
              </button>
            </div>
          </>
        )}
      </form>
    </dialog>
  );
}
