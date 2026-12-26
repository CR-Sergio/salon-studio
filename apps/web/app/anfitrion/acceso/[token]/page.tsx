"use client";

// P-43: el anfitrión abre el enlace de un solo uso que le llegó por WhatsApp al confirmar su fecha (anticipo
// registrado → WON) y define su contraseña (y su correo, si no lo había dado). Sin sesión; luego entra por /login.
import Link from "next/link";
import { use, useEffect, useLayoutEffect, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { api } from "@/lib/api";
import { applyBrand, type Brand } from "@/lib/brand";

interface Invite { tenant: string; brand: Brand; name: string; needs_email: boolean }

// bcrypt solo usa 72 bytes (el core-api rechaza más): se avisa en vez de recortar lo que se pega
const tooLong = (password: string) => new TextEncoder().encode(password).length > 72;

const enterCls = "mt-5 flex h-11 items-center justify-center rounded-control bg-gold font-semibold text-white hover:bg-gold-ink";

export default function HostAccessPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  const path = `/public/host-invites/${encodeURIComponent(token)}`;
  const [invite, setInvite] = useState<Invite | null>(null);
  const [error, setError] = useState("");
  const [done, setDone] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [password, setPassword] = useState("");

  useEffect(() => {
    api<Invite>(path).then(setInvite).catch((e) => setError(e.message));
  }, [path]);

  const brand = invite?.brand;
  useLayoutEffect(() => (brand ? applyBrand(brand) : undefined), [brand]);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    if (tooLong(password)) return;
    if (f.get("password") !== f.get("confirm")) {
      setError("Las contraseñas no coinciden");
      return;
    }
    setSending(true);
    setError("");
    try {
      const body = { password: f.get("password"), ...(invite?.needs_email ? { email: f.get("email") } : {}) };
      const r = await api<{ email: string }>(path, { method: "POST", body: JSON.stringify(body) });
      setDone(r.email);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo guardar");
    }
    setSending(false);
  }

  return (
    <main className="grid min-h-screen place-items-center bg-background px-4">
      <section className="w-full max-w-sm rounded-card border border-outline bg-surface p-6 shadow-card">
        {brand?.logo_url ? <img src={brand.logo_url} alt={brand.name} className="h-12 max-w-40 object-contain" />
          : <span className="material-symbols-outlined text-3xl text-gold" aria-hidden>celebration</span>}
        <h1 className="mt-2 font-display text-[26px] leading-8">Tu panel de anfitrión</h1>
        {done ? (
          <>
            <p className="mt-2 text-on-surface-variant">Listo. Entra con <b>{done}</b> y la contraseña que acabas de crear.</p>
            <Link href="/login" className={enterCls}>Entrar</Link>
          </>
        ) : !invite ? (
          <>
            <p role={error ? "alert" : undefined} className={`mt-2 ${error ? "text-error" : "text-on-surface-variant"}`}>{error || "Cargando…"}</p>
            {error && <Link href="/login" className={enterCls}>Ya tengo mi cuenta: entrar</Link>}
          </>
        ) : (
          <form onSubmit={submit} className="mt-3 space-y-3">
            <p className="break-words text-on-surface-variant">Hola, {invite.name}. {invite.tenant} confirmó tu fecha: crea tu acceso para preparar tu evento.</p>
            {invite.needs_email && (
              <label className="block space-y-1"><span className="text-label text-on-surface-variant">Tu correo</span>
                <input name="email" type="email" required autoComplete="email" className={inputCls} /></label>
            )}
            <label className="block space-y-1"><span className="text-label text-on-surface-variant">Contraseña (mínimo 10 caracteres)</span>
              <input name="password" type="password" required minLength={10} autoComplete="new-password" className={inputCls}
                value={password} onChange={(e) => setPassword(e.target.value)} /></label>
            {tooLong(password) && (
              <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">
                La contraseña es demasiado larga: usa máximo 72 caracteres (las letras con acento cuentan como dos).
              </p>
            )}
            <label className="block space-y-1"><span className="text-label text-on-surface-variant">Repite la contraseña</span>
              <input name="confirm" type="password" required minLength={10} autoComplete="new-password" className={inputCls} /></label>
            {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
            <button disabled={sending} className="h-11 w-full rounded-control bg-gold font-semibold text-white hover:bg-gold-ink disabled:opacity-50">
              {sending ? "Guardando…" : "Crear mi acceso"}
            </button>
          </form>
        )}
      </section>
    </main>
  );
}
