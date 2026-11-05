"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { usePortal } from "@/components/PortalContext";
import { AREA_LABEL, api, type AreaType, type LocationPhoto } from "@/lib/api";

// A09 · "Fotos base para ambientación con IA" (Plan Fase 2, Sprint 5; SRS §2.3 pasos 1 y 2).
// Protegido por AMBIENTACION_IA (DEC 06/11/2026). El pre-proceso corre en segundo plano: la pantalla
// consulta cada 3 s mientras haya fotos en proceso, sin bloquear nada.
const ACCEPT = "image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif";
const VIEWS = [
  { id: "photo", label: "Foto" },
  { id: "depth", label: "Profundidad" },
  { id: "overlay", label: "Máscaras" },
] as const;

export function PhotoBank({ locationId }: { locationId: string }) {
  const { hasModule, user } = usePortal();
  const canUpload = user.role === "ADMIN" || user.role === "SALES"; // P-29
  const enabled = hasModule("AMBIENTACION_IA");
  const [photos, setPhotos] = useState<LocationPhoto[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<LocationPhoto[]>(`/locations/${locationId}/photos`)
      .then(setPhotos)
      .catch((e) => setError(e.message));
  }, [locationId]);

  useEffect(() => {
    if (enabled && canUpload) load();
  }, [enabled, canUpload, load]);

  const processing = photos?.some((p) => p.status === "PROCESSING");
  useEffect(() => {
    if (!processing) return;
    const t = setTimeout(load, 3000);
    return () => clearTimeout(t);
  }, [processing, photos, load]);

  return (
    <section aria-labelledby="fotos-ia" className="mt-8 space-y-5 rounded-card border border-outline bg-surface p-6 shadow-card">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-outline/60 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="material-symbols-outlined text-xl text-gold" aria-hidden>auto_awesome</span>
            <h2 id="fotos-ia" className="text-card">Fotos base para ambientación con IA</h2>
          </div>
          <p className="mt-0.5 text-label font-normal text-on-surface-variant">
            Tomas 2D del salón vacío, por zona. La IA calcula su profundidad y reconoce mesas, piso, sillas, pista y arcos.
          </p>
        </div>
        {photos && photos.length > 0 && (
          <span className="rounded-full bg-gold/10 px-2.5 py-1 text-label text-gold">
            {photos.filter((p) => p.status === "READY").length} de {photos.length} fotos listas
          </span>
        )}
      </div>

      {!enabled ? (
        <div className="flex items-center gap-3 rounded-control border border-dashed border-outline bg-surface-low p-5 text-on-surface-variant">
          <span className="material-symbols-outlined text-3xl" aria-hidden>lock</span>
          <div>
            <p className="font-semibold text-on-surface">Disponible en tu plan</p>
            <p>La ambientación con IA no está incluida en el plan de tu salón. Contacta a Salón Studio para activarla.</p>
          </div>
        </div>
      ) : !canUpload ? (
        <p className="text-on-surface-variant">Las fotos base las administran Gerencia y Ventas.</p>
      ) : (
        <>
          {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-4">
            {photos?.map((p) => <PhotoCard key={p.id} photo={p} locationId={locationId} onChange={load} />)}
            <UploadCard locationId={locationId} onUploaded={load} />
          </div>
        </>
      )}
    </section>
  );
}

function StatusPill({ status }: { status: LocationPhoto["status"] }) {
  const s = {
    READY: { cls: "border-success/30 bg-success-bg text-success", dot: "bg-success", text: "Lista" },
    PROCESSING: { cls: "border-sky-200 bg-sky-50 text-sky-800", dot: "animate-pulse bg-sky-600", text: "Procesando…" },
    FAILED: { cls: "border-error/30 bg-error-bg text-error", dot: "bg-error", text: "Rehacer foto" },
  }[status];
  return (
    <span className={`flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-bold ${s.cls}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${s.dot}`} aria-hidden />
      {s.text}
    </span>
  );
}

function PhotoCard({ photo, locationId, onChange }: { photo: LocationPhoto; locationId: string; onChange: () => void }) {
  const { isAdmin } = usePortal();
  const [view, setView] = useState<(typeof VIEWS)[number]["id"]>("photo");
  const src = view === "depth" ? photo.depth_preview_url : view === "overlay" ? photo.overlay_url : photo.photo_url;
  const labels = [...new Set(photo.detections.map((d) => d.label))];

  async function remove() {
    if (!confirm("¿Quitar esta foto? Si ya se usó en un render, se archiva.")) return;
    await api(`/locations/${locationId}/photos/${photo.id}`, { method: "DELETE" }).catch((e) => alert(e.message));
    onChange();
  }

  return (
    <article className={`flex flex-col justify-between rounded-card border p-3.5 ${photo.status === "FAILED" ? "border-error/40 bg-error-bg/30" : "border-outline bg-surface"}`}>
      <div>
        <div className="mb-2 flex items-center justify-between gap-2">
          <span className="font-semibold">{AREA_LABEL[photo.area_type]}</span>
          <StatusPill status={photo.status} />
        </div>
        <p className="mb-3 text-label font-normal text-on-surface-variant">{photo.label || "Sin nombre de toma"}</p>
        <div className="relative mb-3 h-44 overflow-hidden rounded-control bg-surface-low">
          <img src={src ?? photo.photo_url} alt={`${AREA_LABEL[photo.area_type]}: ${VIEWS.find((v) => v.id === view)!.label.toLowerCase()}`} className={`h-full w-full object-cover ${photo.status === "PROCESSING" ? "opacity-40" : ""}`} />
          {photo.status === "PROCESSING" && (
            <div className="absolute inset-0 flex flex-col items-center justify-center bg-navy/40 p-4 text-center" role="status">
              <span className="material-symbols-outlined mb-2 animate-spin text-[28px] text-gold-soft" aria-hidden>sync</span>
              <p className="text-label text-white">Calculando profundidad y segmentando…</p>
            </div>
          )}
        </div>
        {photo.status === "READY" && (
          <>
            <div role="tablist" aria-label="Vista" className="mb-2 flex gap-1 rounded-control bg-surface-low p-1">
              {VIEWS.map((v) => (
                <button key={v.id} type="button" role="tab" aria-selected={view === v.id} onClick={() => setView(v.id)}
                  className={`flex-1 rounded-control py-1 text-label ${view === v.id ? "bg-surface text-on-surface shadow-card" : "text-on-surface-variant"}`}>
                  {v.label}
                </button>
              ))}
            </div>
            <p className="text-label font-normal text-on-surface-variant">
              {labels.length ? `Detectado: ${labels.join(", ")}` : "No se reconocieron elementos; revisa que la foto muestre el salón completo."}
            </p>
          </>
        )}
        {photo.error && <p className="text-label text-on-surface">{photo.error}</p>}
      </div>
      {isAdmin && (
        <button type="button" onClick={remove} className="mt-4 flex w-full items-center justify-center gap-1 rounded-control border border-outline py-1.5 text-label hover:bg-surface-low">
          <span className="material-symbols-outlined text-base" aria-hidden>delete</span>
          Quitar
        </button>
      )}
    </article>
  );
}

function UploadCard({ locationId, onUploaded }: { locationId: string; onUploaded: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const form = useRef<HTMLFormElement>(null);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api(`/locations/${locationId}/photos`, { method: "POST", body: new FormData(e.currentTarget) });
      form.current?.reset();
      onUploaded();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo subir la foto");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form ref={form} onSubmit={onSubmit} className="flex flex-col justify-between gap-3 rounded-card border-2 border-dashed border-gold/40 bg-surface-low/40 p-4">
      <div className="space-y-3">
        <div className="flex items-center gap-1.5 text-gold">
          <span className="material-symbols-outlined text-xl" aria-hidden>add_photo_alternate</span>
          <span className="font-bold">Agregar nueva perspectiva</span>
        </div>
        <label className="block space-y-1">
          <span className="text-label text-on-surface-variant">Zona</span>
          <select name="area_type" required className={inputCls} defaultValue="MESAS">
            {(Object.keys(AREA_LABEL) as AreaType[]).map((a) => <option key={a} value={a}>{AREA_LABEL[a]}</option>)}
          </select>
        </label>
        <label className="block space-y-1">
          <span className="text-label text-on-surface-variant">Nombre de la toma (opcional)</span>
          <input name="label" maxLength={120} placeholder="Cámara: Perspectiva Central 01" className={inputCls} />
        </label>
        <label className="block space-y-1">
          <span className="text-label text-on-surface-variant">Foto</span>
          <input name="file" type="file" required accept={ACCEPT} className="block w-full text-label file:mr-2 file:rounded-control file:border-0 file:bg-surface-high file:px-3 file:py-1.5" />
        </label>
        <p className="text-label font-normal text-on-surface-variant">
          Foto horizontal del salón vacío. JPEG, PNG, WebP o HEIC; máx. 25 MB; lado corto de al menos 1024 px.
        </p>
        {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
      </div>
      <button disabled={busy} className="flex h-10 items-center justify-center gap-1.5 rounded-control bg-gold font-semibold text-white hover:bg-gold-ink disabled:opacity-60">
        <span className="material-symbols-outlined text-lg" aria-hidden>upload</span>
        {busy ? "Subiendo…" : "Subir foto"}
      </button>
    </form>
  );
}
