"use client";

import { useEffect, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { type GuestRow, type MenuOption, rsvpNow } from "@/lib/api";
import { plural } from "@/lib/format";
import { fitsRoom, keepInside, type Placement, type PlanElement, type PlanTable, type Room, round2 } from "@/lib/layout-geometry";

// B02 · ficha de la pieza elegida. Los campos hacen lo mismo que arrastrar: sirven con teclado y para medidas exactas.
interface Props<T extends Placement> { piece: T; room: Room; editable: boolean; onChange: (p: T) => void; onRemove: () => void }

export function TableEditor({ piece, seated, guests, menu, onUnseat, ...rest }: Props<PlanTable> & {
  seated: number; guests: GuestRow[]; menu: MenuOption[]; onUnseat: (g: GuestRow) => void;
}) {
  const { editable, room, onChange } = rest;
  const free = piece.seats - seated;
  return (
    <section aria-labelledby="mesa-title" className="rounded-card border border-outline bg-surface p-5 shadow-card">
      <div className="flex flex-wrap items-center gap-3">
        <h2 id="mesa-title" className="font-display text-2xl text-on-surface">Mesa {piece.number}{piece.name ? ` · ${piece.name}` : ""}</h2>
        <span data-testid="b02-cupo" className={`rounded-full px-3 py-1 text-label ${free < 0 ? "bg-error-bg text-error" : "bg-gold-soft text-gold-ink"}`}>
          {seated}/{piece.seats} asientos asignados{free < 0 ? ` · ${plural(-free, "persona", "personas")} de más` : ""}
        </span>
      </div>
      <Fields {...rest} piece={piece} rotates={piece.shape !== "ROUND"} removeLabel="Quitar mesa" nameLabel="Nombre de la mesa">
        <NumberField label="Lugares" value={piece.seats} min={1} max={40} integer disabled={!editable} onCommit={(seats) => onChange({ ...piece, seats })} />
        {piece.shape === "ROUND" ? (
          <NumberField label="Diámetro (m)" value={piece.length_m} min={0.3} max={Math.min(room.length_m, room.width_m)} disabled={!editable}
            onCommit={(d) => onChange(keepInside(room, { ...piece, length_m: d, width_m: d }))} />
        ) : <Sides {...rest} piece={piece} />}
      </Fields>
      <h3 className="mt-5 text-label uppercase text-on-surface-variant">Quién se sienta aquí</h3>
      {guests.length === 0 && <p className="mt-2 text-on-surface-variant">Todavía nadie. {editable ? "Agrégalos desde la lista de invitados sin asignar." : ""}</p>}
      <ul className="mt-2 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {guests.map((g) => (
          <li key={g.id} data-testid="b02-sentado" className="flex items-start justify-between gap-2 rounded-control border border-outline bg-surface-low p-3">
            <GuestLine guest={g} menu={menu} />
            {editable && (
              <button type="button" onClick={() => onUnseat(g)} aria-label={`Quitar de la mesa a ${g.first_name}`} className="rounded-control p-1 hover:bg-surface-high">
                <span className="material-symbols-outlined" aria-hidden>close</span>
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function ElementEditor({ piece, ...rest }: Props<PlanElement>) {
  return (
    <section aria-labelledby="elemento-title" className="rounded-card border border-outline bg-surface p-5 shadow-card">
      <h2 id="elemento-title" className="font-display text-2xl text-on-surface">{piece.name}</h2>
      <Fields {...rest} piece={piece} rotates removeLabel="Quitar del croquis" nameLabel="Nombre">
        <Sides {...rest} piece={piece} />
      </Fields>
    </section>
  );
}

export function GuestLine({ guest: g, menu }: { guest: GuestRow; menu: MenuOption[] }) {
  const dishes = menu.filter((m) => g.menu_counts[m.code]).map((m) => `${m.button}${g.party_size > 1 ? ` ×${g.menu_counts[m.code]}` : ""}`);
  return (
    <div className="min-w-0">
      <p className="break-words font-semibold text-on-surface">{g.first_name}</p>
      <p className="text-on-surface-variant">{plural(g.party_size, "persona", "personas")}{g.group_name ? ` · ${g.group_name}` : ""}</p>
      <p className="mt-1 flex flex-wrap gap-1 empty:hidden">
        {dishes.map((d) => <span key={d} className="rounded-control border border-outline bg-surface px-2 text-label">{d}</span>)}
        {g.allergies && <span className="rounded-control bg-error-bg px-2 text-label text-error">{g.allergies}</span>}
        {g.needs_high_chair && <span className="rounded-control border border-outline bg-surface px-2 text-label">Silla para bebé</span>}
        {rsvpNow(g) === "PENDING" && <span className="rounded-control bg-surface-high px-2 text-label">Sin confirmar</span>}
      </p>
    </div>
  );
}

function Fields<T extends PlanTable | PlanElement>({ piece, room, editable, onChange, onRemove, rotates, removeLabel, nameLabel, children }:
  Props<T> & { rotates: boolean; removeLabel: string; nameLabel: string; children: React.ReactNode }) {
  return (
    <>
      <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
        <NameField label={nameLabel} value={piece.name ?? ""} required={!("seats" in piece)} disabled={!editable} onCommit={(name) => onChange({ ...piece, name: name || null } as T)} />
        {children}
        <NumberField label="A lo largo (m)" value={piece.x_m} min={0} max={room.length_m} disabled={!editable} onCommit={(x_m) => onChange(keepInside(room, { ...piece, x_m }))} />
        <NumberField label="A lo ancho (m)" value={piece.y_m} min={0} max={room.width_m} disabled={!editable} onCommit={(y_m) => onChange(keepInside(room, { ...piece, y_m }))} />
        {rotates && <NumberField label="Giro (grados)" value={piece.rotation_deg} min={0} max={359} integer disabled={!editable}
          onCommit={(rotation_deg) => { const p = { ...piece, rotation_deg }; if (fitsRoom(room, p)) onChange(keepInside(room, p)); }} />}
      </div>
      {editable && (
        <button type="button" onClick={onRemove} className="mt-3 inline-flex items-center gap-1 font-semibold text-error hover:underline">
          <span className="material-symbols-outlined text-lg" aria-hidden>delete</span>{removeLabel}
        </button>
      )}
    </>
  );
}

function Sides<T extends Placement>({ piece, room, editable, onChange }: Omit<Props<T>, "onRemove">) {
  const set = (next: T) => { if (fitsRoom(room, next)) onChange(keepInside(room, next)); };
  const longest = Math.min(100, Math.hypot(room.length_m, room.width_m));
  return (
    <>
      <NumberField label="Largo (m)" value={piece.length_m} min={0.3} max={longest} disabled={!editable} onCommit={(length_m) => set({ ...piece, length_m })} />
      <NumberField label="Ancho (m)" value={piece.width_m} min={0.3} max={longest} disabled={!editable} onCommit={(width_m) => set({ ...piece, width_m })} />
    </>
  );
}

// El valor se aplica al salir del campo o con Enter; uno imposible regresa al anterior
function useDraft(value: string, commit: (text: string) => void) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  const done = () => { if (text !== value) commit(text); setText(value); };
  return { value: text, onChange: (e: React.ChangeEvent<HTMLInputElement>) => setText(e.target.value), onBlur: done,
    onKeyDown: (e: React.KeyboardEvent<HTMLInputElement>) => { if (e.key === "Enter") e.currentTarget.blur(); } };
}

function NumberField({ label, value, min, max, integer, disabled, onCommit }: { label: string; value: number; min: number; max: number; integer?: boolean; disabled: boolean; onCommit: (n: number) => void }) {
  const draft = useDraft(String(value), (text) => {
    const n = integer ? Math.round(Number(text)) : round2(Number(text));
    if (text.trim() !== "" && n >= min && n <= max) onCommit(n);
  });
  return (
    <label className="block min-w-0">
      <span className="text-label text-on-surface-variant">{label}</span>
      <input type="number" inputMode="decimal" min={min} max={max} step={integer ? 1 : 0.1} disabled={disabled} {...draft} className={`${inputCls} mt-1`} />
    </label>
  );
}

function NameField({ label, value, required, disabled, onCommit }: { label: string; value: string; required: boolean; disabled: boolean; onCommit: (s: string) => void }) {
  const draft = useDraft(value, (text) => { if (text.trim() || !required) onCommit(text.trim()); });
  return (
    <label className="col-span-2 block min-w-0">
      <span className="text-label text-on-surface-variant">{label}</span>
      <input maxLength={60} disabled={disabled} {...draft} className={`${inputCls} mt-1`} />
    </label>
  );
}
