"use client";

// Secciones de datos de la empresa: datos, marca, módulos, CRM y WhatsApp.
import Link from "next/link";
import { useEffect, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { MODULE_LABEL, PROVIDER_LABEL, STAGES, api, type AiProvider, type Module, type TenantAdmin } from "@/lib/api";
import { LIMITS, isColor, type Draft } from "./draft";
import type { Palette } from "@/lib/brand";
import { FACTORY_STAGE } from "@/lib/company-labels";
import { Card, Field, Icon, card, ghost, type Set } from "./fields";

type Props = { draft: Draft; set: Set };

const ZONES: string[] = Intl.supportedValuesOf("timeZone").filter((z) => z.startsWith("America/"));

export function CompanySection({ draft, set }: Props) {
  const c = draft.company;
  const up = (k: keyof Draft["company"]) => (v: string) => set("company", { ...c, [k]: v });
  return (
    <div className={`${card} grid gap-4 sm:grid-cols-2`}>
      <Field label="Nombre de la empresa" setting="company.name" value={c.name} onChange={up("name")} span="sm:col-span-2" />
      <Field label="Teléfono de contacto" setting="company.contact_phone" type="tel" value={c.contact_phone} onChange={up("contact_phone")} />
      <Field label="Correo de contacto" setting="company.contact_email" type="email" value={c.contact_email} onChange={up("contact_email")} />
      <Field label="Sitio web" setting="company.website" value={c.website} onChange={up("website")} hint="Se ve en la propuesta que recibe el cliente." />
      <label className="block space-y-1">
        <span className="text-label text-on-surface-variant">Zona horaria</span>
        <select data-setting="company.timezone" value={c.timezone} onChange={(e) => up("timezone")(e.target.value)} className={inputCls}>
          {[...new globalThis.Set([c.timezone, ...ZONES])].map((z) => <option key={z} value={z}>{z.replace("America/", "").replaceAll("_", " ")}</option>)}
        </select>
      </label>
    </div>
  );
}

function ColorField({ label, hint, setting, value, onChange }: { label: string; hint: string; setting: string; value: string; onChange: (v: string) => void }) {
  return (
    <div className="flex items-start gap-2">
      <input type="color" aria-label={`Elegir ${label.toLowerCase()}`} value={isColor(value) ? value : "#000000"} onChange={(e) => onChange(e.target.value.toUpperCase())}
        className="mt-5 h-10 w-12 shrink-0 cursor-pointer rounded-control border border-outline bg-surface p-1" />
      <Field label={label} hint={hint} setting={setting} value={value} maxLength={7} span="flex-1" className="font-mono uppercase"
        onChange={(v) => onChange(v && !v.startsWith("#") ? `#${v}` : v)} aria-invalid={!isColor(value)} />
    </div>
  );
}

export function BrandSection({ draft, set, used, logoUrl, busy, onLogo, onRemoveLogo }: Props & {
  used: Palette | null; logoUrl: string | null; busy: boolean; onLogo: (f: File) => void; onRemoveLogo: () => void;
}) {
  const b = draft.brand;
  const up = (k: keyof Draft["brand"]) => (v: string) => set("brand", { ...b, [k]: v });
  const adjusted = !!used && ((isColor(b.primary_color) && used.primary !== b.primary_color.toUpperCase()) || (isColor(b.dark_color) && used.dark !== b.dark_color.toUpperCase()));
  return (
    <div className="space-y-4">
      <Card title="Logo" note="PNG, JPG o WebP, hasta 3 MB. Se guarda al elegirlo.">
        <div className="flex flex-wrap items-center gap-4">
          <div className="grid h-20 w-44 place-items-center rounded-control border border-dashed border-outline bg-surface-low p-2">
            {logoUrl ? <img src={logoUrl} alt="Logo actual" className="max-h-16 max-w-full" /> : <span className="text-on-surface-variant">Sin logo</span>}
          </div>
          <div className="space-y-2">
            <label className={`${ghost} relative flex cursor-pointer items-center gap-2 focus-within:ring-2 focus-within:ring-gold`}>
              <Icon name="upload" />{busy ? "Subiendo…" : logoUrl ? "Cambiar logo" : "Elegir imagen"}
              <input type="file" data-setting="brand.logo" aria-label="Subir logo" accept="image/png,image/jpeg,image/webp" disabled={busy} className="absolute inset-0 cursor-pointer opacity-0"
                onChange={(e) => { const f = e.target.files?.[0]; if (f) onLogo(f); e.target.value = ""; }} />
            </label>
            {logoUrl && <button type="button" disabled={busy} onClick={onRemoveLogo} className="font-semibold text-error hover:underline">Quitar logo</button>}
          </div>
        </div>
      </Card>
      <div className={`${card} grid gap-4 sm:grid-cols-2`}>
        <Field label="Nombre comercial" setting="brand.brand_name" maxLength={60} value={b.brand_name} onChange={up("brand_name")} />
        <Field label="Frase bajo el nombre" setting="brand.tagline" maxLength={60} value={b.tagline} onChange={up("tagline")} />
        <ColorField label="Color principal" hint="Botones y detalles." setting="brand.primary_color" value={b.primary_color} onChange={up("primary_color")} />
        <ColorField label="Color del menú" hint="Fondo oscuro del menú." setting="brand.dark_color" value={b.dark_color} onChange={up("dark_color")} />
        {adjusted && (
          <p className="flex items-center gap-2 rounded-control bg-surface-low px-3 py-2 text-on-surface-variant sm:col-span-2">
            <Icon name="contrast" />Oscurecimos un poco el color para que el texto se lea bien. La vista previa muestra el que se usará.
          </p>
        )}
        <label className="block space-y-1 sm:col-span-2">
          <span className="text-label text-on-surface-variant">Mensaje en la propuesta</span>
          <textarea data-setting="brand.proposal_note" rows={3} maxLength={600} value={b.proposal_note} onChange={(e) => up("proposal_note")(e.target.value)}
            className={`${inputCls} h-auto py-2`} />
        </label>
      </div>
    </div>
  );
}

export function PlanSection({ draft, set, tenant }: Props & { tenant: TenantAdmin }) {
  const [catalog, setCatalog] = useState<{ sellable: Module[]; in_development: Module[] }>({ sellable: [], in_development: [] });
  const [provider, setProvider] = useState(tenant.ai_provider_override ?? "");
  const [saved, setSaved] = useState("");
  useEffect(() => { api<typeof catalog>("/platform/modules").then(setCatalog).catch(() => {}); }, []);
  const p = draft.plan;
  async function saveProvider(value: string) {
    setProvider(value as AiProvider);
    try {
      await api(`/platform/tenants/${tenant.id}`, { method: "PATCH", body: JSON.stringify({ ai_provider_override: value || null }) });
      setSaved("Guardado");
    } catch (e) {
      setSaved(e instanceof Error ? e.message : "No se pudo guardar");
    }
  }
  return (
    <div className="space-y-4">
      <Card title="Módulos contratados" note="El CRM, el cotizador y el catálogo siempre vienen incluidos." setting="plan.modules">
        <div className="grid gap-2 sm:grid-cols-2">
          {catalog.sellable.map((m) => {
            const on = p.modules.includes(m);
            return (
              <label key={m} className={`flex cursor-pointer items-center gap-3 rounded-control border p-3 ${on ? "border-gold bg-gold/5" : "border-outline"}`}>
                <input type="checkbox" className="h-5 w-5 accent-gold" checked={on}
                  onChange={() => set("plan", { ...p, modules: on ? p.modules.filter((x) => x !== m) : [...p.modules, m] })} />
                <span className="font-semibold">{MODULE_LABEL[m]}</span>
                {catalog.in_development.includes(m) && <span className="ml-auto text-label font-normal text-on-surface-variant">en desarrollo</span>}
              </label>
            );
          })}
        </div>
      </Card>
      <Card title="Límites del plan">
        <div className="grid gap-4 sm:grid-cols-2">
          {LIMITS.map((l) => (
            <Field key={l.key} label={l.label} setting={`plan.${l.key}`} type="number" min={l.key === "max_users" ? 1 : 0} placeholder="Sin límite"
              value={p[l.key]} onChange={(v) => set("plan", { ...p, [l.key]: v })}
              hint={l.usage ? `Usados este mes: ${tenant.usage_month[l.usage] ?? 0}` : `Hoy tiene ${l.key === "max_users" ? tenant.users : tenant.locations}`} />
          ))}
        </div>
      </Card>
      <details className={card}>
        <summary className="cursor-pointer font-semibold">Avanzado: dónde se generan las imágenes con IA</summary>
        <label className="mt-3 block space-y-1">
          <span className="text-label text-on-surface-variant">Procesamiento para esta empresa (se guarda al elegirlo)</span>
          <select value={provider} onChange={(e) => saveProvider(e.target.value)} className={inputCls}>
            <option value="">Usar el general</option>
            {(Object.keys(PROVIDER_LABEL) as AiProvider[]).map((x) => <option key={x} value={x}>Forzar: {PROVIDER_LABEL[x]}</option>)}
          </select>
        </label>
        <p role="status" className="mt-1 text-label text-on-surface-variant">{saved}</p>
      </details>
    </div>
  );
}

export function CrmSection({ draft, set }: Props) {
  const crm = draft.crm;
  const type = (code: string, change: Partial<Draft["crm"]["event_types"][number]>) =>
    set("crm", { ...crm, event_types: crm.event_types.map((e) => (e.code === code ? { ...e, ...change } : e)) });
  return (
    <div className="space-y-4">
      <Card title="Tipos de evento" note="Desmarca los que no hace. Cambia el nombre a como lo dicen ellos." setting="crm.event_types">
        <ul className="space-y-2">
          {crm.event_types.map((e) => (
            <li key={e.code} className="flex items-center gap-3">
              <label className="flex w-28 shrink-0 items-center gap-2">
                <input type="checkbox" className="h-5 w-5 accent-gold" aria-label={`Ofrece ${e.label}`} checked={e.active} disabled={e.code === "OTRO"}
                  onChange={(ev) => type(e.code, { active: ev.target.checked })} />
                {e.active ? "Ofrece" : "No ofrece"}
              </label>
              <input aria-label={`Nombre del tipo ${e.code}`} data-code={e.code} value={e.label} maxLength={40} onChange={(ev) => type(e.code, { label: ev.target.value })}
                className={`${inputCls} ${e.active ? "" : "text-on-surface-variant line-through"}`} />
            </li>
          ))}
        </ul>
      </Card>
      <Card title="Etapas de venta" note="Las columnas del tablero, en orden." setting="crm.stage_labels">
        <ol className="grid gap-3 sm:grid-cols-2">
          {STAGES.map((s, i) => (
            <li key={s.id}>
              <Field label={`Etapa ${i + 1} · normalmente "${FACTORY_STAGE[s.id]}"`} data-code={s.id} maxLength={40} value={crm.stage_labels[s.id]}
                onChange={(v) => set("crm", { ...crm, stage_labels: { ...crm.stage_labels, [s.id]: v } })} />
            </li>
          ))}
        </ol>
      </Card>
    </div>
  );
}

type Channel = { id: string; provider: "SIMULATOR" | "META_CLOUD"; credentials_hint: string | null; enabled: boolean };

export function WhatsappSection({ tenantId, contracted }: { tenantId: string; contracted: boolean }) {
  const [channels, setChannels] = useState<Channel[] | null>(null);
  useEffect(() => { api<Channel[]>(`/platform/tenants/${tenantId}/whatsapp`).then(setChannels).catch(() => setChannels([])); }, [tenantId]);
  const on = channels?.find((c) => c.enabled);
  return (
    <Card title="Estado del número" setting="whatsapp">
      <p className={`flex items-center gap-2 rounded-control px-3 py-2 font-semibold ${on ? "bg-success-bg text-success" : "bg-gold-soft/40 text-gold-ink"}`}>
        <Icon name={on ? "check_circle" : "pending"} />
        {!channels ? "Revisando…" : on ? `Conectado (${on.provider === "SIMULATOR" ? "simulador" : on.credentials_hint})` : "Sin número conectado"}
      </p>
      {!contracted && <p className="mt-2 text-on-surface-variant">Esta empresa no tiene contratado ningún módulo de WhatsApp.</p>}
      <p className="mt-3 text-on-surface-variant">Las credenciales de Meta se capturan y se prueban en la pantalla de WhatsApp.</p>
      <Link href={`/plataforma/whatsapp?empresa=${tenantId}`} className={`${ghost} mt-3 inline-flex items-center gap-2`}>Abrir WhatsApp<Icon name="arrow_forward" /></Link>
    </Card>
  );
}
