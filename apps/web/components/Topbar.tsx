"use client";

import { useRouter } from "next/navigation";
import { ROLE_LABEL, session } from "@/lib/api";
import { usePortal } from "./PortalContext";

// IDENTIDAD_VISUAL.md · barra superior: recinto, buscador, + Nuevo lead, notificaciones, ayuda y usuario
export function Topbar({ menuOpen, onMenu }: { menuOpen: boolean; onMenu: () => void }) {
  const router = useRouter();
  const { user, openNewLead: onNewLead, locations, activeLocationId, setActiveLocationId } = usePortal();
  const initials = user.full_name.split(" ").map((p) => p[0]).slice(0, 2).join("");

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center justify-between border-b border-outline/60 bg-surface px-4 shadow-card md:px-8">
      <button type="button" aria-label="Abrir menú" aria-expanded={menuOpen} aria-controls="menu" onClick={onMenu} className="rounded-control p-2 text-on-surface md:hidden">
        <span className="material-symbols-outlined" aria-hidden>menu</span>
      </button>
      <div className={`hidden items-center gap-6 md:flex ${user.role === "HOST" ? "invisible" : ""}`}>
        {/* Recinto activo (DEC Sprint 2): filtra el Kanban por recinto preferido del lead */}
        <label className="relative flex items-center gap-2 rounded-control border border-outline bg-surface-low py-1.5 pl-3 pr-8 hover:border-on-surface-variant">
          <span className="material-symbols-outlined icon-fill text-gold" aria-hidden>location_city</span>
          <span className="leading-tight">
            <span className="block text-label uppercase text-on-surface-variant">Recinto activo</span>
            <select
              value={activeLocationId}
              onChange={(e) => setActiveLocationId(e.target.value)}
              className="appearance-none bg-transparent font-semibold text-on-surface focus:outline-none"
            >
              <option value="">Todos los recintos</option>
              {locations.map((l) => (
                <option key={l.id} value={l.id}>{l.name}</option>
              ))}
            </select>
          </span>
          <span className="material-symbols-outlined pointer-events-none absolute right-2 text-base text-on-surface-variant" aria-hidden>expand_more</span>
        </label>
        <div className="relative w-80">
          <span className="material-symbols-outlined absolute left-3 top-2.5 text-lg text-on-surface-variant" aria-hidden>search</span>
          <input
            disabled
            aria-label="Búsqueda global"
            title="Búsqueda global: próximamente; usa el buscador del CRM o del catálogo"
            placeholder="Buscar novios, empresa o folio…"
            className="h-10 w-full rounded-control border border-outline bg-background pl-9 pr-4 placeholder:text-on-surface-variant/70 disabled:cursor-not-allowed"
          />
        </div>
      </div>

      <div className="flex items-center gap-4">
        {user.role !== "HOST" && <button
          type="button"
          onClick={onNewLead}
          className="flex h-9 items-center gap-1.5 rounded-control bg-gold px-4 font-semibold text-white shadow-card transition hover:bg-gold-ink"
        >
          <span className="material-symbols-outlined text-base" aria-hidden>add</span>
          Nuevo lead
        </button>}
        <div className="mx-1 hidden h-5 w-px bg-outline md:block" />
        <button type="button" disabled title="Notificaciones (próximamente)" aria-label="Notificaciones" className="hidden rounded-control p-2 text-on-surface-variant md:block">
          <span className="material-symbols-outlined text-xl" aria-hidden>notifications</span>
        </button>
        <button type="button" disabled title="Ayuda (próximamente)" aria-label="Ayuda" className="hidden rounded-control p-2 text-on-surface-variant md:block">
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
            onClick={async () => {
              await session.logout();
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
