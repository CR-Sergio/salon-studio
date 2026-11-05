"use client";

import { useEffect, useRef, useState } from "react";
import { api, type User } from "@/lib/api";

export const LEADS_CHANGED = "leads:changed";

// Captura de lead · SRS §5 POST /api/v1/crm/leads · campos SRS §4 LEADS + DEC P-1
export function NewLeadDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      setError("");
      dialog.showModal();
      api<User[]>("/users").then(setUsers).catch(() => setUsers([]));
    }
    if (!open && dialog.open) dialog.close();
  }, [open]);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const formEl = e.currentTarget;
    const f = new FormData(formEl);
    const text = (k: string) => (String(f.get(k) ?? "").trim() || null);
    const num = (k: string) => (text(k) === null ? null : Number(text(k)));
    setBusy(true);
    setError("");
    try {
      await api("/crm/leads", {
        method: "POST",
        body: JSON.stringify({
          first_name: text("first_name"),
          last_name: text("last_name"),
          phone: text("phone"),
          email: text("email"),
          event_type: text("event_type"),
          tentative_date: text("tentative_date"),
          guest_count: num("guest_count"),
          budget: text("budget"),
          source: text("source"),
          assigned_user_id: text("assigned_user_id"),
          score: num("score"),
          next_action: text("next_action"),
        }),
      });
      formEl.reset();
      window.dispatchEvent(new Event(LEADS_CHANGED));
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo guardar");
    } finally {
      setBusy(false);
    }
  }

  const input =
    "h-10 w-full rounded-control border border-outline bg-surface-low px-3 focus:border-gold focus:outline-none focus:ring-1 focus:ring-gold";
  const field = (label: string, el: React.ReactNode, span = "") => (
    <label className={`block space-y-1 ${span}`}>
      <span className="text-label text-on-surface-variant">{label}</span>
      {el}
    </label>
  );

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      aria-labelledby="new-lead-title"
      className="w-full max-w-2xl rounded-card border border-outline bg-surface p-0 shadow-card backdrop:bg-navy/50"
    >
      <form onSubmit={onSubmit} className="space-y-5 p-6">
        <div className="flex items-start justify-between">
          <div>
            <h2 id="new-lead-title" className="font-display text-2xl text-on-surface">Nuevo lead</h2>
            <p className="text-on-surface-variant">Entra en la etapa Nuevo del embudo.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Cerrar" className="rounded-control p-2 hover:bg-surface-low">
            <span className="material-symbols-outlined" aria-hidden>close</span>
          </button>
        </div>

        <div className="grid grid-cols-2 gap-4">
          {field("Nombre o empresa *", <input name="first_name" required maxLength={200} className={input} />)}
          {field("Apellido / pareja", <input name="last_name" maxLength={200} className={input} />)}
          {field("Teléfono (WhatsApp) *", <input name="phone" required minLength={7} maxLength={40} type="tel" className={input} />)}
          {field("Correo", <input name="email" type="email" className={input} />)}
          {field(
            "Tipo de evento",
            <>
              <input name="event_type" list="event-types" maxLength={100} className={input} />
              <datalist id="event-types">
                <option value="Boda" />
                <option value="XV Años" />
                <option value="Corporativo" />
              </datalist>
            </>,
          )}
          {field("Fecha tentativa", <input name="tentative_date" type="date" className={input} />)}
          {field("Invitados", <input name="guest_count" type="number" min={0} className={input} />)}
          {field("Presupuesto estimado (MXN)", <input name="budget" type="number" min={0} step="0.01" className={input} />)}
          {field(
            "Canal de origen",
            <>
              <input name="source" list="sources" maxLength={100} className={input} />
              <datalist id="sources">
                <option value="WhatsApp" />
                <option value="Web" />
                <option value="Redes sociales" />
                <option value="Referido" />
              </datalist>
            </>,
          )}
          {field(
            "Responsable",
            <select name="assigned_user_id" className={input} defaultValue="">
              <option value="">Sin asignar</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>{u.full_name}</option>
              ))}
            </select>,
          )}
          {field("Puntuación (0-100)", <input name="score" type="number" min={0} max={100} className={input} />)}
          {field("Próxima acción", <input name="next_action" className={input} />)}
        </div>

        {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}

        <div className="flex justify-end gap-3">
          <button type="button" onClick={onClose} className="h-10 rounded-control border border-outline px-4 font-semibold hover:bg-surface-low">
            Cancelar
          </button>
          <button disabled={busy} className="h-10 rounded-control bg-gold px-5 font-semibold text-white hover:bg-gold-ink disabled:opacity-60">
            {busy ? "Guardando…" : "Guardar lead"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
