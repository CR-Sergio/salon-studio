"use client";

import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { ModuleOff } from "@/components/ModuleOff";
import { NewLeadDialog } from "@/components/NewLeadDialog";
import { PortalContext } from "@/components/PortalContext";
import { moduleScreen, Sidebar } from "@/components/Sidebar";
import { Topbar } from "@/components/Topbar";
import { useSameUser } from "@/lib/use-same-user";
import { api, session, type Location, type Module, type User } from "@/lib/api";
import { applyBrand } from "@/lib/brand";
import { setCompanyLabels } from "@/lib/company-labels";
import { setSalonTimeZone } from "@/lib/format";

const LOCATION_KEY = "salon.location";

// Layout del portal (IDENTIDAD_VISUAL.md): menú lateral + barra superior; exige sesión
export default function PortalLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const [locations, setLocations] = useState<Location[]>([]);
  const [activeLocationId, setActive] = useState("");
  const [newLead, setNewLead] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  const menuButton = useRef<HTMLButtonElement>(null);
  const shown = useRef("");

  const closeMenu = useCallback(() => setMenuOpen(false), []);
  useEffect(() => {
    if (!menuOpen) return;
    const button = menuButton.current;
    return () => button?.focus(); // ya cerrado: mientras lo de atrás está inert no recibe el foco
  }, [menuOpen]);

  // La primera vez, y al volver a la pestaña si la empresa cambió su marca, sus nombres o su plan
  const show = useCallback((me: User) => {
    const now = JSON.stringify(me);
    if (now === shown.current) return;
    shown.current = now;
    setSalonTimeZone(me.tenant?.timezone); // antes de pintar: las pantallas formatean en la zona del salón
    if (me.tenant) setCompanyLabels(me.tenant); // igual: los nombres de eventos y etapas de la empresa
    setUser(me);
  }, []);

  const reloadLocations = useCallback(() => {
    api<Location[]>("/locations").then(setLocations).catch(() => setLocations([]));
  }, []);

  useEffect(() => {
    if (!session.exists()) {
      router.replace("/login");
      return;
    }
    api<User>("/auth/me")
      .then((me) => {
        if (me.role === "PLATFORM_OWNER") return router.replace("/plataforma");
        show(me);
        if (me.role !== "HOST") reloadLocations(); // los recintos son del salón: al anfitrión le contesta 403
      })
      .catch(() => router.replace("/login"));
    setActive(localStorage.getItem(LOCATION_KEY) ?? "");
  }, [router, reloadLocations, show]);

  useSameUser(user?.id, show);

  const brand = user?.tenant?.brand;
  useLayoutEffect(() => (brand ? applyBrand(brand) : undefined), [brand]);

  const setActiveLocationId = (id: string) => {
    setActive(id);
    localStorage.setItem(LOCATION_KEY, id);
  };

  useEffect(() => setMenuOpen(false), [pathname]);
  useEffect(() => { // en pantalla ancha el menú siempre está a la vista: lo de atrás no se queda sin foco
    const wide = window.matchMedia("(min-width: 768px)");
    const close = () => { if (wide.matches) setMenuOpen(false); };
    wide.addEventListener("change", close);
    return () => wide.removeEventListener("change", close);
  }, []);

  const isHost = user?.role === "HOST";
  useEffect(() => {
    if (isHost && !pathname.startsWith("/eventos")) router.replace("/eventos"); // el anfitrión solo entra a sus eventos
  }, [isHost, pathname, router]);

  if (!user || (isHost && !pathname.startsWith("/eventos"))) return <p className="p-8 text-on-surface-variant">Cargando…</p>;

  const portal = {
    user,
    isAdmin: user.role === "ADMIN",
    hasModule: (m: Module) => !!user.tenant?.modules.includes(m), // capa 2 (web): GET /me decide menú y pantallas
    locations,
    reloadLocations,
    // si el recinto guardado ya no existe, se vuelve a "todos"
    activeLocationId: locations.some((l) => l.id === activeLocationId) ? activeLocationId : "",
    setActiveLocationId,
    openNewLead: () => setNewLead(true),
  };

  const screen = moduleScreen(pathname);
  const locked = screen && !portal.hasModule(screen.module);

  return (
    <PortalContext.Provider value={portal}>
      <Sidebar onNewLead={portal.openNewLead} hasModule={portal.hasModule} isHost={isHost} open={menuOpen} onClose={closeMenu} />
      <div inert={menuOpen} className="flex h-screen flex-col overflow-hidden md:ml-sidebar">
        <Topbar menuOpen={menuOpen} onMenu={() => setMenuOpen(true)} menuButton={menuButton} />
        {locked ? <ModuleOff title={screen.label} contracted={!!user.tenant?.contracted_modules.includes(screen.module)} /> : children}
      </div>
      <NewLeadDialog open={newLead} onClose={() => setNewLead(false)} />
    </PortalContext.Provider>
  );
}
