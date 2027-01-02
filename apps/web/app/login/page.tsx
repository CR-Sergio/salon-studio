"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Brand } from "@/components/Brand";
import { ThemeToggle } from "@/components/ThemeToggle";
import { DemoSkipTotp } from "@/components/DemoSkipTotp";
import { api, EXPIRED_KEY, session, type User } from "@/lib/api";

// Sin mockup de Stitch: se arma con los tokens de docs/IDENTIDAD_VISUAL.md
const EXPIRED_NOTICE: Record<string, string> = {
  expired: "Tu sesión venció. Entra de nuevo para continuar.",
  unsaved: "Tu sesión venció y lo último no se guardó. Entra de nuevo y vuelve a capturarlo.",
};

export default function LoginPage() {
  const router = useRouter();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [mfaToken, setMfaToken] = useState<string | null>(null); // DEC 12/11/2026: segundo paso (TOTP)

  const [expired, setExpired] = useState("");
  useEffect(() => setExpired(EXPIRED_NOTICE[sessionStorage.getItem(EXPIRED_KEY) ?? ""] ?? ""), []);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    setExpired("");
    sessionStorage.removeItem(EXPIRED_KEY);
    try {
      // la sesión llega como cookie httpOnly (DEC 12/11/2026); el token del cuerpo no se guarda
      type LoginOut = { mfa_required: boolean; mfa_token: string | null };
      const r = mfaToken
        ? await api<LoginOut>("/auth/login/totp", { method: "POST", body: JSON.stringify({ mfa_token: mfaToken, code: form.get("code") }) })
        : await api<LoginOut>("/auth/login", {
            method: "POST",
            body: JSON.stringify({ email: form.get("email"), password: form.get("password") }),
          });
      if (r.mfa_required && r.mfa_token) {
        setMfaToken(r.mfa_token);
        setBusy(false);
        return;
      }
      const me = await api<User>("/auth/me");
      if (me.role === "WORKER") {
        await session.logout();
        setError("Esta cuenta es para la app de recepción. Entra con ella en el iPad o teléfono de la puerta.");
        setBusy(false);
        return;
      }
      router.replace(me.role === "PLATFORM_OWNER" ? "/plataforma" : me.role === "HOST" ? "/eventos" : "/dashboard"); // DEC: panel propio, separado del salón
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo iniciar sesión");
      setBusy(false);
    }
  }

  const input =
    "h-touch w-full rounded-control border border-outline bg-surface-low px-3 text-body focus:border-gold focus:outline-none focus:ring-1 focus:ring-gold";

  return (
    <main className="grid min-h-screen lg:grid-cols-2">
      <section className="hidden flex-col justify-between bg-menu p-12 lg:flex">
        <Brand />
        <p className="max-w-md font-display text-4xl leading-tight text-white">
          Del primer mensaje al último invitado, todo en un mismo lugar.
        </p>
        <p className="text-label text-white/75">Portal administrativo y de ventas</p>
      </section>

      <section className="relative flex items-center justify-center p-6">
        <ThemeToggle className="absolute right-4 top-4 text-on-surface-variant hover:bg-surface-high" />
        <form onSubmit={onSubmit} className="w-full max-w-sm space-y-5 rounded-card border border-outline bg-surface p-8 shadow-card">
          <div className="lg:hidden">
            <div className="inline-block rounded-card bg-menu p-3">
              <Brand />
            </div>
          </div>
          <div>
            <h1 className="font-display text-3xl text-on-surface">{mfaToken ? "Verificación en dos pasos" : "Iniciar sesión"}</h1>
            <p className="mt-1 text-on-surface-variant">
              {mfaToken ? "Escribe el código de tu app de autenticación o uno de tus códigos de respaldo." : "Entra con el correo de tu salón."}
            </p>
          </div>
          {expired && <p role="status" className="rounded-control bg-gold-soft px-3 py-2 text-gold-ink">{expired}</p>}
          {mfaToken ? (
            <label className="block space-y-1.5">
              <span className="text-label text-on-surface-variant">Código de verificación</span>
              {/* eslint-disable-next-line jsx-a11y/no-autofocus -- único campo del paso que el usuario acaba de pedir; sin foco tendría que buscarlo */}
              <input name="code" required autoFocus autoComplete="one-time-code" minLength={6} maxLength={16} className={input} />
            </label>
          ) : (
            <>
              <label className="block space-y-1.5">
                <span className="text-label text-on-surface-variant">Correo electrónico</span>
                <input name="email" type="email" required autoComplete="email" className={input} />
              </label>
              <label className="block space-y-1.5">
                <span className="text-label text-on-surface-variant">Contraseña</span>
                <input name="password" type="password" required autoComplete="current-password" className={input} />
              </label>
            </>
          )}
          {error && (
            <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">
              {error}
            </p>
          )}
          <button
            disabled={busy}
            className="h-touch w-full rounded-full bg-gold font-semibold text-white transition hover:bg-gold-ink disabled:opacity-60"
          >
            {busy ? "Entrando…" : mfaToken ? "Verificar" : "Entrar"}
          </button>
          {mfaToken && (
            <button type="button" onClick={() => { setMfaToken(null); setError(""); }} disabled={busy}
              className="h-touch w-full rounded-control text-on-surface-variant hover:bg-surface-low">
              Volver
            </button>
          )}
          {mfaToken && <DemoSkipTotp mfaToken={mfaToken} onDone={() => router.replace("/plataforma")} />}
        </form>
      </section>
    </main>
  );
}
