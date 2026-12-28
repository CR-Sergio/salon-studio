"use client";

import { useState } from "react";
import { api } from "@/lib/api";

// MrM 28/12/2026: solo en la demo privada. La ruta existe únicamente en deploy/demo/demo_totp.py
const DEMO = process.env.NEXT_PUBLIC_DEMO_SKIP_TOTP === "1";

/** `mfaToken`: el que da /auth/login cuando la cuenta ya tiene el código activado. */
export function DemoSkipTotp({ mfaToken = null, onDone }: { mfaToken?: string | null; onDone: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (!DEMO) return null;

  async function skip() {
    setBusy(true);
    setError("");
    try {
      await api("/auth/totp/skip", { method: "POST", body: JSON.stringify({ mfa_token: mfaToken }) });
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo saltar este paso");
      setBusy(false);
    }
  }

  return (
    <>
      <button type="button" onClick={skip} disabled={busy}
        className="h-touch w-full rounded-control border border-outline px-5 font-semibold text-on-surface-variant hover:bg-surface-low disabled:opacity-60">
        Saltar este paso (solo en la demo)
      </button>
      {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
    </>
  );
}
