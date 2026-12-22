"use client";

import { useState } from "react";
import { api, ApiError, type EventDetails, type MenuOption } from "@/lib/api";
import { inputCls } from "./LeadForm";

// P-44 · EVENT_DETAILS: anfitriones, horario, vestimenta, estacionamiento, platillos (1 a 10; botón de 20 caracteres, Q4)
// y fecha límite para confirmar (Q3). La dirección y el mapa salen del recinto.
const MAX_DISHES = 10;
const blankDish = (): MenuOption => ({ code: "", name: "", button: "" });

type Props = { eventId: string; details: EventDetails; onSaved: (d: EventDetails) => void };

export function EventDetailsForm({ eventId, details, onSaved }: Props) {
  const [form, setForm] = useState<EventDetails>(details.configured ? details : { ...details, menu_options: [blankDish()] });
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  const setDish = (i: number, patch: Partial<MenuOption>) =>
    setForm((f) => ({ ...f, menu_options: f.menu_options.map((m, j) => (j === i ? { ...m, ...patch } : m)) }));

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setSaved(false);
    try {
      const body = {
        host_names: form.host_names, reception_time: form.reception_time || null, dress_code: form.dress_code || null,
        parking: form.parking || null, rsvp_deadline: form.rsvp_deadline || null,
        menu_options: form.menu_options.map((m) => ({ ...m, code: m.code.trim().toUpperCase(), name: m.name.trim(), button: m.button.trim() })),
      };
      const d = await api<EventDetails>(`/events/${eventId}/details`, { method: "PUT", body: JSON.stringify(body) });
      setSaved(true);
      onSaved(d);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "No se pudieron guardar los datos");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="space-y-4" aria-label="Datos del evento">
      <div className="grid gap-3 md:grid-cols-3">
        <label className="block space-y-1 md:col-span-2">
          <span className="text-label text-on-surface-variant">Anfitriones</span>
          <input required maxLength={200} value={form.host_names} onChange={(e) => setForm({ ...form, host_names: e.target.value })} className={inputCls} />
        </label>
        <label className="block space-y-1">
          <span className="text-label text-on-surface-variant">Fecha límite para confirmar</span>
          <input type="date" value={form.rsvp_deadline ?? ""} onChange={(e) => setForm({ ...form, rsvp_deadline: e.target.value })} className={inputCls} />
        </label>
        <label className="block space-y-1">
          <span className="text-label text-on-surface-variant">Hora de la recepción</span>
          <input type="time" value={form.reception_time?.slice(0, 5) ?? ""} onChange={(e) => setForm({ ...form, reception_time: e.target.value })} className={inputCls} />
        </label>
        <label className="block space-y-1">
          <span className="text-label text-on-surface-variant">Código de vestimenta</span>
          <input maxLength={500} value={form.dress_code ?? ""} onChange={(e) => setForm({ ...form, dress_code: e.target.value })} className={inputCls} />
        </label>
        <label className="block space-y-1">
          <span className="text-label text-on-surface-variant">Estacionamiento</span>
          <input maxLength={500} value={form.parking ?? ""} onChange={(e) => setForm({ ...form, parking: e.target.value })} className={inputCls} />
        </label>
      </div>
      <fieldset className="space-y-2">
        <legend className="text-label text-on-surface-variant">Platillos del banquete (el botón de WhatsApp lleva hasta 20 caracteres)</legend>
        {form.menu_options.map((m, i) => (
          <div key={i} className="grid grid-cols-[1fr_auto] items-center gap-2 sm:grid-cols-[120px_1fr_180px_auto]">
            <input aria-label={`Código del platillo ${i + 1}`} required pattern="[A-Za-z0-9_]{1,20}" placeholder="RES" value={m.code}
              onChange={(e) => setDish(i, { code: e.target.value.toUpperCase() })} className={inputCls} />
            <input aria-label={`Nombre del platillo ${i + 1}`} required maxLength={60} placeholder="Medallón de Res al Oporto" value={m.name}
              onChange={(e) => setDish(i, { name: e.target.value })} className={`${inputCls} max-sm:col-span-2`} />
            <input aria-label={`Botón del platillo ${i + 1}`} required maxLength={20} placeholder="Res" value={m.button}
              onChange={(e) => setDish(i, { button: e.target.value })} className={`${inputCls} max-sm:col-span-2`} />
            <button type="button" aria-label={`Quitar el platillo ${i + 1}`} disabled={form.menu_options.length === 1}
              onClick={() => setForm({ ...form, menu_options: form.menu_options.filter((_, j) => j !== i) })}
              className="rounded-control p-2 text-on-surface-variant hover:bg-surface-low disabled:opacity-40 max-sm:col-start-2 max-sm:row-start-1">
              <span className="material-symbols-outlined" aria-hidden>delete</span>
            </button>
          </div>
        ))}
        {form.menu_options.length < MAX_DISHES && (
          <button type="button" onClick={() => setForm({ ...form, menu_options: [...form.menu_options, blankDish()] })}
            className="font-semibold text-gold-ink hover:underline">
            + Agregar platillo
          </button>
        )}
      </fieldset>
      {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
      <div className="flex items-center gap-3">
        <button type="submit" disabled={busy} className="rounded-control bg-navy px-4 py-2 font-semibold text-white disabled:opacity-60">
          Guardar datos del evento
        </button>
        {saved && <span role="status" className="text-success">Datos guardados</span>}
      </div>
    </form>
  );
}
