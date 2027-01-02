"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";
import { ROLE_LABEL, session } from "@/lib/api";
import { usePortal } from "./PortalContext";
import { ThemeToggle } from "./ThemeToggle";

// IDENTIDAD_VISUAL.md · barra superior: recinto, buscador, + Nuevo lead, notificaciones, ayuda y usuario
export function Topbar({ menuOpen, onMenu }: { menuOpen: boolean; onMenu: () => void }) {
  const router = useRouter();
  const { user, openNewLead: onNewLead, locations, activeLocationId, setActiveLocationId } = usePortal();
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!menuOpen) return;
    const el = button.current;
    return () => el?.focus(); // ya cerrado: mientras la barra está inert no recibe el foco
  }, [menuOpen]);
  const initials = user.full_name.split(" ").map((p) => p[0]).slice(0, 2).join("");

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center justify-between gap-3 border-b border-outline bg-surface/90 px-4 backdrop-blur md:px-8">
      <button ref={button} type="button" aria-label="Abrir menú" aria-expanded={menuOpen} aria-controls="menu" onClick={onMenu} className="rounded-control p-2 text-on-surface md:hidden">
        <span className="material-symbols-outlined" aria-hidden>menu</span>
      </button>
      <div className={`hidden min-w-0 flex-1 items-center gap-4 md:flex ${user.role === "HOST" ? "invisible" : ""}`}>
        {/* Recinto activo (DEC Sprint 2): filtra el Kanban por recinto preferido del lead */}
        <label className="relative flex min-w-0 items-center gap-2 rounded-control py-1.5 pl-1 pr-8 focus-within:ring-2 focus-within:ring-gold">
          <span className="material-symbols-outlined shrink-0 text-on-surface-variant" aria-hidden>location_city</span>
          <span className="min-w-0 leading-tight">
            <span className="block truncate text-label text-on-surface-variant">Recinto activo</span>
            <select
              value={activeLocationId}
              onChange={(e) => setActiveLocationId(e.target.value)}
              className="w-full max-w-44 appearance-none truncate bg-transparent font-semibold text-on-surface focus:outline-none"
            >
              <option value="">Todos los recintos</option>
              {locations.map((l) => (
                <option key={l.id} value={l.id}>{l.name}</option>
              ))}
            </select>
          </span>
          <span className="material-symbols-outlined pointer-events-none absolute right-2 text-base text-on-surface-variant" aria-hidden>expand_more</span>
        </label>
        <div className="relative hidden min-w-0 max-w-80 flex-1 lg:block">
          <span className="material-symbols-outlined absolute left-3 top-2.5 text-lg text-on-surface-variant" aria-hidden>search</span>
          <input
            disabled
            aria-label="Búsqueda global"
            title="Búsqueda global: próximamente; usa el buscador del CRM o del catálogo"
            placeholder="Buscar novios, empresa o folio…"
            className="h-10 w-full rounded-control border border-transparent bg-surface-low truncate pl-9 pr-4 placeholder:text-on-surface-variant/70 disabled:cursor-not-allowed"
          />
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2 xl:gap-4">
        {user.role !== "HOST" && <button
          type="button"
          onClick={onNewLead}
          className="flex h-touch items-center gap-1.5 whitespace-nowrap rounded-full bg-gold px-4 font-semibold text-white transition hover:bg-gold-ink active:scale-[.98] md:h-10 md:border md:border-outline md:bg-transparent md:text-gold md:hover:border-gold md:hover:bg-transparent"
        >
          <span className="material-symbols-outlined text-base" aria-hidden>add</span>
          Nuevo lead
        </button>}
        <ThemeToggle className="text-on-surface-variant hover:bg-surface-low" />
        <button type="button" disabled title="Notificaciones (próximamente)" aria-label="Notificaciones" className="hidden rounded-control p-2 text-on-surface-variant lg:block">
          <span className="material-symbols-outlined text-xl" aria-hidden>notifications</span>
        </button>
        <button type="button" disabled title="Ayuda (próximamente)" aria-label="Ayuda" className="hidden rounded-control p-2 text-on-surface-variant lg:block">
          <span className="material-symbols-outlined text-xl" aria-hidden>help_outline</span>
        </button>
        <div className="flex items-center gap-2.5 md:pl-2" title={`${user.full_name} · ${ROLE_LABEL[user.role]}`}>
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-rosa-bg font-semibold text-rosa max-[420px]:hidden" aria-hidden>
            {initials}
          </div>
          {/* sin espacio para el nombre queda el avatar; el lector de pantalla lo sigue leyendo */}
          <div className="sr-only leading-tight min-[1180px]:not-sr-only">
            <p className="max-w-40 truncate font-semibold text-on-surface">{user.full_name}</p>
            <p className="whitespace-nowrap text-label text-on-surface-variant">{ROLE_LABEL[user.role]}</p>
          </div>
          <button
            type="button"
            data-leave
            onClick={async () => {
              await session.logout();
              router.replace("/login");
            }}
            className="rounded-control p-2 text-on-surface-variant hover:bg-surface-low"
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
