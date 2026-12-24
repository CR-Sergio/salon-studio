"use client";

import { useMemo, useState } from "react";
import { GuestLine } from "@/components/floor/PieceEditor";
import type { GuestRow, MenuOption } from "@/lib/api";
import { plural } from "@/lib/format";

const people = (rows: GuestRow[]) => rows.reduce((a, g) => a + g.party_size, 0);

// B02 · "Invitados sin asignar": por grupo, con "+" para sentar la fila completa en la mesa elegida
export function UnseatedPanel({ loaded, empty, guests, menu, table, free, editable, busy, canAuto, onSeat, onAuto }: {
  loaded: boolean; empty: boolean; guests: GuestRow[]; menu: MenuOption[]; table: number | null; free: number; editable: boolean; busy: boolean; canAuto: boolean;
  onSeat: (g: GuestRow) => void; onAuto: () => void;
}) {
  const [q, setQ] = useState("");
  const groups = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const by = new Map<string, GuestRow[]>();
    for (const g of guests) {
      if (needle && !`${g.first_name} ${g.group_name ?? ""}`.toLowerCase().includes(needle)) continue;
      const key = g.group_name ?? "Sin grupo";
      by.set(key, [...(by.get(key) ?? []), g]);
    }
    return [...by].sort(([a], [b]) => a.localeCompare(b, "es"));
  }, [guests, q]);

  return (
    <section aria-labelledby="sin-asignar-title" className="rounded-card border border-outline bg-surface shadow-card">
      <div className="border-b border-outline p-4">
        <div className="flex items-center justify-between gap-2">
          <h2 id="sin-asignar-title" className="text-card text-on-surface">Invitados sin asignar</h2>
          <span data-testid="b02-sin-asignar" className="whitespace-nowrap rounded-full bg-gold-soft px-3 py-1 text-label text-gold-ink">{plural(people(guests), "pendiente", "pendientes")}</span>
        </div>
        <label className="relative mt-3 block">
          <span className="sr-only">Buscar invitado sin mesa</span>
          <span className="material-symbols-outlined absolute left-3 top-2 text-on-surface-variant" aria-hidden>search</span>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar por nombre o familia…" className="h-10 w-full rounded-control border border-outline bg-background pl-10 pr-3" />
        </label>
        {editable && guests.length > 0 && (
          <p className="mt-2 text-on-surface-variant" role="status">
            {table === null ? "Elige una mesa en el croquis para sentar a alguien." : `Mesa ${table}: ${free > 0 ? plural(free, "lugar libre", "lugares libres") : "sin lugares libres"}.`}
          </p>
        )}
      </div>
      <div className="max-h-[28rem] space-y-3 overflow-y-auto p-4">
        {guests.length === 0 && <p className="text-on-surface-variant">{!loaded ? "Cargando invitados…" : empty ? "Todavía no hay invitados: impórtalos en la lista del evento." : "Todos los invitados tienen mesa."}</p>}
        {guests.length > 0 && groups.length === 0 && <p className="text-on-surface-variant">Nadie sin mesa coincide con la búsqueda.</p>}
        {groups.map(([name, rows]) => (
          <details key={name} open className="rounded-control border border-outline">
            <summary className="cursor-pointer bg-surface-low px-3 py-2 font-semibold text-on-surface">
              {name} <span className="float-right font-normal text-on-surface-variant">{plural(people(rows), "persona", "personas")}</span>
            </summary>
            <ul className="divide-y divide-outline/60">
              {rows.map((g) => (
                <li key={g.id} data-testid="b02-sin-mesa" className="flex items-center justify-between gap-2 p-3">
                  <GuestLine guest={g} menu={menu} />
                  {editable && (
                    <button type="button" disabled={busy || table === null || g.party_size > free} onClick={() => onSeat(g)}
                      aria-label={table === null ? `Sentar a ${g.first_name}` : `Sentar a ${g.first_name} en la mesa ${table}`}
                      className="grid h-touch w-touch shrink-0 place-items-center rounded-control bg-surface-low hover:bg-surface-high disabled:cursor-not-allowed disabled:opacity-40">
                      <span className="material-symbols-outlined" aria-hidden>add</span>
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </details>
        ))}
      </div>
      {editable && (
        <div className="border-t border-outline p-4">
          <button type="button" disabled={busy || !canAuto || guests.length === 0} onClick={onAuto}
            className="flex min-h-touch w-full items-center justify-center gap-2 rounded-control border border-outline px-3 font-semibold hover:bg-surface-low disabled:opacity-50">
            <span className="material-symbols-outlined" aria-hidden>auto_awesome</span>Asignar automáticamente por grupo
          </button>
          <p className="mt-2 text-center text-label font-normal text-on-surface-variant">Respeta el grupo y el cupo de cada mesa. No mueve a quien ya tiene mesa ni usa la mesa de honor.</p>
        </div>
      )}
    </section>
  );
}
