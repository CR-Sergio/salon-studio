"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Brand } from "@/components/Brand";
import { ThemeToggle } from "@/components/ThemeToggle";
import { TotpSetup } from "@/components/TotpSetup";
import { api, session, type User } from "@/lib/api";
import { useSameUser } from "@/lib/use-same-user";

// Panel del dueño de la plataforma (DEC 06/11/2026): separado del portal del salón, sin datos de ningún tenant.
// No hay mockup de Stitch para este panel: se arma con los tokens de IDENTIDAD_VISUAL.md (registrado en DECISIONES).
const NAV = [
  { href: "/plataforma", label: "Empresas", icon: "storefront" },
  { href: "/plataforma/ia", label: "Procesamiento IA", icon: "memory" },
  { href: "/plataforma/whatsapp", label: "WhatsApp", icon: "chat" }, // P-39
];

export default function PlatformLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const [changingTotp, setChangingTotp] = useState(false);

  useEffect(() => {
    if (!session.exists()) {
      router.replace("/login");
      return;
    }
    api<User>("/auth/me")
      .then((me) => (me.role === "PLATFORM_OWNER" ? setUser(me) : router.replace("/dashboard")))
      .catch(() => router.replace("/login"));
  }, [router]);

  useSameUser(user?.id);

  if (!user) return <p className="p-8 text-on-surface-variant">Cargando…</p>;

  return (
    <div className="min-h-screen bg-background">
      <header className="flex flex-wrap items-center gap-x-6 gap-y-3 bg-menu px-4 py-3 sm:px-8">
        <Brand />
        <nav aria-label="Plataforma" className="order-last flex w-full gap-1 lg:order-none lg:w-auto">
          {NAV.map((n) => {
            const active = n.href === "/plataforma" ? pathname === n.href || pathname.startsWith("/plataforma/empresas") : pathname.startsWith(n.href);
            return (
              <Link key={n.href} href={n.href} aria-current={active ? "page" : undefined}
                className={`flex h-10 items-center gap-2 whitespace-nowrap rounded-control px-3 font-medium ${active ? "bg-white/15 text-white" : "text-white/75 hover:bg-white/10 hover:text-white"}`}>
                <span className="material-symbols-outlined hidden text-xl sm:inline" aria-hidden>{n.icon}</span>
                {n.label}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto flex items-center gap-1 text-white/80 sm:gap-3">
          <ThemeToggle className="hover:bg-white/10" />
          <span className="hidden sm:inline">{user.full_name}</span>
          {user.totp_enabled && (
            <button type="button" onClick={() => setChangingTotp(true)} className="rounded-control px-3 py-1.5 hover:bg-white/10">
              Cambiar verificación
            </button>
          )}
          <button type="button" data-leave onClick={async () => { await session.logout(); router.replace("/login"); }} className="rounded-control px-3 py-1.5 hover:bg-white/10">
            Salir
          </button>
        </div>
      </header>
      <main className={`mx-auto px-4 pb-10 pt-6 sm:px-8 ${pathname.startsWith("/plataforma/empresas") ? "max-w-[1440px]" : "max-w-7xl"}`}>
        {/* DEC 12/11/2026: el panel exige la verificación en dos pasos */}
        {changingTotp && <TotpSetup onDone={() => setChangingTotp(false)} change={{ onCancel: () => setChangingTotp(false) }} />}
        {/* oculto y no desmontado: lo capturado sin guardar sigue ahí al volver */}
        {user.totp_enabled ? <div hidden={changingTotp}>{children}</div> : <TotpSetup onDone={() => setUser({ ...user, totp_enabled: true })} />}
      </main>
    </div>
  );
}
