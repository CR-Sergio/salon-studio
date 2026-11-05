"use client";

import { useRouter } from "next/navigation";
import { ROLE_LABEL, session, type User } from "@/lib/api";

// IDENTIDAD_VISUAL.md · barra superior: recinto, buscador, + Nuevo lead, notificaciones, ayuda y usuario
export function Topbar({ user, onNewLead }: { user: User; onNewLead: () => void }) {
  const router = useRouter();
  const initials = user.full_name.split(" ").map((p) => p[0]).slice(0, 2).join("");

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center justify-between border-b border-outline/60 bg-surface px-8 shadow-card">
      <div className="flex items-center gap-6">
        {/* Recintos: Sprint 2 (LOCATIONS) */}
        <div
          className="flex items-center gap-2 rounded-control border border-outline bg-surface-low px-3 py-1.5 text-on-surface-variant"
          title="Los recintos se dan de alta en el Sprint 2"
        >
          <span className="material-symbols-outlined icon-fill text-gold" aria-hidden>location_city</span>
          <div className="leading-tight">
            <p className="text-label uppercase">Recinto activo</p>
            <p className="font-semibold text-on-surface">Todos los recintos</p>
          </div>
        </div>
        <div className="relative w-80">
          <span className="material-symbols-outlined absolute left-3 top-2.5 text-lg text-on-surface-variant" aria-hidden>search</span>
          <input
            disabled
            aria-label="Búsqueda global"
            title="La búsqueda global llega con la ficha del lead (Sprint 2); usa el buscador del CRM"
            placeholder="Buscar novios, empresa o folio…"
            className="h-10 w-full rounded-control border border-outline bg-background pl-9 pr-4 placeholder:text-on-surface-variant/70 disabled:cursor-not-allowed"
          />
        </div>
      </div>

      <div className="flex items-center gap-4">
        <button
          type="button"
          onClick={onNewLead}
          className="flex h-9 items-center gap-1.5 rounded-control bg-gold px-4 font-semibold text-white shadow-card transition hover:bg-gold-ink"
        >
          <span className="material-symbols-outlined text-base" aria-hidden>add</span>
          Nuevo lead
        </button>
        <div className="mx-1 h-5 w-px bg-outline" />
        <button type="button" disabled title="Notificaciones (próximamente)" aria-label="Notificaciones" className="rounded-control p-2 text-on-surface-variant">
          <span className="material-symbols-outlined text-xl" aria-hidden>notifications</span>
        </button>
        <button type="button" disabled title="Ayuda (próximamente)" aria-label="Ayuda" className="rounded-control p-2 text-on-surface-variant">
          <span className="material-symbols-outlined text-xl" aria-hidden>help_outline</span>
        </button>
        <div className="flex items-center gap-2.5 pl-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-full bg-gold-soft font-bold text-gold-ink" aria-hidden>
            {initials}
          </div>
          <div className="leading-tight">
            <p className="font-bold text-on-surface">{user.full_name}</p>
            <p className="text-label text-on-surface-variant">{ROLE_LABEL[user.role]}</p>
          </div>
          <button
            type="button"
            onClick={() => {
              session.clear();
              router.replace("/login");
            }}
            className="ml-1 rounded-control p-2 text-on-surface-variant hover:bg-surface-low"
            title="Cerrar sesión"
            aria-label="Cerrar sesión"
          >
            <span className="material-symbols-outlined text-xl" aria-hidden>logout</span>
          </button>
        </div>
      </div>
    </header>
  );
}
