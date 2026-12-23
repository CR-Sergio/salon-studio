"use client";

// Centro de configuración de una empresa: secciones a la izquierda, formulario al centro y vista previa en vivo (DEC 23/12/2026).
import Link from "next/link";
import { use, useCallback, useEffect, useRef, useState } from "react";
import { useConfirm } from "@/components/ConfirmDialog";
import { SECTIONS, changes, errorTarget, errorText, problems, ruleName, search, toDraft, toPatch, type Draft, type PreviewKind, type SectionId, type Target } from "@/components/company/draft";
import { Icon, ghost, primary, type Set } from "@/components/company/fields";
import { CatalogSection, LocationsSection, UsersSection } from "@/components/company/offer";
import { Preview } from "@/components/company/preview";
import { RulesSection } from "@/components/company/rules";
import { BrandSection, CompanySection, CrmSection, PlanSection, WhatsappSection } from "@/components/company/sections";
import { usePalette } from "@/components/company/use-palette";
import { inputCls } from "@/components/LeadForm";
import { api, type TenantAdmin } from "@/lib/api";
import { companyConfig, type CompanyConfig, type ConfigPatch, type SectionKey } from "@/lib/company-config";
import { plural } from "@/lib/format";
import { mergeRules } from "@/lib/rules-merge";

// Lo que abre cada pendiente de «Falta para entregar»
const FIRST_SETTING: Record<SectionKey, string> = {
  company: "company.contact_phone", brand: "brand.logo", plan: "plan.modules", crm: "crm.event_types", rules: "rules.deposit_percentage",
  locations: "locations", catalog: "catalog", users: "users", whatsapp: "whatsapp",
};
/** La API da plan y CRM por listos desde que nace la empresa: aquí no se dice que alguien los revisó. */
const FROM_TEMPLATE: SectionKey[] = ["plan", "crm"];

export default function CompanyPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [config, setConfig] = useState<CompanyConfig | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [base, setBase] = useState<Draft | null>(null);
  const [section, setSection] = useState<SectionId>("empresa");
  const [kind, setKind] = useState<PreviewKind>("propuesta");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [warning, setWarning] = useState("");
  const [showChanges, setShowChanges] = useState(false);
  const leaving = useRef(false);
  const guarded = useRef(false);
  const [showPreview, setShowPreview] = useState(false);
  const [jump, setJump] = useState<{ setting: string } | null>(null);
  const jumped = useRef<object | null>(null);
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
    // «Nueva empresa» deja aquí el aviso cuando la empresa se creó pero no se pudo copiar de la otra
    const pending = sessionStorage.getItem(`aviso-empresa-${id}`);
    if (pending) setWarning(pending);
    sessionStorage.removeItem(`aviso-empresa-${id}`);
  }, [id, adopt, go]);

  // La barra de guardar es fija: al llevar un campo a la vista, que no quede debajo de ella
  useEffect(() => {
    document.documentElement.style.scrollPaddingBottom = "12rem";
    return () => { document.documentElement.style.scrollPaddingBottom = ""; };
  }, []);

  // El buscador y los avisos llevan al campo: se abre su sección y luego se enfoca y resalta
  useEffect(() => {
    if (!jump || busy || jumped.current === jump) return; // mientras guarda, el formulario no recibe el foco
    jumped.current = jump;
    const el = main.current?.querySelector<HTMLElement>(`[data-setting="${jump.setting}"]`);
    if (!el) return;
    const field = el.matches("input,select,textarea") ? el : el.querySelector<HTMLElement>("input,select,textarea,a");
    // una lista larga centrada deja su primer campo, el que recibe el foco, fuera de la vista
    (el.offsetHeight > window.innerHeight / 2 ? field ?? el : el).scrollIntoView({ block: "center" });
    field?.focus({ preventScroll: true });
    const mark = ["!ring-4", "!ring-gold/60"];
    el.classList.add(...mark);
    const t = setTimeout(() => el.classList.remove(...mark), 2500);
    return () => { clearTimeout(t); el.classList.remove(...mark); };
  }, [jump, busy]);

  // En el teléfono las secciones son una tira: la actual se mantiene a la vista
  useEffect(() => {
    const tab = document.querySelector<HTMLElement>(`[data-section="${section}"]`);
    const strip = tab?.closest("ul");
    if (tab && strip) strip.scrollLeft += tab.getBoundingClientRect().left - strip.getBoundingClientRect().left - 16;
  }, [section, config]);

  const pending = draft && base ? changes(draft, base) : [];
  const dirty = pending.length > 0;
  const { colors, current: colorsCurrent } = usePalette(draft?.brand.primary_color ?? "", draft?.brand.dark_color ?? "", config?.brand);

  // Salir con cambios sin guardar siempre pregunta: al cerrar la pestaña, con un enlace, con «Salir» y con «Atrás»
  useEffect(() => {
    if (!dirty) {
      // ya guardado: la entrada repetida del historial (ver abajo) se salta sola
      if (!guarded.current) return;
      const skip = () => { guarded.current = false; window.history.back(); };
      window.addEventListener("popstate", skip);
      return () => window.removeEventListener("popstate", skip);
    }
    const ask = () => confirm({ title: "Hay cambios sin guardar", message: "Si sales ahora se pierden.", confirmLabel: "Salir sin guardar" });
    const unload = (e: BeforeUnloadEvent) => { if (!leaving.current) e.preventDefault(); };
    const click = async (e: MouseEvent) => {
      const out = (e.target as HTMLElement).closest<HTMLElement>("a[href], [data-leave]");
      if (!out || leaving.current || e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault();
      e.stopPropagation();
      if (!(await ask())) return;
      leaving.current = true;
      out.click();
    };
    // «Atrás» no se puede cancelar: se deja una entrada repetida en el historial. Al volver a la anterior se repone de
    // inmediato (otro «Atrás» con la pregunta abierta tampoco sale) y, si aceptan, se retroceden las dos
    let asking = false;
    const back = async () => {
      if (leaving.current) return;
      window.history.pushState(window.history.state, "", window.location.href);
      if (asking) return;
      asking = true;
      const out = await ask();
      asking = false;
      if (!out) return;
      leaving.current = true;
      window.history.go(-2);
    };
    if (!guarded.current) {
      window.history.pushState(window.history.state, "", window.location.href);
      guarded.current = true;
    }
    window.addEventListener("beforeunload", unload);
    window.addEventListener("popstate", back);
    document.addEventListener("click", click, true);
    return () => {
      window.removeEventListener("beforeunload", unload);
      window.removeEventListener("popstate", back);
      document.removeEventListener("click", click, true);
    };
  }, [dirty, confirm]);

  const set: Set = useCallback((part, value) => {
    setNotice("");
    setError("");
    setDraft((d) => d && { ...d, [part]: typeof value === "function" ? (value as (now: unknown) => unknown)(d[part]) : value });
  }, []);

  if (!config || !draft || !base || !colors) return <p role={error ? "alert" : undefined} className="text-on-surface-variant">{error || "Cargando la empresa…"}</p>;

  const patch = toPatch(draft, base);
  const found = problems(draft, base);
  const whatsappContracted = draft.plan.modules.some((m) => m.startsWith("WHATSAPP"));
  const rulesDone = !!config.checklist.find((c) => c.section === "rules")?.done;
  const missing = config.checklist.filter((c) => !c.done);
  const isDirty = (s: SectionId) => pending.some((c) => c.section === s);
  const state = (s: (typeof SECTIONS)[number]) => {
    const check = config.checklist.find((c) => c.section === s.check);
    if (isDirty(s.id)) return { icon: "edit", cls: "text-gold", text: "Sin guardar" };
    if (!check) return { icon: "remove", cls: "text-on-surface-variant", text: "No contratado" };
    if (check.done && !check.reviewed && FROM_TEMPLATE.includes(s.check)) return { icon: "check", cls: "text-on-surface-variant", text: "Con los valores de la plantilla" };
    return check.done ? { icon: "check_circle", cls: "text-success", text: check.detail || "Listo" } : { icon: "error", cls: "text-error", text: check.detail };
  };
  const done = config.checklist.length - missing.length;
  const current = SECTIONS.find((s) => s.id === section)!;
  const next = SECTIONS[SECTIONS.indexOf(current) + 1];
  const ruleScreens = SECTIONS.filter((s) => s.rules).map((s) => s.label).join(", ");

  function show(target: SectionId, setting: string) {
    go(target);
    setJump({ setting });
  }
  const showTarget = (t: Target) => show(t.section, t.setting);

  async function run(fn: () => Promise<void>, sent: ConfigPatch = {}) {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      const at = errorTarget(e, sent);
      setError(errorText(e, at));
      if (at) showTarget(at);
    } finally {
      setBusy(false);
    }
  }
  const save = () => {
    if (found.length) return showTarget(found[0]);
    return run(async () => {
      if (patch.rules) {
        const now = toDraft(await companyConfig.read(id)).rules;
        const { rules, conflicts } = mergeRules(draft.rules, base.rules, now);
        if (conflicts.length) {
          setBase({ ...base, rules: now });
          setDraft({ ...draft, rules });
          showTarget({ section: SECTIONS.find((s) => s.rules?.includes(conflicts[0]))!.id, setting: `rules.${conflicts[0]}` });
          setError(`Otra persona cambió las reglas mientras tanto: ${conflicts.map(ruleName).join(", ")}. Ya ves lo que guardó; si quieres lo tuyo, vuelve a ponerlo.`);
          return;
        }
      }
      adopt(await companyConfig.save(id, patch));
      setShowChanges(false);
      setNotice("Cambios guardados");
    }, patch);
  };
  // El logo se guarda aparte: no debe borrar lo que aún no se guarda en las demás secciones
  const logo = (send: () => Promise<CompanyConfig>) =>
    run(async () => {
      const c = await send();
      setConfig(c);
    });
  // «Están bien así»: sin mandar ninguna regla, solo quedan revisadas (el salón pudo cambiarlas mientras tanto). Lo pendiente de otras secciones se queda
  const reviewRules = () =>
    run(async () => {
      const c = await companyConfig.save(id, { rules: {} });
      const saved = toDraft(c);
      setConfig(c);
      setBase({ ...base, rules: saved.rules });
      setDraft((d) => d && { ...d, rules: saved.rules });
      setNotice("Reglas marcadas como revisadas");
    }, { rules: {} });

  return (
    <div className="pb-44 sm:pb-24">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3 border-b border-outline/60 pb-4">
        <div className="min-w-0 flex-1">
          <Link href="/plataforma" className="inline-flex items-center gap-1 text-on-surface-variant hover:text-on-surface"><Icon name="arrow_back" className="text-base" />Todas las empresas</Link>
          <h1 className="line-clamp-2 break-words font-display text-[28px] leading-9">{config.company.name}</h1>
        </div>
        <Search onPick={show} />
      </div>

      {warning && (
        <div role="alert" className="mt-4 flex items-start justify-between gap-3 rounded-card border border-error/40 bg-error-bg px-4 py-3 text-error">
          <p>{warning}</p>
          <button type="button" onClick={() => setWarning("")} className="font-semibold underline">Entendido</button>
        </div>
      )}
      <section aria-label="Falta para entregar" className={`mt-4 flex items-center gap-2 overflow-x-auto rounded-card border px-4 py-2 sm:flex-wrap ${missing.length ? "border-error/40 bg-error-bg/40" : "border-success/40 bg-success-bg"}`}>
        {missing.length === 0 ? <p className="font-semibold text-success">No falta nada para entregar.</p> : (
          <>
            <h2 className="shrink-0 font-bold text-error">Falta para entregar:</h2>
            <ul className="contents">
              {missing.map((c) => (
                <li key={c.section} className="shrink-0">
                  <button type="button" onClick={() => show(SECTIONS.find((s) => s.check === c.section)!.id, FIRST_SETTING[c.section])}
                    className="rounded-full border border-error/40 bg-surface px-3 py-1 text-left font-medium hover:bg-error-bg">{c.detail}</button>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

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
                  {s.group !== SECTIONS[i - 1]?.group && (
                    <p className="hidden items-center justify-between gap-2 px-2 pb-0.5 pt-2 text-label uppercase tracking-wider text-on-surface-variant md:flex">
                      {s.group}
                      {s.rules && <span className={`normal-case tracking-normal ${rulesDone ? "text-success" : "text-error"}`}>{rulesDone ? "revisadas" : "sin revisar"}</span>}
                    </p>
                  )}
                  <button type="button" data-section={s.id} aria-current={s.id === section ? "page" : undefined} onClick={() => go(s.id)} title={s.rules && !isDirty(s.id) ? undefined : st.text}
                    className={`flex h-9 w-full items-center gap-2 whitespace-nowrap rounded-control px-2 text-left font-medium ${s.id === section ? "bg-navy text-white" : "border border-outline bg-surface hover:bg-surface-low md:border-0 md:bg-transparent"}`}>
                    <Icon name={s.icon} className="text-lg" />
                    <span className="flex-1 truncate">{s.label}</span>
                    {(!s.rules || isDirty(s.id)) && <span className={`material-symbols-outlined text-lg ${s.id === section ? "text-white" : st.cls}`} role="img" aria-label={st.text}>{st.icon}</span>}
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>

        <div ref={main} inert={busy} className="min-w-0 space-y-4">
          <div>
            <h2 className="font-display text-2xl">{current.label}</h2>
            <p className="text-on-surface-variant">{current.intro}</p>
            {state(current).icon === "error" && !current.rules && <p className="mt-2 flex items-center gap-2 rounded-control bg-gold-soft/40 px-3 py-2 text-gold-ink"><Icon name="pending" />{state(current).text}</p>}
            {FROM_TEMPLATE.includes(current.check) && !config.checklist.find((c) => c.section === current.check)?.reviewed && !isDirty(current.id) && <p className="mt-1 text-label text-on-surface-variant">Con los valores de la plantilla. Cámbialos solo si la empresa trabaja distinto.</p>}
            {current.rules && (rulesDone ? <p className="mt-1 text-label text-success">Reglas revisadas (una sola marca para: {ruleScreens}).</p> : (
              <div className="mt-2 flex flex-wrap items-center justify-between gap-3 rounded-control bg-gold-soft/40 px-3 py-2 text-gold-ink">
                <p className="min-w-56 flex-1">Reglas iniciales sin revisar. Una sola revisión cubre: {ruleScreens}.</p>
                <button type="button" onClick={reviewRules} disabled={busy || SECTIONS.some((s) => s.rules && isDirty(s.id))} className={ghost}>Están bien así</button>
              </div>
            ))}
          </div>
          {section === "empresa" && (
            <>
              <CompanySection draft={draft} set={set} />
              <CopyFrom id={id} disabled={dirty || busy} confirm={confirm} onCopy={(from) => run(async () => {
                adopt(await companyConfig.apply(id, { from_tenant_id: from }));
                setNotice("Listo: se copió la forma de trabajar");
              })} />
            </>
          )}
          {section === "marca" && (
            <BrandSection draft={draft} set={set} used={colorsCurrent ? colors : null} logoUrl={config.brand.logo_url} busy={busy}
              onLogo={(f) => logo(() => companyConfig.uploadLogo(id, f))} onRemoveLogo={() => logo(() => companyConfig.removeLogo(id))} />
          )}
          {section === "plan" && <PlanSection draft={draft} set={set} tenant={config.tenant} onTenant={(tenant) => setConfig({ ...config, tenant })} />}
          {section === "crm" && <CrmSection draft={draft} set={set} />}
          {current.rules && <RulesSection section={section} draft={draft} set={set} holidays={config.legal_holidays} />}
          {section === "recintos" && <LocationsSection draft={draft} set={set} />}
          {section === "catalogo" && <CatalogSection draft={draft} base={base} set={set} />}
          {section === "usuarios" && <UsersSection draft={draft} set={set} />}
          {section === "whatsapp" && <WhatsappSection tenantId={id} contracted={whatsappContracted} />}
          {next && (
            <button type="button" data-next onClick={() => go(next.id)} className="flex items-center gap-1 font-semibold text-gold hover:underline">
              Siguiente: {next.label}<Icon name="arrow_forward" />
            </button>
          )}
        </div>

        <div className={showPreview ? "fixed inset-x-2 bottom-36 top-2 sm:bottom-20 z-30 xl:sticky xl:inset-auto xl:top-4 xl:h-[calc(100vh-7rem)]" : "hidden xl:sticky xl:top-4 xl:block xl:h-[calc(100vh-7rem)]"}>
          <Preview colors={colors} draft={draft} logoUrl={config.brand.logo_url} section={section} kind={kind} onKind={setKind} />
        </div>
      </div>

      <div className="fixed inset-x-0 bottom-0 z-40 border-t border-outline bg-surface shadow-card">
        {showChanges && dirty && (
          <ul aria-label="Cambios sin guardar" className="mx-auto flex max-h-32 max-w-[1440px] flex-wrap gap-2 overflow-y-auto px-4 pt-3 sm:px-8">
            {pending.map((c, i) => (
              <li key={i}>
                <button type="button" onClick={() => showTarget(c)} className="rounded-full bg-gold-soft/50 px-3 py-0.5 text-left hover:bg-gold-soft">{c.label}</button>
              </li>
            ))}
          </ul>
        )}
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-3 px-4 py-3 sm:px-8">
          <div className="w-full sm:w-auto sm:min-w-0 sm:flex-1" aria-live="polite">
            {error && <p role="alert" className="font-semibold text-error">{error}</p>}
            {!error && dirty && found.length > 0 && <button type="button" onClick={() => showTarget(found[0])} className="block text-left font-semibold text-error underline">{found[0].message}</button>}
            {dirty ? (
              <p className="font-semibold">
                {plural(pending.length, "cambio", "cambios")} sin guardar
                <button type="button" aria-expanded={showChanges} onClick={() => setShowChanges(!showChanges)} className="ml-3 font-medium text-gold underline">{showChanges ? "Ocultar" : "Ver cuáles"}</button>
              </p>
            ) : !error && <p className="text-on-surface-variant">{notice || "Todo está guardado"}</p>}
          </div>
          <button type="button" onClick={() => setShowPreview(!showPreview)} className={`${ghost} flex items-center gap-2 xl:hidden`}>
            <Icon name={showPreview ? "close" : "visibility"} /><span className="sr-only sm:not-sr-only">{showPreview ? "Cerrar" : "Vista previa"}</span>
          </button>
          {dirty && (
            <button type="button" disabled={busy} className={ghost}
              onClick={async () => { if (await confirm({ title: "Descartar cambios", message: `Se descartan ${plural(pending.length, "cambio", "cambios")}.`, confirmLabel: "Descartar" })) { setDraft(base); setError(""); setShowChanges(false); } }}>
              Descartar
            </button>
          )}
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
      <input role="combobox" aria-label="Buscar un ajuste" aria-expanded={!!q} aria-controls="search-results" aria-autocomplete="list"
        aria-activedescendant={results[at] ? `search-${at}` : undefined}
        placeholder="Buscar un ajuste: anticipo, logo, IVA…" value={q} className={`${inputCls} pl-10`} autoComplete="off"
        onChange={(e) => { setQ(e.target.value); setAt(0); }} onBlur={() => setQ("")}
        onKeyDown={(e) => {
          if (e.key === "Enter") pick(at);
          if (e.key === "Escape") setQ("");
          if (e.key === "ArrowDown") { e.preventDefault(); setAt(Math.max(Math.min(at + 1, results.length - 1), 0)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setAt(Math.max(at - 1, 0)); }
        }} />
      {q && (
        <ul id="search-results" role="listbox" aria-label="Ajustes encontrados" className="absolute inset-x-0 top-11 z-50 overflow-hidden rounded-card border border-outline bg-surface shadow-card">
          {results.map((r, i) => (
            <li key={r[0]} role="presentation">
              <button type="button" id={`search-${i}`} role="option" aria-selected={i === at} tabIndex={-1} onMouseDown={(e) => e.preventDefault()} onClick={() => pick(i)}
                className={`flex w-full justify-between gap-3 px-3 py-2 text-left ${i === at ? "bg-surface-low" : ""} hover:bg-surface-low`}>
                <span className="font-semibold">{r[2]}</span>
                <span className="text-on-surface-variant">{SECTIONS.find((s) => s.id === r[1])!.label}</span>
              </button>
            </li>
          ))}
          {results.length === 0 && <li role="presentation" className="px-3 py-2 text-on-surface-variant">No encontramos ese ajuste.</li>}
        </ul>
      )}
      <p role="status" className="sr-only">{q ? plural(results.length, "resultado", "resultados") : ""}</p>
    </div>
  );
}

function CopyFrom({ id, disabled, confirm, onCopy }: {
  id: string; disabled: boolean; confirm: ReturnType<typeof useConfirm>[0]; onCopy: (from: string) => void;
}) {
  const [others, setOthers] = useState<TenantAdmin[]>([]);
  const [from, setFrom] = useState("");
  useEffect(() => { api<TenantAdmin[]>("/platform/tenants").then((all) => setOthers(all.filter((t) => t.id !== id))).catch(() => {}); }, [id]);
  async function copy() {
    const name = others.find((t) => t.id === from)?.name;
    if (!(await confirm({ title: "Copiar de otra empresa", message: `Se copian módulos, reglas, etapas y conceptos del catálogo (sin precios) de ${name}. La marca y los precios no se tocan.`, confirmLabel: "Copiar" }))) return;
    onCopy(from);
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
