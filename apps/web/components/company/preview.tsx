"use client";

// Vista previa con el borrador (sin guardar). Es un dibujo a escala del portal, la propuesta en línea y el tablero.
import { useState } from "react";
import { STAGES, type CatalogCategory, type Module } from "@/lib/api";
import { cents, plural } from "@/lib/format";
import { isFactoryBrand, type Palette } from "@/lib/brand";
import type { Draft, PreviewKind, SectionId } from "./draft";
import { Icon } from "./fields";

type Props = { draft: Draft; logoUrl: string | null; section: SectionId; kind: PreviewKind };

const MENU: [string, string, Module?][] = [
  ["dashboard", "Dashboard"], ["contacts", "CRM de Leads"], ["calculate", "Cotizador"], ["auto_awesome", "Ambientación IA", "AMBIENTACION_IA"],
  ["chat", "WhatsApp", "WHATSAPP_COMERCIAL"], ["mail", "Invitados", "WHATSAPP_INVITADOS"], ["grid_view", "Croquis 2D", "CROQUIS_2D"], ["qr_code_2", "Check-in QR", "CHECKIN_QR"],
];

function Logo({ draft, logoUrl, c, dark }: { draft: Draft; logoUrl: string | null; c: Palette; dark?: boolean }) {
  const name = draft.brand.brand_name || draft.company.name;
  return (
    <div className={`min-w-0 ${dark && logoUrl ? "space-y-1" : "flex items-center gap-2"}`}>
      {logoUrl ? <img src={logoUrl} alt="" className="h-8 max-w-20 rounded bg-white object-contain p-0.5" /> : (
        <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full font-display text-base" style={{ background: dark ? c.soft : c.dark, color: dark ? c.dark : "#fff" }}>{[...name][0]}</span>
      )}
      <span className="min-w-0 leading-tight">
        <span className="block truncate font-display text-sm" style={{ color: dark ? "#fff" : undefined }}>{name}</span>
        {draft.brand.tagline && <span className="block truncate text-[10px]" style={{ color: dark ? c.soft : undefined }}>{draft.brand.tagline}</span>}
      </span>
    </div>
  );
}

function Portal({ draft, logoUrl, c, section }: Props & { c: Palette }) {
  const team = section === "usuarios";
  return (
    <div className="flex min-h-80 text-[11px]">
      <div className="w-36 shrink-0 space-y-1 p-2" style={{ background: c.dark }}>
        <div className="mb-2 pb-1"><Logo draft={draft} logoUrl={logoUrl} c={c} dark /></div>
        <div className="rounded py-1 text-center font-semibold" style={{ background: "#fff", color: c.dark }}>+ Nuevo Lead</div>
        {MENU.map(([icon, label, module], i) => {
          const locked = module && !draft.plan.modules.includes(module);
          return (
            <div key={label} className={`flex items-center gap-1.5 rounded px-1.5 py-1 ${locked ? "text-white/60" : "text-white/75"}`}
              style={i === 1 ? { background: "#ffffff26", color: "#fff" } : undefined}>
              <Icon name={icon} className="!text-sm" />{label}{locked && <Icon name="lock" className="ml-auto !text-xs" />}
            </div>
          );
        })}
      </div>
      <div className="min-w-0 flex-1 space-y-2 bg-background p-3">
        {team ? (
          <>
            <p className="font-display text-base">Quién puede entrar</p>
            {draft.users.map((u) => (
              <div key={u.key} className="flex items-center gap-2 rounded border border-outline bg-surface p-2">
                <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full font-bold" style={{ background: c.soft, color: c.ink }}>{[...(u.full_name || "?")][0]}</span>
                <span className="min-w-0"><span className="block truncate font-semibold">{u.full_name || "Usuario nuevo"}</span>
                  <span className="text-on-surface-variant">{u.role === "ADMIN" ? "Gerencia: todo, con reglas y precios" : "Ventas: CRM y cotizaciones"}</span></span>
              </div>
            ))}
          </>
        ) : (
          <>
            <p className="font-display text-base">Buenos días</p>
            <div className="grid grid-cols-2 gap-2">
              {["Leads activos", "Eventos del mes"].map((t, i) => (
                <div key={t} className="rounded border border-outline bg-surface p-2">
                  <p className="text-on-surface-variant">{t}</p>
                  <p className="font-display text-lg" style={{ color: c.primary }}>{i ? 4 : 18}</p>
                </div>
              ))}
            </div>
            <span className="inline-block rounded px-2 py-1 font-semibold" style={{ background: c.soft, color: c.ink }}>Apartado tentativo</span>
          </>
        )}
      </div>
    </div>
  );
}

function Crm({ draft, c }: { draft: Draft; c: Palette }) {
  const types = draft.crm.event_types.filter((e) => e.active);
  return (
    <div className="space-y-2 bg-background p-3 text-[11px]">
      <div className="flex flex-wrap gap-1">
        {types.map((t) => <span key={t.code} className="rounded-full px-2 py-0.5 font-semibold" style={{ background: c.soft, color: c.ink }}>{t.label}</span>)}
      </div>
      <div className="grid grid-cols-2 gap-2">
        {STAGES.map((s, i) => (
          <div key={s.id} className="rounded bg-surface-high/60 p-1.5">
            <p className="flex items-center gap-1 font-bold"><span className={`h-2 w-2 shrink-0 rounded-full ${s.dot}`} />{draft.crm.stage_labels[s.id]}</p>
            {i < 3 && types[i] && (
              <div className="mt-1 rounded border border-outline bg-surface p-1.5">
                <p className="font-semibold">{["Ana y Luis", "Familia Ríos", "Grupo Norte"][i]}</p>
                <p className="text-on-surface-variant">{types[i].label} · {[180, 120, 90][i]} inv.</p>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

const EXAMPLE: [CatalogCategory, string, number, boolean][] = [["RENTA_RECINTO", "Renta del recinto", 40000, false], ["BANQUETE", "Banquete", 800, true], ["BEBIDAS", "Barra libre", 350, true]];

function Proposal({ draft, logoUrl, c }: { draft: Draft; logoUrl: string | null; c: Palette }) {
  const [guests, setGuests] = useState(180);
  const [holiday, setHoliday] = useState(false);
  const r = draft.rules;
  const lines = EXAMPLE.map(([category, name, price, perPerson]) => {
    const item = draft.catalog.find((i) => i.category === category && !i.archived && i.available_in_quoter && Number(i.unit_price) > 0);
    const each = item?.charge_unit ? item.charge_unit === "POR_PERSONA" : perPerson;
    const unit = item ? Number(item.unit_price) : price;
    return { category, name: item?.item_name ?? name, total: unit * (each ? guests : 1), detail: each ? `${guests} × ${cents(unit)}` : "", example: !item };
  });
  const subtotal = lines.reduce((s, l) => s + l.total, 0);
  const tier = [...r.volume_discount_tiers].sort((a, b) => b.min_guests - a.min_guests).find((t) => guests >= t.min_guests);
  const discountable = lines.filter((l) => r.volume_discount_categories.includes(l.category)).reduce((s, l) => s + l.total, 0);
  const discount = tier ? (discountable * Number(tier.discount_percentage)) / 100 : 0;
  const surcharge = holiday ? (lines[0].total * Number(r.holiday_surcharge_percentage)) / 100 : 0;
  const net = subtotal - discount + surcharge;
  const tax = (net * Number(r.tax_percentage)) / 100;
  const total = Math.round((net + tax) * 100) / 100;
  const part = (percentage: string) => Math.round(total * Number(percentage)) / 100;
  const venue = draft.locations[0]?.name || "Recinto por definir";
  const row = (label: string, value: string, strong = false) => (
    <div className={`flex justify-between gap-2 ${strong ? "text-sm font-bold" : ""}`}><span>{label}</span><span className="whitespace-nowrap">{value}</span></div>
  );
  const box = "rounded border border-outline bg-surface p-2";
  return (
    <div className="text-[11px]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-outline bg-surface-low px-3 py-2">
        <label className="flex items-center gap-1">Ejemplo con
          <input type="number" min={1} value={guests} onChange={(e) => setGuests(Number(e.target.value))} className="w-16 rounded border border-outline px-1 py-0.5" />invitados
        </label>
        <label className="flex items-center gap-1"><input type="checkbox" checked={holiday} onChange={(e) => setHoliday(e.target.checked)} className="accent-gold" />En festivo</label>
      </div>
      <div data-theme="velada" className={`space-y-2 bg-background p-3 text-on-surface ${isFactoryBrand(c) ? "velada-champagne" : ""}`}>
        <div className="flex items-center justify-between gap-2"><Logo draft={draft} logoUrl={logoUrl} c={c} />
          <span className="shrink-0 text-on-surface-variant">Vigente {plural(r.quote_validity_days, "día", "días")}</span></div>
        <div className={box}>
          <p className="font-display text-base">Propuesta para Ana y Luis</p>
          <p className="text-on-surface-variant">{venue} · {guests} invitados</p>
          {draft.brand.proposal_note && <p className="mt-1 whitespace-pre-line border-l-2 pl-2 italic" style={{ borderColor: c.primary }}>{draft.brand.proposal_note}</p>}
        </div>
        <div className={`${box} space-y-1`}>
          {lines.map((l) => (
            <div key={l.category}>{row(l.name, cents(l.total))}<p className="text-on-surface-variant">{l.detail}{l.example ? " · precio de ejemplo" : ""}</p></div>
          ))}
          <div className="space-y-0.5 border-t border-outline pt-1">
            {tier && discount > 0 && row(`Descuento ${Number(tier.discount_percentage)} %`, `− ${cents(discount)}`)}
            {holiday && row(`Recargo festivo ${Number(r.holiday_surcharge_percentage)} %`, cents(surcharge))}
            {row(`IVA ${Number(r.tax_percentage)} %`, cents(tax))}
            {row("Total", cents(total), true)}
          </div>
        </div>
        <div className={`${box} space-y-1`}>
          <p className="font-bold">Pagos</p>
          {row(`Anticipo ${r.deposit_percentage} % · al aceptar`, cents(part(r.deposit_percentage)))}
          {row(`2.º pago ${r.second_payment_percentage} % · ${r.second_payment_days_before} días antes`, cents(part(r.second_payment_percentage)))}
          {row(`Liquidación ${r.final_payment_percentage} % · ${r.final_payment_days_before} días antes`, cents(total - part(r.deposit_percentage) - part(r.second_payment_percentage)))}
          <p className="text-on-surface-variant">Fecha apartada {r.tentative_hold_hours} h sin anticipo. Hasta {r.guest_tolerance_percentage} % de invitados extra sin costo; después {cents(r.extra_guest_price)} cada uno.</p>
        </div>
        <div className={box}>
          <p className="font-bold">Cancelación</p>
          {[...r.cancellation_policy_json].sort((a, b) => b.min_days_before - a.min_days_before).map((t, i) => (
            <div key={i}>{row(`Desde ${t.min_days_before} días antes`, `${Number(t.refund_percentage)} % de reembolso`)}</div>
          ))}
        </div>
        <div className="rounded py-2 text-center font-semibold" style={isFactoryBrand(c) ? { background: "rgb(var(--c-gold-fill))", color: "rgb(var(--c-on-gold))" } : { background: c.primary, color: "#fff" }}>Aceptar propuesta y apartar la fecha</div>
        <p className="text-center text-on-surface-variant">{[draft.company.contact_phone, draft.company.contact_email, draft.company.website].filter(Boolean).join(" · ")}</p>
      </div>
    </div>
  );
}

const TABS: [PreviewKind, string][] = [["portal", "Portal"], ["propuesta", "Propuesta"], ["crm", "CRM"]];

export function Preview(p: Props & { colors: Palette; onKind: (k: PreviewKind) => void }) {
  const c = p.colors;
  return (
    <section aria-label="Vista previa" className="flex max-h-full flex-col overflow-hidden rounded-card border border-outline bg-surface shadow-card">
      <div className="flex items-center justify-between gap-2 border-b border-outline px-3 py-2">
        <p className="flex items-center gap-1 font-semibold"><Icon name="visibility" className="text-lg" />Así se verá</p>
        <div role="group" aria-label="Qué ver" className="flex gap-1">
          {TABS.map(([id, label]) => (
            <button key={id} type="button" aria-pressed={p.kind === id} onClick={() => p.onKind(id)}
              className={`rounded-full px-2.5 py-1 text-label ${p.kind === id ? "bg-navy text-white" : "text-on-surface-variant hover:bg-surface-low"}`}>{label}</button>
          ))}
        </div>
      </div>
      <div data-theme="light" className="overflow-y-auto text-on-surface">
        {p.kind === "portal" ? <Portal {...p} c={c} /> : p.kind === "crm" ? <Crm draft={p.draft} c={c} /> : <Proposal draft={p.draft} logoUrl={p.logoUrl} c={c} />}
      </div>
    </section>
  );
}
