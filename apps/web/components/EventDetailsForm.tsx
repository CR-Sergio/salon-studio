"use client";

import { useState } from "react";
import { api, ApiError, type EventDetails, type MenuOption } from "@/lib/api";
import { inputCls } from "./LeadForm";

// P-44 · EVENT_DETAILS: anfitriones, horario, vestimenta, estacionamiento, platillos (1 a 10; botón de 20 caracteres, Q4)
// y fecha límite para confirmar (Q3). La dirección y el mapa salen del recinto.
const MAX_DISHES = 10;
const blankDish = (): MenuOption => ({ code: "", name: "", button: "" });

// El código es interno (GUESTS.selected_menu): el que ya existe se conserva y el de un platillo nuevo sale de su nombre,
// sin reusar el de uno que se acaba de quitar.
function withCodes(dishes: MenuOption[], before: MenuOption[]): MenuOption[] {
  const taken = new Set([...before, ...dishes].map((m) => m.code));
  return dishes.map((m) => {
    if (m.code) return m;
    const base = m.name.normalize("NFD").replace(/\p{M}/gu, "").toUpperCase().replace(/[^A-Z0-9]+/g, "_").replace(/^_+|_+$/g, "") || "PLATILLO";
    let code = base.slice(0, 20);
    for (let n = 2; taken.has(code); n++) code = `${base.slice(0, 19 - String(n).length)}_${n}`;
    taken.add(code);
    return { ...m, code };
  });
}

type Props = { eventId: string; details: EventDetails; onSaved: (d: EventDetails) => void };

export function EventDetailsForm({ eventId, details, onSaved }: Props) {
  const editable = (d: EventDetails) => (d.configured ? d : { ...d, menu_options: [blankDish()] });
  const [form, setForm] = useState<EventDetails>(() => editable(details));
  const [seen, setSeen] = useState(details);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  const setDish = (i: number, patch: Partial<MenuOption>) =>
    setForm((f) => ({ ...f, menu_options: f.menu_options.map((m, j) => (j === i ? { ...m, ...patch } : m)) }));

  function show(d: EventDetails) {
    setForm(editable(d));
    setSeen(d);
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setSaved(false);
    try {
      const body = {
        host_names: form.host_names, reception_time: form.reception_time || null, dress_code: form.dress_code || null,
        parking: form.parking || null, rsvp_deadline: form.rsvp_deadline || null,
        menu_options: withCodes(form.menu_options.map((m) => ({ ...m, name: m.name.trim(), button: m.button.trim() })), seen.menu_options),
        seen: { ...seen, configured: undefined },
      };
      const d = await api<EventDetails>(`/events/${eventId}/details`, { method: "PUT", body: JSON.stringify(body) });
      show(d);
      setSaved(true);
      onSaved(d);
    } catch (err) {
      if (err instanceof ApiError && err.code === "EVENT_DETAILS_CHANGED") {
        const fresh = await api<EventDetails>(`/events/${eventId}/details`, { cache: "no-store" }).catch(() => null);
        if (fresh) {
          show(fresh);
          if (details.configured) onSaved(fresh); // sin configurar, avisar al padre cerraría el panel y escondería el aviso
        }
      }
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
          <div key={i} className="grid grid-cols-[1fr_auto] items-center gap-2 sm:grid-cols-[1fr_180px_auto]">
            <input aria-label={`Nombre del platillo ${i + 1}`} required maxLength={60} placeholder="Medallón de Res al Oporto" value={m.name}
              onChange={(e) => setDish(i, { name: e.target.value })} className={inputCls} />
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
            className="font-medium text-gold-ink hover:underline">
            + Agregar platillo
          </button>
        )}
      </fieldset>
      {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
      <div className="flex items-center gap-3">
        <button type="submit" disabled={busy} className="rounded-full bg-gold px-4 py-2 font-medium text-white disabled:opacity-60 hover:bg-gold-ink">
          Guardar datos del evento
        </button>
        {saved && <span role="status" className="text-success">Datos guardados</span>}
      </div>
    </form>
  );
}
