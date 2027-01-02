"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { useConfirm } from "@/components/ConfirmDialog";
import { usePortal } from "@/components/PortalContext";
import {
  api, ApiError, AREA_LABEL, CHARGE_UNIT_LABEL, LIGHTING, leadName,
  type AreaType, type CatalogCategory, type CatalogItem, type Lead, type LightingPreset, type LocationPhoto, type Quotation,
  type QuotationSummary, type Render, type RenderImpact,
} from "@/lib/api";
import { cents, dateTime, shortDate } from "@/lib/format";

// A05 Ambientación IA · SRS §2.4 (pasos 1-4) y Op §3.2 · Plan Fase 2 Sprint 7. Base visual: mockup A05.
// Capas por zona (SRS §2.2), vista previa y alta calidad (paso 5) con avance, slider antes/después, renders de la
// sesión, "Guardar combinación" (LEADS.ambiance_preferences, P-19), "Adjuntar a cotización" e impacto en la cotización.
const AREAS: { id: AreaType; label: string; icon: string }[] = [
  { id: "MESAS", label: "Mesas / Banquete", icon: "table_restaurant" },
  { id: "PISTA", label: "Pista y escenario", icon: "nightlife" },
  { id: "ENTRADA", label: "Entrada / Photo booth", icon: "photo_camera" },
  { id: "JARDIN", label: "Jardín", icon: "park" },
];
// cortes seguidos al consultar el avance antes de soltar la pantalla
const POLL_ATTEMPTS = 4;
// Capas que se pueden representar en cada zona (lo que el render reemplaza o agrega en esa foto)
const LAYERS: Record<AreaType, { category: CatalogCategory; title: string }[]> = {
  MESAS: [
    { category: "MANTELERIA_TEXTILES", title: "Mantelería" }, { category: "SILLERIA_MOBILIARIO", title: "Sillas de banquete" },
    { category: "VAJILLA_CRISTALERIA", title: "Vajilla y cristalería" }, { category: "DISENO_FLORAL", title: "Centros de mesa" },
  ],
  PISTA: [{ category: "PISTA_ESCENARIO", title: "Pista y escenario" }],
  ENTRADA: [{ category: "ENTRADA_RECEPCION", title: "Entrada y recepción" }],
  JARDIN: [
    { category: "MANTELERIA_TEXTILES", title: "Mantelería" }, { category: "SILLERIA_MOBILIARIO", title: "Sillas" },
    { category: "DISENO_FLORAL", title: "Centros de mesa" }, { category: "EXTERIORES", title: "Exteriores" },
  ],
};

export default function AmbiancePage() {
  return <Suspense><Ambiance /></Suspense>;
}

function Ambiance() {
  const params = useSearchParams();
  const { locations, activeLocationId } = usePortal();
  const [quotationId, setQuotationId] = useState(params.get("cotizacion") ?? "");
  const [quotations, setQuotations] = useState<QuotationSummary[]>([]);
  const [quotation, setQuotation] = useState<Quotation | null>(null);
  const [quotationSettled, setQuotationSettled] = useState(!quotationId); // ya respondió, con o sin error
  const [lead, setLead] = useState<Lead | null>(null);
  const [locationId, setLocationId] = useState("");
  const [photos, setPhotos] = useState<LocationPhoto[]>([]);
  const [area, setArea] = useState<AreaType>("MESAS");
  const [photoId, setPhotoId] = useState("");
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [selected, setSelected] = useState<Partial<Record<CatalogCategory, string>>>({});
  const [lighting, setLighting] = useState<LightingPreset>("WARM");
  const [render, setRender] = useState<Render | null>(null);
  const [session, setSession] = useState<{ render: Render; photo: LocationPhoto; name: string; at: string }[]>([]);
  const [impact, setImpact] = useState<RenderImpact | null>(null);
  const [notice, setNotice] = useState("");
  const [applying, setApplying] = useState(false);
  const [sending, setSending] = useState(false);
  const [generating, setGenerating] = useState(false); // desde el clic hasta la última consulta, se vea o no el render
  const inFlight = useRef(false);
  const [ask, confirmDialog] = useConfirm();
  const preloaded = useRef(false);

  useEffect(() => {
    api<CatalogItem[]>("/catalog/items").then((items) => setCatalog(items.filter((i) => !i.archived_at))).catch(() => {});
    api<QuotationSummary[]>("/quotations").then((qs) => setQuotations(qs.filter((q) => q.status === "DRAFT"))).catch(() => {});
  }, []);
  useEffect(() => {
    setQuotation(null);
    setLead(null);
    if (!quotationId) return;
    api<Quotation>(`/quotations/${quotationId}`).then((q) => {
      setQuotation(q);
      if (q.location_id) setLocationId(q.location_id);
      api<Lead>(`/crm/leads/${q.lead_id}`).then(setLead).catch(() => {});
    }).catch((e) => setNotice(e.message)).finally(() => setQuotationSettled(true));
  }, [quotationId]);
  // el recinto por defecto espera a la cotización: si no, se puede generar sobre la foto de otro recinto
  useEffect(() => {
    if (quotationSettled && !locationId && locations.length) setLocationId(activeLocationId || locations[0].id);
  }, [locations, activeLocationId, locationId, quotationSettled]);
  useEffect(() => {
    if (!locationId) return;
    api<LocationPhoto[]>(`/locations/${locationId}/photos`).then((ps) => setPhotos(ps.filter((p) => p.status === "READY"))).catch(() => setPhotos([]));
  }, [locationId]);

  // combinación guardada en el lead (P-19): se carga una vez
  useEffect(() => {
    const pref = lead?.ambiance_preferences;
    if (!pref || preloaded.current || !catalog.length) return;
    preloaded.current = true;
    const sel: Partial<Record<CatalogCategory, string>> = {};
    for (const id of pref.selected_decoration_ids) {
      const it = catalog.find((c) => c.id === id);
      if (it) sel[it.category] = it.id;
    }
    setSelected(sel);
    if (pref.lighting_preset) setLighting(pref.lighting_preset);
    const p = photos.find((x) => x.id === pref.location_photo_id);
    if (p) { setArea(p.area_type); setPhotoId(p.id); }
  }, [lead, catalog, photos]);

  const areaPhotos = photos.filter((p) => p.area_type === area && p.location_id === locationId);
  const photo = areaPhotos.find((p) => p.id === photoId) ?? areaPhotos[0];
  const layers = LAYERS[area];
  const ids = useMemo(() => layers.map((l) => selected[l.category]).filter(Boolean) as string[], [layers, selected]);
  const location = locations.find((l) => l.id === locationId);

  useEffect(() => {
    setImpact(null);
    if (!quotationId || !ids.length) return;
    const t = setTimeout(() => {
      api<RenderImpact>(`/quotations/${quotationId}/impact`, { method: "POST", body: JSON.stringify({ decoration_ids: ids }) })
        .then(setImpact).catch(() => {});
    }, 300);
    return () => clearTimeout(t);
  }, [quotationId, ids, quotation?.total]);

  const poll = useCallback(async (r: Render, from: LocationPhoto, name: string) => {
    let cur = r;
    let failures = 0;
    setRender(cur);
    while (cur.status === "QUEUED" || cur.status === "RUNNING") {
      await new Promise((ok) => setTimeout(ok, 1500));
      try {
        cur = await api<Render>(`/ai/renders/${cur.id}`);
      } catch (e) {
        if (++failures < POLL_ATTEMPTS) continue;
        setRender((now) => (now?.id === r.id ? null : now));
        throw e;
      }
      failures = 0;
      setRender(cur);
    }
    if (cur.status === "DONE") setSession((s) => [{ render: cur, photo: from, name, at: new Date().toISOString() }, ...s.filter((x) => x.render.id !== cur.id)]);
  }, []);

  async function generate(level: "PREVIEW" | "HIGH") {
    if (!photo || inFlight.current) return;
    inFlight.current = true;
    setGenerating(true);
    setNotice("");
    const name = ids.map((id) => catalog.find((c) => c.id === id)?.item_name).filter(Boolean).join(" · ");
    try {
      const r = await api<Render>("/ai/render-decoration", {
        method: "POST",
        // sin quotation_id: el render se adjunta solo con "Adjuntar a cotización" (no cada variante que se prueba)
        body: JSON.stringify({ location_photo_id: photo.id, selected_decoration_ids: ids, lighting_preset: lighting, level }),
      });
      await poll(r, photo, name);
    } catch (e) {
      setNotice((e as Error).message);
    } finally {
      inFlight.current = false;
      setGenerating(false);
    }
  }

  async function saveCombination() {
    if (!lead || !photo) return;
    try {
      await api(`/crm/leads/${lead.id}`, { method: "PATCH", body: JSON.stringify({
        ambiance_preferences: { location_photo_id: photo.id, selected_decoration_ids: ids, lighting_preset: lighting } }) });
      setNotice(`Combinación guardada en el lead ${leadName(lead)}.`);
    } catch (e) { setNotice((e as Error).message); }
  }

  async function attach() {
    if (!render || !quotationId) return;
    const url = `/quotations/${quotationId}/renders/${render.id}`;
    try {
      await api(url, { method: "POST" });
    } catch (e) {
      // DEC vajilla por instancia: un render que no pasó las verificaciones solo se adjunta a propósito
      if (!(e instanceof ApiError) || e.code !== "QUALITY_CHECK_FAILED" || !(await ask({ title: "Render con advertencias", message: `${e.message}\n\n¿Adjuntarlo de todos modos?`, confirmLabel: "Adjuntar de todos modos" }))) {
        setNotice((e as Error).message);
        return;
      }
      try { await api(`${url}?confirm=true`, { method: "POST" }); } catch (e2) { setNotice((e2 as Error).message); return; }
    }
    setNotice(`Render adjuntado a la cotización ${quotation?.quote_number ?? ""}.`);
  }

  // Sprint 10: el render va como imagen; la leyenda la pone el core-api (cuenta en el consumo de WhatsApp)
  async function sendWhatsApp() {
    if (!done || !lead) return;
    setSending(true);
    try {
      await api(`/whatsapp/renders/${done.id}/send`, { method: "POST", body: JSON.stringify({ lead_id: lead.id }) });
      setNotice(`Render enviado por WhatsApp a ${leadName(lead)}.`);
    } catch (e) {
      setNotice((e as Error).message);
    } finally {
      setSending(false);
    }
  }

  async function applyToBudget() {
    if (!quotationId) return;
    const url = `/quotations/${quotationId}`;
    setApplying(true);
    try {
      // lo que falta se le pregunta al servidor: el impacto en pantalla puede ser anterior a un envío que se cortó
      const { added } = await api<RenderImpact>(`${url}/impact`, { method: "POST", body: JSON.stringify({ decoration_ids: ids }) });
      for (const a of added) {
        await api(`${url}/items`, { method: "POST", body: JSON.stringify({ catalog_item_id: a.catalog_item_id, quantity: a.quantity }) });
      }
      setNotice("Cambios aplicados al presupuesto.");
    } catch (e) {
      setNotice((e as Error).message);
    } finally {
      await api<Quotation>(url).then((q) => setQuotation((cur) => (cur?.id === q.id ? q : cur))).catch(() => {});
      setApplying(false);
    }
  }

  const running = render && (render.status === "QUEUED" || render.status === "RUNNING");
  const shown = render?.location_photo_id === photo?.id ? render : null;
  const done = shown?.status === "DONE" && shown.image_url ? shown : null;

  return (
    <main className="flex-1 overflow-y-auto bg-background px-4 pb-10 pt-6 md:px-8">
      {confirmDialog}
      <div className="flex flex-wrap items-start justify-between gap-6 border-b border-outline/60 pb-5">
        <div className="space-y-2">
          <h1 className="font-display text-[32px] leading-10 md:text-[40px] md:leading-[48px] text-on-surface">Ambientación IA</h1>
          {quotation && location && (
            <span className="inline-flex items-center gap-2 rounded-full bg-gold-soft/60 px-3 py-1 text-label text-gold-ink">
              <span className="h-2 w-2 rounded-full bg-gold" aria-hidden />Cita de venta en vivo · {location.name}
            </span>
          )}
          <div className="flex flex-wrap items-center gap-3 text-on-surface-variant">
            <label className="flex items-center gap-2">
              <span className="text-label">Cotización</span>
              <select aria-label="Cotización" value={quotationId} onChange={(e) => setQuotationId(e.target.value)} className={`${inputCls} h-9 w-auto`}>
                <option value="">Sin cotización</option>
                {quotationId && !quotations.some((q) => q.id === quotationId) && quotation && <option value={quotation.id}>{quotation.quote_number}</option>}
                {quotations.map((q) => <option key={q.id} value={q.id}>{q.quote_number}</option>)}
              </select>
            </label>
            {lead && <Link href={`/crm/${lead.id}`} className="font-semibold text-on-surface hover:text-gold hover:underline">{leadName(lead)}</Link>}
            {quotation?.guest_count != null && <span>· {quotation.guest_count} invitados</span>}
            {quotation?.event_date && <span>· {shortDate(quotation.event_date)}</span>}
          </div>
        </div>
        <div className="flex flex-wrap gap-3">
          <button type="button" onClick={saveCombination} disabled={!lead || !photo || !ids.length}
            title={lead ? "Guarda la combinación en el lead" : "Elige una cotización para guardar en su lead"}
            className="flex h-12 items-center gap-2 rounded-control border border-outline bg-surface px-4 font-semibold hover:bg-surface-low disabled:cursor-not-allowed disabled:opacity-50">
            <span className="material-symbols-outlined" aria-hidden>save</span>Guardar combinación
          </button>
          <button type="button" onClick={attach} disabled={!done || !quotationId || quotation?.status !== "DRAFT"}
            title={quotationId ? "Adjunta el render a la cotización formal" : "Elige una cotización en borrador"}
            className="flex h-12 items-center gap-2 rounded-control bg-navy px-4 font-semibold text-white hover:bg-navy/90 disabled:cursor-not-allowed disabled:opacity-50">
            <span className="material-symbols-outlined" aria-hidden>attach_file</span>Adjuntar a cotización
          </button>
          <button type="button" onClick={sendWhatsApp} disabled={!done || !lead || sending}
            title={lead ? "Manda el render como imagen con la leyenda «Representación ilustrativa generada con IA»" : "Elige una cotización para saber a qué lead mandarlo"}
            className="flex h-12 items-center gap-2 rounded-control bg-whatsapp px-4 font-semibold text-on-whatsapp disabled:cursor-not-allowed disabled:opacity-50">
            <span className="material-symbols-outlined" aria-hidden>send</span>Enviar por WhatsApp
          </button>
        </div>
      </div>

      {notice && <p role="status" className="mt-4 rounded-control bg-surface-high px-4 py-2 text-on-surface">{notice}</p>}

      <section aria-label="Zona y cámara" className="mt-5 flex flex-wrap items-center gap-3 rounded-card border border-outline/60 bg-surface p-4 shadow-card">
        <label className="flex items-center gap-2 border-outline/60 xl:border-r xl:pr-4">
          <span className="material-symbols-outlined text-gold" aria-hidden>location_on</span>
          <select aria-label="Recinto" value={locationId} onChange={(e) => { setLocationId(e.target.value); setPhotoId(""); }} className={`${inputCls} h-9 w-auto font-semibold`}>
            {locations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
        </label>
        <div role="tablist" aria-label="Zona" className="flex flex-wrap gap-2">
          {AREAS.map((a) => {
            const has = photos.some((p) => p.area_type === a.id);
            return (
              <button key={a.id} type="button" role="tab" aria-selected={area === a.id} disabled={!has}
                title={has ? AREA_LABEL[a.id] : "Sin fotos listas en esta zona (súbelas en Recintos)"}
                onClick={() => { setArea(a.id); setPhotoId(""); setRender(null); }}
                className={`flex h-11 items-center gap-2 rounded-control px-4 font-semibold disabled:cursor-not-allowed disabled:opacity-40 ${area === a.id ? "bg-navy text-white" : "bg-surface-low text-on-surface hover:bg-surface-high"}`}>
                <span className="material-symbols-outlined text-lg" aria-hidden>{a.icon}</span>{a.label}
              </button>
            );
          })}
        </div>
        <label className="flex min-w-0 items-center gap-2 xl:ml-auto">
          <span className="text-on-surface-variant">Cámara:</span>
          <select aria-label="Cámara" value={photo?.id ?? ""} onChange={(e) => { setPhotoId(e.target.value); setRender(null); }} className={`${inputCls} h-10 w-64`}>
            {areaPhotos.map((p, i) => <option key={p.id} value={p.id}>{p.label || `Toma ${i + 1}`}</option>)}
          </select>
        </label>
      </section>

      <div className="mt-5 grid gap-5 xl:grid-cols-[1fr_380px]">
        <div className="space-y-5">
          {photo ? <Compare before={photo.photo_url} after={done?.image_url ?? null} /> : (
            <div className="rounded-card border border-dashed border-outline bg-surface p-10 text-center text-on-surface-variant">
              Este recinto no tiene fotos listas en la zona. <Link href="/recintos" className="font-semibold text-gold hover:underline">Súbelas en Recintos</Link>.
            </div>
          )}

          <section aria-label="Generar render" className="rounded-card border border-outline/60 bg-surface p-5 shadow-card">
            <div className="flex flex-wrap items-center gap-4">
              <span className="material-symbols-outlined rounded-full bg-surface-low p-2 text-gold" aria-hidden>autorenew</span>
              <div className="min-w-48 flex-1">
                {running ? (
                  <p className="font-semibold">{render!.level === "HIGH" ? "Render en alta calidad" : "Vista previa"} · <span className="text-gold">{render!.progress ?? 0}% completado</span></p>
                ) : done ? (
                  <p className="font-semibold">{done.cached ? "Desde la caché, al instante" : `Listo en ${Math.round((done.generation_time_ms ?? 0) / 1000)} s`}
                    <span className="font-normal text-on-surface-variant"> · {done.level === "HIGH" ? "alta calidad 2K/4K" : "vista previa"}{done.provider ? ` · ${done.provider}` : ""}</span></p>
                ) : shown?.status === "FAILED" ? (
                  <p className="font-semibold text-error">{shown.error}</p>
                ) : (
                  <p className="text-on-surface-variant">Elige los insumos y la luz, y genera la vista previa.</p>
                )}
              </div>
              <button type="button" onClick={() => generate("PREVIEW")} disabled={!photo || !ids.length || generating}
                className="flex h-12 items-center gap-2 rounded-control border border-outline px-4 font-semibold hover:bg-surface-low disabled:cursor-not-allowed disabled:opacity-50">
                <span className="material-symbols-outlined" aria-hidden>bolt</span>Vista previa rápida
              </button>
              <button type="button" onClick={() => generate("HIGH")} disabled={!photo || !ids.length || generating}
                className="flex h-12 items-center gap-2 rounded-control bg-gold px-4 font-semibold text-white hover:bg-gold-ink disabled:cursor-not-allowed disabled:opacity-50">
                <span className="material-symbols-outlined" aria-hidden>auto_awesome</span>Generar render en alta calidad
              </button>
            </div>
            {(running || done) && (
              <div role="progressbar" aria-label="Avance del render" aria-valuenow={running ? render!.progress ?? 0 : 100} aria-valuemin={0} aria-valuemax={100}
                className="mt-4 h-2 overflow-hidden rounded-full bg-surface-high">
                <div className="h-full bg-gold transition-all" style={{ width: `${running ? render!.progress ?? 0 : 100}%` }} />
              </div>
            )}
            {done && !done.checks_ok && (
              <p role="alert" className="mt-3 flex items-center gap-2 rounded-control bg-error-bg px-3 py-2 font-semibold text-error">
                <span className="material-symbols-outlined" aria-hidden>warning</span>
                Este render no pasó las verificaciones de fidelidad; revísalo antes de adjuntarlo.
              </p>
            )}
            {done?.image_4k_url && (
              <a href={done.image_4k_url} target="_blank" rel="noreferrer" className="mt-3 inline-flex items-center gap-1 font-semibold text-gold hover:underline">
                <span className="material-symbols-outlined text-lg" aria-hidden>download</span>Descargar 4K
              </a>
            )}
            {shown && shown.warnings.length > 0 && (
              <ul aria-label="Avisos del render" className="mt-3 space-y-1">
                {shown.warnings.map((w) => (
                  <li key={`${w.item_id}-${w.code}`} className="flex gap-2 text-on-surface-variant">
                    <span className="material-symbols-outlined text-base text-gold" aria-hidden>info</span>{w.message}
                  </li>
                ))}
              </ul>
            )}
          </section>

          {session.length > 0 && (
            <section aria-label="Renders de esta sesión">
              <h2 className="mb-3 flex items-center gap-2 text-card">
                <span className="material-symbols-outlined" aria-hidden>photo_library</span>Renders de esta sesión ({session.length})
              </h2>
              <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                {session.map((s) => (
                  <li key={s.render.id}>
                    <button type="button"
                      onClick={() => { setLocationId(s.photo.location_id); setArea(s.photo.area_type); setPhotoId(s.photo.id); setRender(s.render); }}
                      className={`w-full overflow-hidden rounded-card border bg-surface text-left shadow-card ${render?.id === s.render.id ? "border-gold" : "border-outline/60"}`}>
                      <img src={s.render.image_url!} alt="" className="aspect-[4/3] w-full object-cover" />
                      <p className="truncate px-3 pt-2 font-semibold">{s.name || "Combinación"}</p>
                      <p className="px-3 pb-2 text-label text-on-surface-variant">{dateTime(s.at)} · {LIGHTING.find((l) => l.id === s.render.lighting_preset)?.label}</p>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>

        <aside aria-label={`Capas de la zona ${AREA_LABEL[area]}`} className="h-fit rounded-card border border-outline/60 bg-surface shadow-card">
          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-outline/60 px-5 py-4">
            <h2 className="flex items-center gap-2 text-card"><span className="material-symbols-outlined" aria-hidden>layers</span>Capas de la zona</h2>
            <button type="button" onClick={() => setSelected({})} className="flex items-center gap-1 whitespace-nowrap text-label text-on-surface-variant hover:text-gold">
              <span className="material-symbols-outlined text-base" aria-hidden>restart_alt</span>Restablecer base
            </button>
          </div>
          <div className="space-y-5 p-5">
            {layers.map((layer, n) => {
              const options = catalog.filter((c) => c.category === layer.category);
              return (
                <fieldset key={layer.category}>
                  <legend className="mb-2 text-label uppercase tracking-wider text-on-surface-variant">{n + 1}. {layer.title}</legend>
                  {options.length === 0 ? <p className="text-on-surface-variant">Sin insumos en el catálogo.</p> : (
                    <div className="space-y-2">
                      {options.map((it) => {
                        const on = selected[layer.category] === it.id;
                        return (
                          <button key={it.id} type="button" aria-pressed={on} disabled={!it.texture_sample_url}
                            title={it.texture_sample_url ? undefined : "Sin foto de textura: agrégala en el Catálogo (ver guía de fotos)"}
                            onClick={() => setSelected((s) => ({ ...s, [layer.category]: on ? undefined : it.id }))}
                            className={`flex w-full items-center gap-3 rounded-control border px-3 py-2 text-left disabled:cursor-not-allowed disabled:opacity-50 ${on ? "border-gold bg-gold-soft/20" : "border-outline/60 hover:bg-surface-low"}`}>
                            <span className="flex-1">
                              <span className="block font-semibold">{it.item_name}</span>
                              <span className="text-label text-on-surface-variant">
                                {it.texture_sample_url ? `${cents(it.unit_price)} ${CHARGE_UNIT_LABEL[it.charge_unit]}` : "Sin foto de textura"}
                              </span>
                            </span>
                            <span className={`material-symbols-outlined ${on ? "icon-fill text-gold" : "text-on-surface-variant"}`} aria-hidden>{on ? "check_circle" : "radio_button_unchecked"}</span>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </fieldset>
              );
            })}
            <fieldset>
              <legend className="mb-2 text-label uppercase tracking-wider text-on-surface-variant">{layers.length + 1}. Iluminación</legend>
              <div className="grid grid-cols-2 gap-2">
                {LIGHTING.map((l) => (
                  <button key={l.id} type="button" aria-pressed={lighting === l.id} onClick={() => setLighting(l.id)}
                    className={`flex items-center gap-2 rounded-control border px-3 py-2 text-left font-semibold ${lighting === l.id ? "border-gold bg-gold-soft/20 text-gold-ink" : "border-outline/60 hover:bg-surface-low"}`}>
                    <span className="material-symbols-outlined text-lg" aria-hidden>{l.icon}</span>{l.label}
                  </button>
                ))}
              </div>
            </fieldset>
          </div>
          <div aria-label="Impacto en la cotización" className="border-t border-outline/60 bg-surface-low px-5 py-4">
            {!quotationId ? (
              <p className="text-on-surface-variant">Elige una cotización para ver cuánto cambia el presupuesto.</p>
            ) : impact ? (
              <>
                <p className="flex items-baseline justify-between">
                  <span className="text-on-surface-variant">Decoración seleccionada:</span>
                  <span className="font-display text-2xl text-on-surface">+{cents(impact.difference)}</span>
                </p>
                <p className="text-label text-on-surface-variant">
                  Total de la cotización: {cents(impact.current_total)} → {cents(impact.new_total)} (con reglas e IVA)
                  {impact.already_in_quotation.length > 0 && ` · ${impact.already_in_quotation.length} ya en la cotización`}
                </p>
                <button type="button" onClick={applyToBudget} disabled={applying || !impact.added.length || quotation?.status !== "DRAFT"}
                  className="mt-3 flex h-11 w-full items-center justify-center gap-2 rounded-control bg-navy font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50">
                  <span className="material-symbols-outlined" aria-hidden>check_circle</span>Aplicar cambios al presupuesto
                </button>
              </>
            ) : <p className="text-on-surface-variant">Elige insumos para ver el impacto en la cotización.</p>}
          </div>
        </aside>
      </div>
    </main>
  );
}

function Compare({ before, after }: { before: string; after: string | null }) {
  const [pos, setPos] = useState(50);
  const box = useRef<HTMLDivElement>(null);
  return (
    <div ref={box} className="relative overflow-hidden rounded-card bg-navy shadow-card">
      <img src={before} alt="Foto real vacía (espacio base)" className="block w-full" />
      {after && (
        <img src={after} alt="Render IA decorado" className="absolute inset-0 h-full w-full object-cover" style={{ clipPath: `inset(0 0 0 ${pos}%)` }} />
      )}
      <div className="pointer-events-none absolute inset-x-4 top-4 flex flex-wrap items-start justify-between gap-2">
      <div className="flex flex-wrap gap-2">
        <span className="flex items-center gap-2 rounded-full bg-navy/85 px-3 py-1 text-label text-white"><span className="h-2 w-2 rounded-full bg-white" aria-hidden />Foto real vacía (Espacio Base)</span>
        {after && <span className="flex items-center gap-1 rounded-full bg-gold-soft px-3 py-1 text-label text-gold-ink"><span className="material-symbols-outlined text-base" aria-hidden>auto_awesome</span>Render IA decorado (Venta)</span>}
      </div>
      <button type="button" onClick={() => box.current?.requestFullscreen?.()} className="pointer-events-auto ml-auto flex items-center gap-1 rounded-full bg-surface/90 px-3 py-1 text-label text-on-surface hover:bg-surface">
        <span className="material-symbols-outlined text-base" aria-hidden>fullscreen</span>Modo presentación
      </button>
      </div>
      {after && (
        <>
          <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-white" style={{ left: `${pos}%` }} aria-hidden />
          <input type="range" min={0} max={100} value={pos} onChange={(e) => setPos(Number(e.target.value))} aria-label="Comparar antes y después"
            className="absolute inset-x-0 bottom-16 mx-auto w-2/3 accent-gold" />
          {/* DEC: leyenda en cada render (Op §4 "fidelidad", sin falsas expectativas) */}
          <p className="absolute inset-x-4 bottom-4 rounded-control bg-navy/80 px-3 py-2 text-label text-white">
            Representación ilustrativa generada con IA a partir de fotos 2D del recinto y mobiliario en stock
          </p>
        </>
      )}
    </div>
  );
}
