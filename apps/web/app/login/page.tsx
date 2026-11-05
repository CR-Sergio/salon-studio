"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Brand } from "@/components/Brand";
import { api, session, type User } from "@/lib/api";

// Sin mockup de Stitch: se arma con los tokens de docs/IDENTIDAD_VISUAL.md
export default function LoginPage() {
  const router = useRouter();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      const { access_token } = await api<{ access_token: string }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: form.get("email"), password: form.get("password") }),
      });
      session.set(access_token);
      const me = await api<User>("/auth/me");
      router.replace(me.role === "PLATFORM_OWNER" ? "/plataforma" : "/dashboard"); // DEC: panel propio, separado del salón
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo iniciar sesión");
      setBusy(false);
    }
  }

  const input =
    "h-touch w-full rounded-control border border-outline bg-surface-low px-3 text-body focus:border-gold focus:outline-none focus:ring-1 focus:ring-gold";

  return (
    <main className="grid min-h-screen lg:grid-cols-2">
      <section className="hidden flex-col justify-between bg-navy p-12 lg:flex">
        <Brand />
        <p className="max-w-md font-display text-4xl leading-tight text-white">
          Del primer mensaje al último invitado, todo en un mismo lugar.
        </p>
        <p className="text-label uppercase tracking-widest text-white/50">Portal administrativo y de ventas</p>
      </section>

      <section className="flex items-center justify-center p-6">
        <form onSubmit={onSubmit} className="w-full max-w-sm space-y-5 rounded-card border border-outline bg-surface p-8 shadow-card">
          <div className="lg:hidden">
            <div className="inline-block rounded-card bg-navy p-3">
              <Brand />
            </div>
          </div>
          <div>
            <h1 className="font-display text-3xl text-on-surface">Iniciar sesión</h1>
            <p className="mt-1 text-on-surface-variant">Entra con el correo de tu salón.</p>
          </div>
          <label className="block space-y-1.5">
            <span className="text-label text-on-surface-variant">Correo electrónico</span>
            <input name="email" type="email" required autoComplete="email" className={input} />
          </label>
          <label className="block space-y-1.5">
            <span className="text-label text-on-surface-variant">Contraseña</span>
            <input name="password" type="password" required autoComplete="current-password" className={input} />
          </label>
          {error && (
            <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">
              {error}
            </p>
          )}
          <button
            disabled={busy}
            className="h-touch w-full rounded-control bg-gold font-semibold text-white shadow-card transition hover:bg-gold-ink disabled:opacity-60"
          >
            {busy ? "Entrando…" : "Entrar"}
          </button>
        </form>
      </section>
    </main>
  );
}
