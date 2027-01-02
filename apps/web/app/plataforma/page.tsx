"use client";

// Empresas cliente (DEC 06/11/2026): el PLATFORM_OWNER las crea y entra a configurar cada una.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Field, Icon, ghost, primary } from "@/components/company/fields";
import { LIMITS } from "@/components/company/draft";
import { inputCls } from "@/components/LeadForm";
import { MODULE_LABEL, api, type TenantAdmin } from "@/lib/api";
import { companyConfig, type CompanyTemplate } from "@/lib/company-config";

export default function CompaniesPage() {
  const [tenants, setTenants] = useState<TenantAdmin[] | null>(null);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { api<TenantAdmin[]>("/platform/tenants").then(setTenants).catch((e) => setError(e.message)); }, []);
  const used = (t: TenantAdmin, l: (typeof LIMITS)[number]) => (l.usage ? t.usage_month[l.usage] ?? 0 : l.key === "max_users" ? t.users : t.locations);

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-outline/60 pb-5">
        <div>
          <h1 className="font-display text-[32px] leading-10">Empresas</h1>
          <p className="mt-1 text-on-surface-variant">Entra a una empresa para personalizar su programa.</p>
        </div>
        <button type="button" data-new-company onClick={() => setCreating(true)} className={`${primary} flex items-center gap-2`}>
          <Icon name="add_business" />Nueva empresa
        </button>
      </div>
      {error && <p role="alert" className="mt-4 rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
      {!tenants && !error && <p className="mt-6 text-on-surface-variant">Cargando…</p>}
      <ul className="mt-5 space-y-3">
        {tenants?.map((t) => (
          <li key={t.id} className="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-card border border-outline bg-surface p-4 shadow-card">
            <div className="min-w-48 flex-1">
              <p className="text-card">{t.name}</p>
              <p className="text-on-surface-variant">{t.modules.filter((m) => m !== "CORE").map((m) => MODULE_LABEL[m]).join(" · ") || "Solo el núcleo"}</p>
            </div>
            <dl className="flex flex-wrap gap-x-5 gap-y-1">
              {LIMITS.map((l) => (
                <div key={l.key}>
                  <dt className="text-label font-normal text-on-surface-variant">{l.label}</dt>
                  <dd className="font-semibold tabular-nums">{used(t, l)} de {t[l.key] ?? "∞"}</dd>
                </div>
              ))}
            </dl>
            <Link href={`/plataforma/empresas/${t.id}`} aria-label={`Configurar ${t.name}`} className={`${ghost} flex items-center gap-2`}>
              <Icon name="settings" />Configurar
            </Link>
          </li>
        ))}
        {tenants?.length === 0 && <li className="text-on-surface-variant">Aún no hay empresas.</li>}
      </ul>
      {creating && <NewCompany others={tenants ?? []} onClose={() => setCreating(false)} />}
    </>
  );
}

type Start = { template: string } | { from_tenant_id: string } | null;

function NewCompany({ others, onClose }: { others: TenantAdmin[]; onClose: () => void }) {
  const router = useRouter();
  const ref = useRef<HTMLDialogElement>(null);
  const [templates, setTemplates] = useState<CompanyTemplate[]>([]);
  const [start, setStart] = useState<Start>(null);
  const [name, setName] = useState("");
  const [admin, setAdmin] = useState({ full_name: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    ref.current?.showModal();
    companyConfig.templates().then(setTemplates).catch((e) => setError(e.message));
  }, []);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    if (!start) return setError("Elige el tipo de negocio o copia otra empresa.");
    if ("from_tenant_id" in start && !start.from_tenant_id) return setError("Elige la empresa que quieres copiar.");
    setBusy(true);
    setError("");
    try {
      const template = "template" in start ? start.template : undefined;
      const t = await api<TenantAdmin>("/platform/tenants", { method: "POST", body: JSON.stringify({ name: name.trim(), template, admin }) });
      if ("from_tenant_id" in start) {
        // La empresa ya existe: si la copia falla no se pierde, se abre y ahí se dice qué pasó
        await companyConfig.apply(t.id, start).catch((err: Error) =>
          sessionStorage.setItem(`aviso-empresa-${t.id}`,
            `La empresa se creó, pero no se pudo copiar de la otra: ${err.message} Inténtalo desde «Datos de la empresa».`));
      }
      router.push(`/plataforma/empresas/${t.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo crear");
      setBusy(false);
    }
  }

  const option = (on: boolean) => `flex cursor-pointer gap-3 rounded-card border p-3 ${on ? "border-gold bg-gold/5 ring-1 ring-gold" : "border-outline"}`;

  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="new-company" className="w-[calc(100%-2rem)] max-w-2xl rounded-card border border-outline bg-surface p-0 shadow-card backdrop:bg-black/50">
      <form onSubmit={create} className="space-y-5 p-4 sm:p-6">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id="new-company" className="font-display text-2xl">Nueva empresa</h2>
            <p className="text-on-surface-variant">Nace ya llena según su giro. Después solo corriges lo distinto.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Cerrar" className="rounded-control p-2 hover:bg-surface-low"><Icon name="close" /></button>
        </div>
        <Field label="Nombre de la empresa" required maxLength={200} value={name} onChange={setName} data-field="name" />
        <fieldset>
          <legend className="text-label text-on-surface-variant">Tipo de negocio (punto de partida)</legend>
          <div className="mt-1 grid gap-2 sm:grid-cols-2">
            {templates.map((t) => (
              <label key={t.key} data-template={t.key} className={option(!!start && "template" in start && start.template === t.key)}>
                <input type="radio" name="start" checked={!!start && "template" in start && start.template === t.key} onChange={() => setStart({ template: t.key })} className="mt-1 accent-gold" />
                <span>
                  <span className="flex items-center gap-1 font-semibold"><Icon name={t.icon} className="text-lg" />{t.name}</span>
                  <span className="block text-label font-normal text-on-surface-variant">{t.description}</span>
                </span>
              </label>
            ))}
            {others.length > 0 && (
              <label className={`${option(!!start && "from_tenant_id" in start)} sm:col-span-2`}>
                <input type="radio" name="start" checked={!!start && "from_tenant_id" in start} onChange={() => setStart({ from_tenant_id: "" })} className="mt-1 accent-gold" />
                <span>
                  <span className="flex items-center gap-1 font-semibold"><Icon name="content_copy" className="text-lg" />Copiar cómo trabaja otra empresa</span>
                  <span className="block text-label font-normal text-on-surface-variant">No copia marca, contacto ni precios.</span>
                </span>
              </label>
            )}
          </div>
          {start && "from_tenant_id" in start && (
            <label className="mt-2 block space-y-1">
              <span className="text-label text-on-surface-variant">Empresa a copiar</span>
              <select value={start.from_tenant_id} onChange={(e) => setStart({ from_tenant_id: e.target.value })} className={inputCls}>
                <option value="">Elige una</option>
                {others.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
              </select>
            </label>
          )}
        </fieldset>
        <fieldset>
          <legend className="font-semibold">Quién la administra</legend>
          <div className="mt-2 grid gap-3 sm:grid-cols-2">
            <Field label="Nombre completo" required value={admin.full_name} onChange={(v) => setAdmin({ ...admin, full_name: v })} data-field="full_name" autoComplete="off" />
            <Field label="Correo para entrar" required type="email" value={admin.email} onChange={(v) => setAdmin({ ...admin, email: v })} data-field="email" autoComplete="off" />
            <Field label="Contraseña inicial (8 o más)" required minLength={8} type="password" value={admin.password} onChange={(v) => setAdmin({ ...admin, password: v })}
              data-field="password" autoComplete="new-password" />
          </div>
        </fieldset>
        {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
        <div className="flex justify-end gap-3">
          <button type="button" onClick={onClose} className={ghost}>Cancelar</button>
          <button disabled={busy} data-create className={primary}>{busy ? "Creando…" : "Crear y configurar"}</button>
        </div>
      </form>
    </dialog>
  );
}
