"use client";

// Centro de configuración de una empresa: secciones a la izquierda, formulario al centro y vista previa en vivo.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { use, useCallback, useEffect, useRef, useState } from "react";
import { useConfirm } from "@/components/ConfirmDialog";
import { SECTIONS, isDirty, problems, search, toDraft, toPatch, type Draft, type PreviewKind, type SectionId } from "@/components/company/draft";
import { Icon, ghost, primary, type Set } from "@/components/company/fields";
import { CatalogSection, LocationsSection, UsersSection } from "@/components/company/offer";
import { Preview } from "@/components/company/preview";
import { RulesSection } from "@/components/company/rules";
import { BrandSection, CompanySection, CrmSection, PlanSection, WhatsappSection } from "@/components/company/sections";
import { inputCls } from "@/components/LeadForm";
import { api, type TenantAdmin } from "@/lib/api";
import { companyConfig, type CompanyConfig } from "@/lib/company-config";

export default function CompanyPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const [config, setConfig] = useState<CompanyConfig | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [base, setBase] = useState<Draft | null>(null);
  const [section, setSection] = useState<SectionId>("empresa");
  const [kind, setKind] = useState<PreviewKind>("propuesta");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [showPreview, setShowPreview] = useState(false);
  const [jump, setJump] = useState<{ setting: string } | null>(null);
  const [confirm, confirmDialog] = useConfirm();
  const main = useRef<HTMLDivElement>(null);

  const adopt = useCallback((c: CompanyConfig) => {
    setConfig(c);
    setDraft(toDraft(c));
    setBase(toDraft(c));
  }, []);
  const go = useCallback((next: SectionId) => {
    setSection(next);
    setKind(SECTIONS.find((s) => s.id === next)!.preview);
    window.history.replaceState(null, "", `?seccion=${next}`);
    window.scrollTo(0, 0);
  }, []);
  useEffect(() => {
    companyConfig.read(id).then(adopt).catch((e) => setError(e.message));
    const wanted = SECTIONS.find((s) => s.id === new URLSearchParams(window.location.search).get("seccion"));
    if (wanted) go(wanted.id);
  }, [id, adopt, go]);

  // El buscador y los avisos llevan al campo: se abre su sección y luego se enfoca y resalta
  useEffect(() => {
    if (!jump) return;
    const el = main.current?.querySelector<HTMLElement>(`[data-setting="${jump.setting}"]`);
    if (!el) return;
    el.scrollIntoView({ block: "center" });
    (el.matches("input,select,textarea") ? el : el.querySelector<HTMLElement>("input,select,textarea,a"))?.focus({ preventScroll: true });
    const mark = ["!ring-4", "!ring-gold/60"];
    el.classList.add(...mark);
    const t = setTimeout(() => el.classList.remove(...mark), 2500);
    return () => { clearTimeout(t); el.classList.remove(...mark); };
  }, [jump]);

  // En el teléfono las secciones son una tira: la actual se mantiene a la vista
  useEffect(() => {
    const tab = document.querySelector<HTMLElement>(`[data-section="${section}"]`);
    const strip = tab?.closest("ul");
    if (tab && strip) strip.scrollLeft += tab.getBoundingClientRect().left - strip.getBoundingClientRect().left - 16;
  }, [section, config]);

  const patch = draft && base ? toPatch(draft, base) : {};
  const dirty = Object.keys(patch).length > 0;

  // Salir con cambios sin guardar siempre pregunta
  useEffect(() => {
    if (!dirty) return;
    const unload = (e: BeforeUnloadEvent) => e.preventDefault();
    const click = async (e: MouseEvent) => {
      const a = (e.target as HTMLElement).closest("a[href]");
      if (!a) return;
      e.preventDefault();
      e.stopPropagation();
      if (await confirm({ title: "Hay cambios sin guardar", message: "Si sales ahora se pierden.", confirmLabel: "Salir sin guardar" })) router.push(a.getAttribute("href")!);
    };
    window.addEventListener("beforeunload", unload);
    document.addEventListener("click", click, true);
    return () => { window.removeEventListener("beforeunload", unload); document.removeEventListener("click", click, true); };
  }, [dirty, confirm, router]);

  const set: Set = useCallback((part, value) => {
    setNotice("");
    setError("");
    setDraft((d) => d && { ...d, [part]: typeof value === "function" ? (value as (now: unknown) => unknown)(d[part]) : value });
  }, []);

  if (!config || !draft || !base) return <p role={error ? "alert" : undefined} className="text-on-surface-variant">{error || "Cargando la empresa…"}</p>;

  const found = problems(draft);
  const whatsappContracted = draft.plan.modules.some((m) => m.startsWith("WHATSAPP"));
  const state = (s: (typeof SECTIONS)[number]) => {
    const check = config.checklist.find((c) => c.section === s.check);
    if (isDirty(s, draft, base)) return { icon: "edit", cls: "text-gold", text: "Sin guardar" };
    if (!check) return { icon: "remove", cls: "text-on-surface-variant", text: "No contratado" };
    return check.done ? { icon: "check_circle", cls: "text-success", text: check.detail || "Listo" } : { icon: "error", cls: "text-error", text: check.detail };
  };
  const done = config.checklist.filter((c) => c.done).length;
  const current = SECTIONS.find((s) => s.id === section)!;
  const next = SECTIONS[SECTIONS.indexOf(current) + 1];

  function show(target: SectionId, setting: string) {
    go(target);
    setJump({ setting });
  }

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo guardar");
    } finally {
      setBusy(false);
    }
  }
  const save = () => {
    if (found.length) return show(found[0].section, found[0].setting);
    return run(async () => {
      adopt(await companyConfig.save(id, patch));
      setNotice("Cambios guardados");
    });
  };
  // El logo se guarda aparte: no debe borrar lo que aún no se guarda en las demás secciones
  const logo = (send: () => Promise<CompanyConfig>) =>
    run(async () => {
      const c = await send();
      setConfig(c);
    });
  const reviewRules = () => run(async () => { adopt(await companyConfig.save(id, { rules: base.rules })); setNotice("Reglas marcadas como revisadas"); });

  return (
    <div className="pb-24">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3 border-b border-outline/60 pb-4">
        <div className="min-w-0 flex-1">
          <Link href="/plataforma" className="inline-flex items-center gap-1 text-on-surface-variant hover:text-on-surface"><Icon name="arrow_back" className="text-base" />Todas las empresas</Link>
          <h1 className="truncate font-display text-[28px] leading-9">{config.company.name}</h1>
        </div>
        <Search onPick={show} />
      </div>

      <div className="mt-5 grid grid-cols-[minmax(0,1fr)] items-start gap-6 md:grid-cols-[250px_minmax(0,1fr)] xl:grid-cols-[250px_minmax(0,1fr)_390px]">
        <nav aria-label="Secciones" className="md:sticky md:top-4">
          <div className="mb-2 hidden md:block">
            <p className="font-semibold">{done} de {config.checklist.length} listos</p>
            <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-surface-high" aria-hidden><div className="h-full bg-success" style={{ width: `${(done / config.checklist.length) * 100}%` }} /></div>
          </div>
          <ul className="flex gap-1 overflow-x-auto pb-1 md:block md:space-y-0.5">
            {SECTIONS.map((s, i) => {
              const st = state(s);
              return (
                <li key={s.id} className="shrink-0">
                  {s.group !== SECTIONS[i - 1]?.group && <p className="hidden px-2 pb-0.5 pt-2 text-label uppercase tracking-wider text-on-surface-variant md:block">{s.group}</p>}
                  <button type="button" data-section={s.id} aria-current={s.id === section ? "page" : undefined} onClick={() => go(s.id)} title={st.text}
                    className={`flex h-9 w-full items-center gap-2 whitespace-nowrap rounded-control px-2 text-left font-medium ${s.id === section ? "bg-navy text-white" : "border border-outline bg-surface hover:bg-surface-low md:border-0 md:bg-transparent"}`}>
                    <Icon name={s.icon} className="text-lg" />
                    <span className="flex-1 truncate">{s.label}</span>
                    <span className={`material-symbols-outlined text-lg ${s.id === section ? "text-white" : st.cls}`} role="img" aria-label={st.text}>{st.icon}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>

        <div ref={main} className="min-w-0 space-y-4">
          <div>
            <h2 className="font-display text-2xl">{current.label}</h2>
            <p className="text-on-surface-variant">{current.intro}</p>
            {state(current).icon === "error" && <p className="mt-2 flex items-center gap-2 rounded-control bg-gold-soft/40 px-3 py-2 text-gold-ink"><Icon name="pending" />{state(current).text}</p>}
          </div>
          {section === "empresa" && (
            <>
              <CompanySection draft={draft} set={set} />
              <CopyFrom id={id} disabled={dirty || busy} confirm={confirm} onDone={(c) => { adopt(c); setNotice("Listo: se copió la forma de trabajar"); }} onError={setError} />
            </>
          )}
          {section === "marca" && (
            <BrandSection draft={draft} set={set} logoUrl={config.brand.logo_url} busy={busy}
              onLogo={(f) => logo(() => companyConfig.uploadLogo(id, f))} onRemoveLogo={() => logo(() => companyConfig.removeLogo(id))} />
          )}
          {section === "plan" && <PlanSection draft={draft} set={set} tenant={config.tenant} />}
          {section === "crm" && <CrmSection draft={draft} set={set} />}
          {current.rules && (
            <>
              <RulesSection section={section} draft={draft} set={set} />
              {!config.checklist.find((c) => c.section === "rules")?.done && !dirty && (
                <button type="button" onClick={reviewRules} disabled={busy} className={ghost}>Las reglas están bien así: marcarlas como revisadas</button>
              )}
            </>
          )}
          {section === "recintos" && <LocationsSection draft={draft} set={set} />}
          {section === "catalogo" && <CatalogSection draft={draft} set={set} />}
          {section === "usuarios" && <UsersSection draft={draft} set={set} />}
          {section === "whatsapp" && <WhatsappSection tenantId={id} contracted={whatsappContracted} />}
          {next && (
            <button type="button" data-next onClick={() => go(next.id)} className="flex items-center gap-1 font-semibold text-gold hover:underline">
              Siguiente: {next.label}<Icon name="arrow_forward" />
            </button>
          )}
        </div>

        <div className={showPreview ? "fixed inset-x-2 bottom-20 top-2 z-30 xl:sticky xl:inset-auto xl:top-4 xl:h-[calc(100vh-7rem)]" : "hidden xl:sticky xl:top-4 xl:block xl:h-[calc(100vh-7rem)]"}>
          <Preview draft={draft} logoUrl={config.brand.logo_url} section={section} kind={kind} onKind={setKind} />
        </div>
      </div>

      <div className="fixed inset-x-0 bottom-0 z-40 border-t border-outline bg-surface shadow-card">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-3 px-4 py-3 sm:px-8">
          <button type="button" onClick={() => setShowPreview(!showPreview)} className={`${ghost} flex items-center gap-2 xl:hidden`}>
            <Icon name={showPreview ? "close" : "visibility"} />{showPreview ? "Cerrar" : "Vista previa"}
          </button>
          <div className="order-first w-full sm:order-none sm:w-auto sm:min-w-0 sm:flex-1" aria-live="polite">
            {error ? <p role="alert" className="font-semibold text-error">{error}</p>
              : dirty && found.length ? <button type="button" onClick={() => show(found[0].section, found[0].setting)} className="text-left font-semibold text-error underline">{found[0].message}</button>
              : dirty ? <p className="font-semibold">Sin guardar: {SECTIONS.filter((s) => isDirty(s, draft, base)).map((s) => s.label).join(", ")}</p>
              : <p className="text-on-surface-variant">{notice || "Todo está guardado"}</p>}
          </div>
          {dirty && <button type="button" onClick={async () => { if (await confirm({ title: "Descartar cambios", message: "Se vuelve a lo último guardado.", confirmLabel: "Descartar" })) setDraft(base); }} className={ghost}>Descartar</button>}
          <button type="button" data-save onClick={save} disabled={!dirty || busy} className={`${primary} ml-auto`}>{busy ? "Guardando…" : "Guardar cambios"}</button>
        </div>
      </div>
      {confirmDialog}
    </div>
  );
}

function Search({ onPick }: { onPick: (section: SectionId, setting: string) => void }) {
  const [q, setQ] = useState("");
  const [at, setAt] = useState(0);
  const results = search(q);
  const pick = (i: number) => {
    const r = results[i];
    if (!r) return;
    setQ("");
    onPick(r[1], r[0]);
  };
  return (
    <div className="relative w-full sm:w-96">
      <Icon name="search" className="absolute left-3 top-2.5 text-lg text-on-surface-variant" />
      <input role="combobox" aria-label="Buscar un ajuste" aria-expanded={results.length > 0} aria-controls="search-results" aria-autocomplete="list"
        placeholder="Buscar un ajuste: anticipo, logo, IVA…" value={q} className={`${inputCls} pl-10`}
        onChange={(e) => { setQ(e.target.value); setAt(0); }}
        onKeyDown={(e) => {
          if (e.key === "Enter") pick(at);
          if (e.key === "Escape") setQ("");
          if (e.key === "ArrowDown") { e.preventDefault(); setAt(Math.min(at + 1, results.length - 1)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setAt(Math.max(at - 1, 0)); }
        }} />
      {q && (
        <ul id="search-results" role="listbox" className="absolute inset-x-0 top-11 z-50 overflow-hidden rounded-card border border-outline bg-surface shadow-card">
          {results.map((r, i) => (
            <li key={r[0]} role="option" aria-selected={i === at}>
              <button type="button" onClick={() => pick(i)} className={`flex w-full justify-between gap-3 px-3 py-2 text-left ${i === at ? "bg-surface-low" : ""} hover:bg-surface-low`}>
                <span className="font-semibold">{r[2]}</span>
                <span className="text-on-surface-variant">{SECTIONS.find((s) => s.id === r[1])!.label}</span>
              </button>
            </li>
          ))}
          {results.length === 0 && <li className="px-3 py-2 text-on-surface-variant">No encontramos ese ajuste.</li>}
        </ul>
      )}
    </div>
  );
}

function CopyFrom({ id, disabled, confirm, onDone, onError }: {
  id: string; disabled: boolean; confirm: ReturnType<typeof useConfirm>[0]; onDone: (c: CompanyConfig) => void; onError: (m: string) => void;
}) {
  const [others, setOthers] = useState<TenantAdmin[]>([]);
  const [from, setFrom] = useState("");
  useEffect(() => { api<TenantAdmin[]>("/platform/tenants").then((all) => setOthers(all.filter((t) => t.id !== id))).catch(() => {}); }, [id]);
  async function copy() {
    const name = others.find((t) => t.id === from)?.name;
    if (!(await confirm({ title: "Copiar de otra empresa", message: `Se copian módulos, reglas, etapas y conceptos del catálogo (sin precios) de ${name}. La marca y los precios no se tocan.`, confirmLabel: "Copiar" }))) return;
    companyConfig.apply(id, { from_tenant_id: from }).then(onDone).catch((e) => onError(e.message));
  }
  return (
    <details className="rounded-card border border-outline bg-surface p-5 shadow-card">
      <summary className="cursor-pointer font-semibold">¿Trabaja igual que otra empresa? Copia cómo lo hace</summary>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label className="min-w-56 flex-1 space-y-1">
          <span className="block text-label text-on-surface-variant">Empresa a copiar</span>
          <select value={from} onChange={(e) => setFrom(e.target.value)} className={inputCls}>
            <option value="">Elige una</option>
            {others.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </label>
        <button type="button" disabled={!from || disabled} onClick={copy} className={ghost}>Copiar</button>
      </div>
      {disabled && <p className="mt-2 text-label text-on-surface-variant">Guarda o descarta tus cambios antes de copiar.</p>}
    </details>
  );
}
