"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { MODULE_LABEL, PROVIDER_LABEL, api, type AiProvider, type Limits, type Module, type TenantAdmin } from "@/lib/api";

// DEC 06/11/2026 · el PLATFORM_OWNER crea salones (tenants), asigna módulos y límites, y ve el consumo del mes.
// El ADMIN de un salón no puede cambiar nada de esto.
const LIMITS: { key: keyof Limits; label: string; usage?: string }[] = [
  { key: "max_renders_month", label: "Renders al mes", usage: "RENDER" },
  { key: "max_whatsapp_month", label: "Mensajes WhatsApp al mes", usage: "WHATSAPP_MESSAGE" },
  { key: "max_users", label: "Usuarios" },
  { key: "max_locations", label: "Recintos" },
];

export default function TenantsPage() {
  const [tenants, setTenants] = useState<TenantAdmin[] | null>(null);
  const [catalog, setCatalog] = useState<{ sellable: Module[]; in_development: Module[] }>({ sellable: [], in_development: [] });
  const [editing, setEditing] = useState<TenantAdmin | "new" | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<TenantAdmin[]>("/platform/tenants").then(setTenants).catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    load();
    api<typeof catalog>("/platform/modules").then(setCatalog).catch(() => {});
  }, [load]);

  const count = (t: TenantAdmin, key: keyof Limits, usage?: string) =>
    usage ? t.usage_month[usage] ?? 0 : key === "max_users" ? t.users : t.locations;

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-6 border-b border-outline/60 pb-5">
        <div>
          <h1 className="font-display text-[32px] leading-10">Salones y planes</h1>
          <p className="mt-1 text-on-surface-variant">Módulos contratados, límites y consumo del mes de cada salón.</p>
        </div>
        <button type="button" onClick={() => setEditing("new")} className="flex h-10 items-center gap-2 rounded-control bg-gold px-4 font-semibold text-white shadow-card hover:bg-gold-ink">
          <span className="material-symbols-outlined text-lg" aria-hidden>add_business</span>
          Nuevo salón
        </button>
      </div>
      {error && <p role="alert" className="mt-4 rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}

      <div className="relative mt-6 overflow-x-auto rounded-card border border-outline bg-surface shadow-card">
        <table className="w-full text-left">
          <thead className="border-b border-outline text-label text-on-surface-variant">
            <tr>
              <th className="px-4 py-3">Salón</th>
              <th className="px-4 py-3">Módulos</th>
              {LIMITS.map((l) => <th key={l.key} className="px-4 py-3">{l.label}</th>)}
              <th className="px-4 py-3">Procesamiento IA</th>
              <th className="px-4 py-3"><span className="sr-only">Acciones</span></th>
            </tr>
          </thead>
          <tbody>
            {tenants?.map((t) => (
              <tr key={t.id} className="border-b border-outline/50 align-top">
                <td className="px-4 py-3">
                  <p className="font-semibold">{t.name}</p>
                  <p className="text-label font-normal text-on-surface-variant">{t.timezone}</p>
                </td>
                <td className="px-4 py-3">
                  <div className="flex max-w-xs flex-wrap gap-1">
                    {t.modules.map((m) => (
                      <span key={m} className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${catalog.in_development.includes(m) ? "bg-surface-high text-on-surface-variant" : "bg-gold/10 text-gold"}`}
                        title={catalog.in_development.includes(m) ? "Contratado, en desarrollo en este entorno" : undefined}>
                        {MODULE_LABEL[m]}
                      </span>
                    ))}
                  </div>
                </td>
                {LIMITS.map((l) => (
                  <td key={l.key} className="px-4 py-3 tabular-nums">
                    {count(t, l.key, l.usage)} / {t[l.key] ?? "∞"}
                  </td>
                ))}
                <td className="px-4 py-3">{t.ai_provider_override ? PROVIDER_LABEL[t.ai_provider_override] : "El global"}</td>
                <td className="px-4 py-3 text-right">
                  <button type="button" onClick={() => setEditing(t)} className="rounded-control px-2 py-1 font-semibold hover:bg-surface-low" aria-label={`Editar ${t.name}`}>Editar</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {tenants?.length === 0 && <p className="p-6 text-center text-on-surface-variant">Aún no hay salones.</p>}
      </div>

      <TenantDialog tenant={editing} catalog={catalog} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load(); }} />
    </>
  );
}

function TenantDialog({ tenant, catalog, onClose, onSaved }: {
  tenant: TenantAdmin | "new" | null; catalog: { sellable: Module[]; in_development: Module[] }; onClose: () => void; onSaved: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const existing = tenant && tenant !== "new" ? tenant : null;

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (tenant && !d.open) {
      setError("");
      d.showModal();
    }
    if (!tenant && d.open) d.close();
  }, [tenant]);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const limit = (k: string) => (String(f.get(k) ?? "").trim() === "" ? null : Number(f.get(k))); // vacío = sin límite
    const body: Record<string, unknown> = {
      name: String(f.get("name")).trim(),
      timezone: String(f.get("timezone")).trim(),
      modules: f.getAll("modules"),
      ...Object.fromEntries(LIMITS.map((l) => [l.key, limit(l.key)])),
    };
    if (existing) body.ai_provider_override = (f.get("ai_provider_override") as AiProvider) || null;
    else body.admin = { email: f.get("admin_email"), full_name: f.get("admin_name"), password: f.get("admin_password") };
    setBusy(true);
    setError("");
    try {
      await api(existing ? `/platform/tenants/${existing.id}` : "/platform/tenants", { method: existing ? "PATCH" : "POST", body: JSON.stringify(body) });
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo guardar");
    } finally {
      setBusy(false);
    }
  }

  const field = (text: string, el: React.ReactNode, span = "") => (
    <label className={`block space-y-1 ${span}`}>
      <span className="text-label text-on-surface-variant">{text}</span>
      {el}
    </label>
  );

  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="tenant-title" className="w-full max-w-2xl rounded-card border border-outline bg-surface p-0 shadow-card backdrop:bg-navy/50">
      {tenant && (
        <form key={existing?.id ?? "new"} onSubmit={onSubmit} className="space-y-5 p-6">
          <div className="flex items-start justify-between">
            <h2 id="tenant-title" className="font-display text-2xl">{existing ? `Plan de ${existing.name}` : "Nuevo salón"}</h2>
            <button type="button" onClick={onClose} aria-label="Cerrar" className="rounded-control p-2 hover:bg-surface-low">
              <span className="material-symbols-outlined" aria-hidden>close</span>
            </button>
          </div>
          <div className="grid grid-cols-2 gap-4">
            {field("Nombre del salón *", <input name="name" required maxLength={200} defaultValue={existing?.name} className={inputCls} />)}
            {field("Zona horaria *", <input name="timezone" required defaultValue={existing?.timezone ?? "America/Mexico_City"} className={inputCls} />)}
          </div>
          <fieldset>
            <legend className="text-label text-on-surface-variant">Módulos contratados (Núcleo siempre incluido)</legend>
            <div className="mt-2 grid grid-cols-2 gap-2">
              {catalog.sellable.map((m) => (
                <label key={m} className="flex items-center gap-2">
                  <input type="checkbox" name="modules" value={m} defaultChecked={existing ? existing.modules.includes(m) : false} className="h-4 w-4 accent-gold" />
                  {MODULE_LABEL[m]}
                  {catalog.in_development.includes(m) && <span className="text-label font-normal text-on-surface-variant">(en desarrollo)</span>}
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset>
            <legend className="text-label text-on-surface-variant">Límites del plan (vacío = sin límite)</legend>
            <div className="mt-2 grid grid-cols-2 gap-4">
              {LIMITS.map((l) => <div key={l.key}>{field(l.label, <input name={l.key} type="number" min={l.key === "max_users" ? 1 : 0} step={1} defaultValue={existing?.[l.key] ?? ""} className={inputCls} />)}</div>)}
            </div>
          </fieldset>
          {existing ? (
            field("Procesamiento IA de este salón",
              <select name="ai_provider_override" defaultValue={existing.ai_provider_override ?? ""} className={inputCls}>
                <option value="">Usar el global</option>
                {(Object.keys(PROVIDER_LABEL) as AiProvider[]).map((p) => <option key={p} value={p}>Forzar: {PROVIDER_LABEL[p]}</option>)}
              </select>)
          ) : (
            <fieldset>
              <legend className="text-label text-on-surface-variant">Primer usuario (Gerencia General)</legend>
              <div className="mt-2 grid grid-cols-2 gap-4">
                {field("Nombre *", <input name="admin_name" required maxLength={200} className={inputCls} />)}
                {field("Correo *", <input name="admin_email" type="email" required className={inputCls} />)}
                {field("Contraseña inicial *", <input name="admin_password" type="password" required minLength={8} autoComplete="new-password" className={inputCls} />, "col-span-2")}
              </div>
            </fieldset>
          )}
          {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
          <div className="flex justify-end gap-3">
            <button type="button" onClick={onClose} className="h-10 rounded-control border border-outline px-4 font-semibold hover:bg-surface-low">Cancelar</button>
            <button disabled={busy} className="h-10 rounded-control bg-gold px-5 font-semibold text-white hover:bg-gold-ink disabled:opacity-60">{busy ? "Guardando…" : "Guardar"}</button>
          </div>
        </form>
      )}
    </dialog>
  );
}
