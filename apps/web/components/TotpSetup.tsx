"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { DemoSkipTotp } from "@/components/DemoSkipTotp";
import { inputCls } from "@/components/LeadForm";

// DEC 12/11/2026 (Paso 0): activar o cambiar la verificación en dos pasos del dueño de la plataforma.
// Sin mockup de Stitch: tokens de docs/IDENTIDAD_VISUAL.md, como el resto del panel.
type Setup = { secret: string; otpauth_uri: string; qr_svg: string };

// `change`: ya está activa y se liga otro teléfono; el core-api pide un código vigente antes de dar el QR nuevo.
export function TotpSetup({ onDone, change }: { onDone: () => void; change?: { onCancel: () => void } }) {
  const [setup, setSetup] = useState<Setup | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo completar");
    } finally {
      setBusy(false);
    }
  }

  const start = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const current = String(new FormData(e.currentTarget).get("current_code") ?? "").replace(/\s/g, "");
    return run(async () =>
      setSetup(await api<Setup>("/auth/totp/setup", { method: "POST", body: change && JSON.stringify({ current_code: current }) })));
  };

  const enable = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const code = String(new FormData(e.currentTarget).get("code") ?? "").trim();
    return run(async () => {
      const r = await api<{ backup_codes: string[] }>("/auth/totp/enable", { method: "POST", body: JSON.stringify({ code }) });
      setCodes(r.backup_codes);
    });
  };

  const box = "max-w-xl space-y-4 rounded-card border border-outline bg-surface p-6 shadow-card";
  const primary = "h-touch rounded-control bg-gold px-5 font-semibold text-white shadow-card hover:bg-gold-ink disabled:opacity-60";

  if (codes)
    return (
      <section className={box} aria-labelledby="totp-codes">
        <h1 id="totp-codes" className="font-display text-2xl text-on-surface">Códigos de respaldo</h1>
        <p className="text-on-surface-variant">
          Guárdalos en un lugar seguro. Cada uno sirve <strong>una sola vez</strong> si no tienes tu teléfono. No se volverán a mostrar.
        </p>
        <ul aria-label="Códigos de respaldo" className="grid grid-cols-2 gap-2 font-mono text-lg">
          {codes.map((c) => <li key={c} className="rounded-control bg-surface-low px-3 py-1.5">{c}</li>)}
        </ul>
        <button type="button" onClick={onDone} className={primary}>Ya los guardé, continuar</button>
      </section>
    );

  return (
    <section className={box} aria-labelledby="totp-title">
      <h1 id="totp-title" className="font-display text-2xl text-on-surface">{change ? "Cambiar verificación" : "Verificación en dos pasos"}</h1>
      <p className="text-on-surface-variant">
        {change
          ? "Liga otro teléfono y recibe códigos de respaldo nuevos. El teléfono y los códigos de antes dejan de servir cuando actives el nuevo."
          : "El panel de la plataforma pide un código de una app de autenticación (Google Authenticator, Microsoft Authenticator, Aegis…) además de tu contraseña."}
      </p>
      {!setup ? (
        <form onSubmit={start} className="space-y-4">
          {change && (
            <label className="block space-y-1.5">
              <span className="text-label text-on-surface-variant">Código actual o de respaldo</span>
              <input name="current_code" autoComplete="one-time-code" required minLength={6} maxLength={16} className={inputCls} />
            </label>
          )}
          <button disabled={busy} className={primary}>Generar código QR</button>
        </form>
      ) : (
        <form onSubmit={enable} className="space-y-4">
          {/* SVG generado por el core-api; como imagen, sin insertar HTML */}
          <img src={`data:image/svg+xml;utf8,${encodeURIComponent(setup.qr_svg)}`} alt="Código QR para la app de autenticación" className="h-48 w-48 rounded-control bg-white p-2" />
          <p className="text-label text-on-surface-variant">
            ¿No puedes escanear? Escribe esta clave en la app: <code data-testid="totp-secret" className="break-all font-mono text-on-surface">{setup.secret}</code>
          </p>
          <label className="block space-y-1.5">
            <span className="text-label text-on-surface-variant">Código de 6 dígitos</span>
            <input name="code" inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} required className={inputCls} />
          </label>
          <button disabled={busy} className={primary}>Activar</button>
        </form>
      )}
      {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
      {!change && <DemoSkipTotp onDone={onDone} />}
      {change && (
        <button type="button" onClick={change.onCancel} disabled={busy} className="rounded-control px-3 py-1.5 text-on-surface-variant hover:bg-surface-low">
          Cancelar
        </button>
      )}
    </section>
  );
}
