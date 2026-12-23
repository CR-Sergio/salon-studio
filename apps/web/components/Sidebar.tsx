"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";
import type { Module } from "@/lib/api";
import { Brand } from "./Brand";
import { usePortal } from "./PortalContext";

// IDENTIDAD_VISUAL.md · menú lateral azul noche de 260 px. Solo enlaza lo que ya existe;
// el resto se habilita en su sprint (PLAN_FASE1.md) o en su fase (SRS §6).
// DEC 06/11/2026 (capa 2): lo que no está en el plan del tenant sale con candado "Disponible en tu plan".
type Item = { label: string; icon: string; href?: string; when?: string; module?: Module };
const SECTIONS: { title: string; items: Item[] }[] = [
  {
    title: "Operaciones",
    items: [
      { label: "Dashboard", icon: "dashboard", href: "/dashboard" },
      { label: "Eventos", icon: "celebration", href: "/eventos" }, // Sprint 11: B01 y B03
      { label: "CRM de Leads", icon: "contacts", href: "/crm" },
      { label: "Cotizador", icon: "calculate", href: "/cotizador" },
      { label: "Calendario", icon: "calendar_today", href: "/calendario" },
      { label: "Ambientación IA", icon: "auto_awesome", href: "/ambientacion", module: "AMBIENTACION_IA" },
      { label: "Simulador WhatsApp", icon: "chat", href: "/simulador-whatsapp", module: "WHATSAPP_COMERCIAL" }, // P-39: solo desarrollo
    ],
  },
  {
    title: "Configuración",
    items: [
      { label: "Reglas de Negocio", icon: "tune", href: "/reglas" },
      { label: "Catálogo de Decoración", icon: "palette", href: "/catalogo" },
      { label: "Recintos", icon: "apartment", href: "/recintos" },
    ],
  },
];

/** La opción del menú de una ruta que pide un módulo: escribir la dirección no abre lo que el menú muestra con candado. */
export const moduleScreen = (pathname: string) =>
  SECTIONS.flatMap((s) => s.items).find((i): i is Item & { module: Module } => !!i.module && !!i.href && pathname.startsWith(i.href));

// El anfitrión (HOST) solo ve sus eventos: B01 y B03 (Operativo §1.1; el CRM es de ADMIN y SALES)
const HOST_SECTIONS = [{ title: "Mi evento", items: [{ label: "Mis eventos", icon: "celebration", href: "/eventos" } as Item] }];

// En el teléfono (md hacia abajo) el menú se abre desde la barra superior: el anfitrión entra desde el enlace de WhatsApp (P-43)
type SidebarProps = { onNewLead: () => void; hasModule: (m: Module) => boolean; isHost: boolean; open: boolean; onClose: () => void };

export function Sidebar({ onNewLead, hasModule, isHost, open, onClose }: SidebarProps) {
  const brand = usePortal().user.tenant?.brand;
  const pathname = usePathname();
  const sections = isHost ? HOST_SECTIONS : SECTIONS;
  const menu = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!open) return;
    menu.current?.querySelector<HTMLElement>("nav a, button")?.focus();
    const escape = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, [open, onClose]);
  return (
    <>
    {open && <button type="button" aria-label="Cerrar menú" onClick={onClose} className="fixed inset-0 z-30 bg-navy/50 md:hidden" />}
    <aside ref={menu} id="menu" className={`fixed inset-y-0 left-0 z-30 w-sidebar flex-col overflow-y-auto bg-navy md:flex ${open ? "flex" : "hidden"}`}>
      <div className="flex flex-col gap-4 px-4 py-5">
        <div className="border-b border-white/10 px-2 pb-4">
          <Brand brand={brand} />
        </div>
        {!isHost && <button
          type="button"
          onClick={onNewLead}
          className="flex h-touch w-full items-center justify-center gap-2 rounded-control bg-gold font-semibold text-white shadow-card transition hover:bg-gold-ink"
        >
          <span className="material-symbols-outlined text-lg" aria-hidden>add_circle</span>
          Nuevo Lead
        </button>}
        {sections.map((section) => (
          <nav key={section.title} aria-label={section.title}>
            <p className="mb-1 px-3 text-label uppercase tracking-wider text-white/70">{section.title}</p>
            <ul className="flex flex-col gap-0.5">
              {section.items.map((item) => {
                const active = item.href && pathname.startsWith(item.href);
                const base = "flex h-10 items-center gap-3 rounded-control border-l-2 px-3 font-medium";
                if (item.module && !hasModule(item.module))
                  return (
                    <li key={item.label}>
                      <span aria-disabled className={`${base} cursor-not-allowed border-transparent text-white/60`} title="Disponible en tu plan">
                        <span className="material-symbols-outlined text-xl" aria-hidden>{item.icon}</span>
                        {item.label}
                        <span className="material-symbols-outlined ml-auto text-base" aria-label="Disponible en tu plan">lock</span>
                      </span>
                    </li>
                  );
                if (!item.href)
                  return (
                    <li key={item.label}>
                      <span aria-disabled className={`${base} cursor-not-allowed border-transparent text-white/60`} title={`Disponible en ${item.when}`}>
                        <span className="material-symbols-outlined text-xl" aria-hidden>{item.icon}</span>
                        {item.label}
                      </span>
                    </li>
                  );
                return (
                  <li key={item.label}>
                    <Link
                      href={item.href}
                      aria-current={active ? "page" : undefined}
                      className={
                        active
                          ? `${base} border-gold-soft bg-gold/25 font-bold text-gold-soft`
                          : `${base} border-transparent text-white/70 transition hover:bg-white/10 hover:text-white`
                      }
                    >
                      <span className={`material-symbols-outlined text-xl ${active ? "icon-fill" : ""}`} aria-hidden>
                        {item.icon}
                      </span>
                      {item.label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>
        ))}
      </div>
    </aside>
    </>
  );
}
