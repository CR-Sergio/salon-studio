"use client";

import { useEffect, useRef, useState } from "react";
import { api, ApiError, rsvpNowLabel, type GuestRow, type MenuOption } from "@/lib/api";
import { useConfirm } from "./ConfirmDialog";
import { inputCls } from "./LeadForm";

// B03 · corregir una fila (SPRINT11_DISENO §6.1): grupo, mesa, alergias, silla, pases y reparto. Con CONFIRMED, cambiar los
// pases prellena el reparto (quita de los otros platillos y ajusta el del grupo) para que sume (R6). La respuesta del invitado
// no se edita aquí: la acción "Confirmar / Declinar" del salón (Q25) pasa por la misma regla del RSVP, sin fecha límite.
type Props = { eventId: string; guest: GuestRow | null; menu: MenuOption[]; onClose: () => void; onSaved: (g: GuestRow) => void; onStale: (g: GuestRow) => Promise<void> };

function refill(counts: Record<string, number>, group: string | null, size: number): Record<string, number> {
  const next = { ...counts };
  const key = group ?? Object.keys(next)[0];
  let diff = size - Object.values(next).reduce((a, n) => a + n, 0);
  for (const code of Object.keys(next)) { // quita primero de los platillos que no son el del grupo
    if (diff >= 0 || code === key) continue;
    const take = Math.min(next[code], -diff);
    next[code] -= take;
    diff += take;
  }
  if (key) next[key] = Math.max(0, (next[key] ?? 0) + diff);
  return Object.fromEntries(Object.entries(next).filter(([, n]) => n > 0));
}

const served = (counts: Record<string, number> = {}) => JSON.stringify(Object.entries(counts).filter(([, n]) => n > 0).sort());

export function GuestEditDialog({ eventId, guest, menu, onClose, onSaved, onStale }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const [form, setForm] = useState<GuestRow | null>(guest);
  const [dish, setDish] = useState(menu[0]?.code ?? "");
  const [typedSize, setTypedSize] = useState<string | null>(null); // lo que hay en Pases mientras se escribe; puede estar vacío
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirm, confirmDialog] = useConfirm();
  const shown = useRef<string | null>(null);

  useEffect(() => {
    setForm(guest);
    setTypedSize(null);
    if (guest?.id !== shown.current) setError(""); // la misma fila recargada conserva su aviso
    shown.current = guest?.id ?? null;
    setDish(guest?.selected_menu ?? menu[0]?.code ?? "");
    const d = ref.current;
    if (guest && d && !d.open) d.showModal();
    if (!guest && d?.open) d.close();
  }, [guest, menu]);

  if (!form) return <dialog ref={ref} aria-label="Editar invitado" />;
  const confirmed = form.rsvp_status === "CONFIRMED";
  const sum = Object.values(form.menu_counts).reduce((a, n) => a + n, 0);

  async function run(fn: () => Promise<GuestRow>) {
    setBusy(true);
    setError("");
    try {
      onSaved(await fn());
      onClose();
    } catch (e) {
      if (e instanceof ApiError && e.code === "GUEST_CHANGED" && guest) await onStale(guest);
      setError(e instanceof ApiError ? e.message : "No se pudo guardar");
    } finally {
      setBusy(false);
    }
  }

  const seen = (fields: Iterable<keyof GuestRow>) => Object.fromEntries([...fields].map((k) => [k, guest?.[k]]));
  // Solo lo que se cambió, con lo que se veía: si el bot anotó una alergia o alguien lo movió de mesa mientras tanto, el servidor avisa
  const body: Record<string, unknown> = {};
  for (const k of ["group_name", "table_number", "allergies", "needs_high_chair", "party_size"] as const) if ((form[k] || null) !== (guest?.[k] || null)) body[k] = form[k];
  if (confirmed && ("party_size" in body || served(form.menu_counts) !== served(guest?.menu_counts))) body.menu_counts = form.menu_counts;
  const unsaved = Object.keys(body).length > 0;

  const save = (e: React.FormEvent) => {
    e.preventDefault();
    const looked = new Set([...Object.keys(body), ...("party_size" in body || "menu_counts" in body ? ["party_size", "menu_counts", "rsvp_status"] : [])]) as Set<keyof GuestRow>;
    body.seen = seen(looked);
    run(() => api<GuestRow>(`/events/${eventId}/guests/${form.id}`, { method: "PATCH", body: JSON.stringify(body) }));
  };
  const rsvp = (action: "CONFIRM" | "DECLINE") =>
    run(() => api<GuestRow>(`/events/${eventId}/guests/${form.id}/rsvp`, { method: "POST", body: JSON.stringify({ action, dish, seen: seen(["rsvp_status", "party_size", "menu_counts"]) }) }));

  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="guest-edit-title"
      className="w-[calc(100%-2rem)] max-w-xl rounded-card border border-outline bg-surface p-0 shadow-card backdrop:bg-black/50">
      <form onSubmit={save} className="space-y-4 p-6">
        <div className="flex items-start justify-between">
          <div>
            <h2 id="guest-edit-title" className="font-display text-2xl text-on-surface">{form.first_name}</h2>
            <p className="text-on-surface-variant">{form.phone} · {rsvpNowLabel(form)}</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Cerrar" className="rounded-control p-2 hover:bg-surface-low">
            <span className="material-symbols-outlined" aria-hidden>close</span>
          </button>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <label className="block space-y-1">
            <span className="text-label text-on-surface-variant">Grupo</span>
            <input maxLength={120} value={form.group_name ?? ""} onChange={(e) => setForm({ ...form, group_name: e.target.value })} className={inputCls} />
          </label>
          <label className="block space-y-1">
            <span className="text-label text-on-surface-variant">Mesa</span>
            <input type="number" min={1} value={form.table_number ?? ""} className={inputCls}
              onChange={(e) => setForm({ ...form, table_number: e.target.value ? Number(e.target.value) : null })} />
          </label>
          <label className="block space-y-1">
            <span className="text-label text-on-surface-variant">Pases</span>
            <input type="number" min={1} max={20} value={typedSize ?? form.party_size} className={inputCls} onBlur={() => setTypedSize(null)}
              onChange={(e) => {
                setTypedSize(e.target.value);
                const typed = Number(e.target.value);
                if (typed < 1) return;
                const size = Math.min(20, typed);
                setForm({ ...form, party_size: size, menu_counts: confirmed ? refill(form.menu_counts, form.selected_menu, size) : form.menu_counts });
              }} />
          </label>
          <label className="flex items-center gap-2 pt-6">
            <input type="checkbox" checked={form.needs_high_chair} onChange={(e) => setForm({ ...form, needs_high_chair: e.target.checked })} />
            <span>Silla para bebé</span>
          </label>
          <label className="col-span-2 block space-y-1">
            <span className="text-label text-on-surface-variant">Alergias y restricciones</span>
            <input maxLength={1000} value={form.allergies ?? ""} onChange={(e) => setForm({ ...form, allergies: e.target.value })} className={inputCls} />
          </label>
        </div>
        {confirmed && (
          <fieldset className="space-y-2 rounded-card bg-surface-low p-3">
            <legend className="text-label text-on-surface-variant">Reparto de platillos ({sum} de {form.party_size})</legend>
            {menu.map((m) => (
              <label key={m.code} className="flex items-center justify-between gap-3">
                <span>{m.name}</span>
                <input type="number" min={0} max={20} value={form.menu_counts[m.code] ?? 0} className={`${inputCls} max-w-20`}
                  onChange={(e) => setForm({ ...form, menu_counts: { ...form.menu_counts, [m.code]: Math.max(0, Number(e.target.value) || 0) } })} />
              </label>
            ))}
          </fieldset>
        )}
        {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
        <button type="submit" disabled={busy} className="rounded-full bg-gold px-4 py-2 font-medium text-white disabled:opacity-60 hover:bg-gold-ink">Guardar cambios</button>

        {form.entered > 0 ? (
          <p className="border-t border-outline pt-4 text-on-surface-variant">Ya entró al evento, así que su respuesta ya no se puede cambiar.</p>
        ) : (
          <fieldset className="space-y-2 border-t border-outline pt-4">
            <legend className="text-label text-on-surface-variant">Respuesta registrada por el salón</legend>
            <p className="text-on-surface-variant">Para cuando el invitado no puede responder por WhatsApp (por ejemplo, después de la fecha límite).</p>
            {unsaved && <p role="status" className="font-medium text-on-surface">Primero guarda los cambios de arriba.</p>}
            <div className="flex flex-wrap items-center gap-2">
              <label className="w-full space-y-1 sm:flex sm:items-center sm:gap-2 sm:space-y-0">
                <span className="whitespace-nowrap text-label text-on-surface-variant">Platillo de la fila</span>
                <select value={dish} onChange={(e) => setDish(e.target.value)} className={inputCls}>
                  {menu.map((m) => <option key={m.code} value={m.code}>{m.name}</option>)}
                </select>
              </label>
              <button type="button" disabled={busy || !dish || unsaved} onClick={() => rsvp("CONFIRM")}
                className="rounded-full bg-success px-3 py-2 font-medium text-white disabled:opacity-60">Confirmar asistencia</button>
              <button type="button" disabled={busy || unsaved || form.rsvp_status === "DECLINED"}
                onClick={async () => {
                  if (await confirm({ title: "Declinar la fila", message: `${form.first_name} quedará como "No asiste" y su pase dejará de servir.`, confirmLabel: "Declinar" }))
                    rsvp("DECLINE");
                }}
                className="rounded-full border border-error px-3 py-2 font-medium text-error disabled:opacity-60">No asistirá</button>
            </div>
          </fieldset>
        )}
      </form>
      {confirmDialog}
    </dialog>
  );
}
