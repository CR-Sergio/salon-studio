"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { api, type TenantAdmin } from "@/lib/api";
import { dateTime } from "@/lib/format";

// P-39 · WhatsApp por salón (Meta Cloud API): credenciales cifradas, "Probar conexión" obligatoria antes de activar
// (como P-22) y cola de fallidos del bot. Sin mockup de Stitch: tokens de IDENTIDAD_VISUAL, como el resto del panel.
type Channel = {
  id: string; provider: "SIMULATOR" | "META_CLOUD"; phone_number_id: string; credentials_hint: string | null; enabled: boolean;
  last_test_ok: boolean | null; last_test_at: string | null; last_test_detail: string | null;
};
type Dead = { id: string; tenant: string; phone: string; attempts: number; last_error: string | null; created_at: string };
const when = (iso?: string | null) => (iso ? dateTime(iso) : "—");
// Mismos límites que MetaCredentials en el core-api, que además quita los espacios de las orillas
const META_ID = { type: "text", pattern: "\\s*[0-9]{5,30}\\s*" };
const FIELDS = [
  ["phone_number_id", "Phone number ID", "Solo números, de 5 a 30.", META_ID],
  ["waba_id", "WhatsApp Business Account ID", "Solo números, de 5 a 30.", META_ID],
  ["access_token", "Token de acceso", "20 caracteres o más.", { type: "password", minLength: 20, maxLength: 1000 }],
  ["app_secret", "App Secret", "16 caracteres o más.", { type: "password", minLength: 16, maxLength: 200 }],
  ["verify_token", "Verify token", "Lo inventas tú, de 16 caracteres o más. Usa el mismo en Meta.", { type: "password", minLength: 16, maxLength: 200 }],
] as const;

function channelState({ enabled, last_test_ok }: Channel) {
  if (last_test_ok !== false) return enabled ? "Activo" : "Sin probar";
  return enabled ? "Activo · la última prueba falló" : "Apagado · la prueba falló";
}

function TenantChannels({ tenant, focused }: { tenant: TenantAdmin; focused: boolean }) {
  const card = useRef<HTMLElement>(null);
  const [channels, setChannels] = useState<Channel[]>([]);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    api<Channel[]>(`/platform/tenants/${tenant.id}/whatsapp`).then(setChannels).catch((e) => setError(e.message));
  }, [tenant.id]);
  useEffect(load, [load]);
  // Desde la configuración de una empresa se llega con ?empresa=<id> (DEC 23/12/2026): su tarjeta queda a la vista y enfocada
  useEffect(() => {
    if (!focused) return;
    card.current?.scrollIntoView({ block: "start" });
    card.current?.focus({ preventScroll: true });
  }, [focused]);

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await fn();
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo completar");
    } finally {
      setBusy(false);
    }
  }

  const save = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    return run(async () => {
      await api(`/platform/tenants/${tenant.id}/whatsapp`, { method: "PUT", body: JSON.stringify(body) });
      setEditing(false);
    });
  };

  const meta = channels.find((c) => c.provider === "META_CLOUD");
  return (
    <article ref={card} tabIndex={-1} className={`scroll-mt-4 space-y-3 rounded-card border bg-surface p-5 shadow-card ${focused ? "border-gold ring-2 ring-gold/60" : "border-outline"}`} aria-label={`WhatsApp de ${tenant.name}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-card text-on-surface">{tenant.name}</h2>
        <button type="button" onClick={() => setEditing(!editing)} className="whitespace-nowrap rounded-control border border-outline px-3 py-1.5 font-semibold hover:bg-surface-low">
          {meta ? "Cambiar credenciales" : "Conectar número de Meta"}
        </button>
      </div>
      {channels.length === 0 && <p className="text-on-surface-variant">Sin número de WhatsApp.</p>}
      {channels.map((c) => (
        <div key={c.id} className="flex flex-wrap items-center gap-3 rounded-control bg-surface-low p-3">
          <span className="font-semibold">{c.provider === "META_CLOUD" ? "Meta Cloud API" : "Simulador"}</span>
          <span className="text-on-surface-variant">{c.credentials_hint}</span>
          <span className={`rounded-full px-2 py-0.5 text-label ${c.enabled ? "bg-success-bg text-success" : "bg-gold-soft text-gold-ink"}`}>
            {channelState(c)}
          </span>
          {c.provider === "META_CLOUD" && (
            <>
              <span className="text-label text-on-surface-variant">Última prueba: {when(c.last_test_at)} {c.last_test_detail ? `· ${c.last_test_detail}` : ""}</span>
              <button type="button" disabled={busy} onClick={() => run(() => api(`/platform/tenants/${tenant.id}/whatsapp/${c.id}/test`, { method: "POST" }))}
                className="ml-auto rounded-control bg-gold px-3 py-1.5 font-semibold text-white hover:bg-gold-ink disabled:opacity-60">Probar conexión</button>
            </>
          )}
          {c.last_test_ok === false && (
            <p className="w-full text-label text-error">
              {c.enabled ? "El número sigue atendiendo. Si los mensajes no llegan, revisa las credenciales." : "No se reciben ni se mandan mensajes por este número."}
            </p>
          )}
        </div>
      ))}
      {editing && (
        <form onSubmit={save} className="grid gap-3 md:grid-cols-2" autoComplete="off">
          {FIELDS.map(([name, label, help, rules]) => (
            <div key={name} className="space-y-1.5">
              <label className="block space-y-1.5">
                <span className="text-label text-on-surface-variant">{label}</span>
                <input name={name} required {...rules} title={help} aria-describedby={`${tenant.id}-${name}`} className={inputCls} />
              </label>
              <p id={`${tenant.id}-${name}`} className="text-label font-normal text-on-surface-variant">{help}</p>
            </div>
          ))}
          <p className="text-label text-on-surface-variant md:col-span-2">Se guardan cifradas; después solo se ven los últimos 4 caracteres. Al guardarlas, el número deja de atender mensajes hasta que pase la prueba.</p>
          <button disabled={busy} className="h-touch rounded-control bg-gold font-semibold text-white hover:bg-gold-ink disabled:opacity-60 md:col-span-2">Guardar credenciales</button>
        </form>
      )}
      {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
    </article>
  );
}

export default function WhatsAppPanelPage() {
  const [tenants, setTenants] = useState<TenantAdmin[]>([]);
  const [tenantsError, setTenantsError] = useState("");
  const [wanted, setWanted] = useState<string | null>(null);
  // null = cargando; un error se dice como error, nunca como "Sin mensajes fallidos" (PLAN_FASE3 §10 Sprint 9)
  const [dead, setDead] = useState<Dead[] | null>(null);
  const [deadError, setDeadError] = useState("");
  useEffect(() => {
    setWanted(new URLSearchParams(window.location.search).get("empresa"));
    api<TenantAdmin[]>("/platform/tenants").then(setTenants).catch((e) => setTenantsError(`No se pudieron cargar los salones: ${e.message}`));
    api<Dead[]>("/platform/whatsapp/dead-letters").then(setDead).catch((e) => setDeadError(`No se pudo cargar la cola de fallidos: ${e.message}`));
  }, []);

  return (
    <div className="space-y-6">
      <h1 className="font-display text-3xl text-on-surface">WhatsApp</h1>
      <p className="max-w-3xl text-on-surface-variant">
        Cada salón usa su propio número de la Meta Cloud API.
      </p>
      {tenantsError && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{tenantsError}</p>}
      {tenants.map((t) => <TenantChannels key={t.id} tenant={t} focused={t.id === wanted} />)}
      <section aria-labelledby="dead-title" className="space-y-3">
        <h2 id="dead-title" className="text-card text-on-surface">Cola de fallidos</h2>
        {deadError ? <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{deadError}</p>
          : dead === null ? <p className="text-on-surface-variant">Cargando…</p>
          : dead.length === 0 ? <p className="text-on-surface-variant">Sin mensajes fallidos.</p> : (
          <div className="overflow-x-auto rounded-card border border-outline bg-surface shadow-card">
          <table className="w-full text-left">
            <thead className="bg-surface-low text-label uppercase">
              <tr><th className="p-3">Fecha</th><th className="p-3">Salón</th><th className="p-3">Teléfono</th><th className="p-3">Intentos</th><th className="p-3">Último error</th></tr>
            </thead>
            <tbody>
              {dead.map((d) => (
                <tr key={d.id} className="border-t border-outline">
                  <td className="p-3">{when(d.created_at)}</td><td className="p-3">{d.tenant}</td><td className="p-3">{d.phone}</td>
                  <td className="p-3">{d.attempts}</td><td className="p-3 text-on-surface-variant">{d.last_error}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        )}
      </section>
    </div>
  );
}
