"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { NewLeadDialog } from "@/components/NewLeadDialog";
import { Sidebar } from "@/components/Sidebar";
import { Topbar } from "@/components/Topbar";
import { api, session, type User } from "@/lib/api";

// Layout del portal (IDENTIDAD_VISUAL.md): menú lateral + barra superior; exige sesión
export default function PortalLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [newLead, setNewLead] = useState(false);

  useEffect(() => {
    if (!session.get()) {
      router.replace("/login");
      return;
    }
    api<User>("/auth/me").then(setUser).catch(() => router.replace("/login"));
  }, [router]);

  if (!user) return <p className="p-8 text-on-surface-variant">Cargando…</p>;

  return (
    <>
      <Sidebar onNewLead={() => setNewLead(true)} />
      <div className="ml-sidebar flex h-screen flex-col overflow-hidden">
        <Topbar user={user} onNewLead={() => setNewLead(true)} />
        {children}
      </div>
      <NewLeadDialog open={newLead} onClose={() => setNewLead(false)} />
    </>
  );
}
