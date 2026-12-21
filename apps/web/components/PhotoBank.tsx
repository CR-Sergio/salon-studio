"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { useConfirm } from "@/components/ConfirmDialog";
import { usePortal } from "@/components/PortalContext";
import { AREA_LABEL, CLASS_LABEL, api, type AreaType, type LocationPhoto, type MaskClass } from "@/lib/api";
import { photoSizeError } from "@/lib/photo-size";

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
  const [ask, confirmDialog] = useConfirm();
  const [error, setError] = useState("");
  const [shown, setShown] = useState<string[] | null>(null); // null = todas las clases encendidas
  const [fixing, setFixing] = useState(false);
  const classes = Object.entries(photo.classes ?? {}).sort((a, b) => b[1].area_pct - a[1].area_pct);
  const active = shown ?? classes.map(([n]) => n);
  const src = view === "depth" ? photo.depth_preview_url : photo.photo_url;

  async function remove() {
    if (!(await ask({ title: "Quitar foto", message: "¿Quitar esta foto? Si ya se usó en un render, se archiva.", confirmLabel: "Quitar" }))) return;
    setError("");
    await api(`/locations/${locationId}/photos/${photo.id}`, { method: "DELETE" }).then(onChange, (e) => setError(e.message));
  }

  return (
    <article className={`flex flex-col justify-between rounded-card border p-3.5 ${photo.status === "FAILED" ? "border-error/40 bg-error-bg/30" : "border-outline bg-surface"}`}>
      {confirmDialog}
      {error && <p role="alert" className="mb-2 rounded-control bg-error-bg px-2 py-1 text-label text-error">{error}</p>}
      <div>
        <div className="mb-2 flex items-center justify-between gap-2">
          <span className="font-semibold">{AREA_LABEL[photo.area_type]}</span>
          <StatusPill status={photo.status} />
        </div>
        <p className="mb-3 text-label font-normal text-on-surface-variant">{photo.label || "Sin nombre de toma"}</p>
        <div className="relative mb-3 h-56 overflow-hidden rounded-control bg-surface-low">
          {view === "overlay" && photo.segmentation_url && classes.length ? (
            <MaskCanvas photoUrl={photo.photo_url} labelsUrl={photo.segmentation_url} classes={photo.classes} active={active} />
          ) : (
            <img src={view === "overlay" ? photo.overlay_url ?? photo.photo_url : src ?? photo.photo_url}
              alt={`${AREA_LABEL[photo.area_type]}: ${VIEWS.find((v) => v.id === view)!.label.toLowerCase()}`}
              className={`h-full w-full object-contain ${photo.status === "PROCESSING" ? "opacity-40" : ""}`} />
          )}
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
            {classes.length ? (
              <ul aria-label="Clases detectadas" className="flex flex-wrap gap-1">
                {classes.map(([name, c]) => {
                  const on = active.includes(name);
                  return (
                    <li key={name}>
                      {/* leyenda e interruptor: en la vista "Máscaras" enciende o apaga cada clase */}
                      <button type="button" aria-pressed={on} disabled={view !== "overlay"}
                        onClick={() => setShown((prev) => {
                          const cur = prev ?? classes.map(([n]) => n);
                          return cur.includes(name) ? cur.filter((n) => n !== name) : [...cur, name];
                        })}
                        title={c.protected ? "Zona protegida: el render nunca la modifica" : `${c.count} detecciones`}
                        className={`flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${on || view !== "overlay" ? "border-outline bg-surface" : "border-outline/40 opacity-50"}`}>
                        <span className="h-2.5 w-2.5 rounded-full" style={{ background: `rgb(${c.color.join(",")})` }} aria-hidden />
                        {CLASS_LABEL[name] ?? name} {Math.round(c.max_score * 100)}%
                        {c.protected && <span className="material-symbols-outlined text-[13px]" aria-label="protegida">lock</span>}
                      </button>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="text-label font-normal text-on-surface-variant">
                {photo.detections.length ? "Procesada con la versión anterior: vuelve a procesarla para ver la confianza por clase." : "No se reconocieron elementos; revisa que la foto muestre el salón completo."}
              </p>
            )}
            {photo.set_table && (
              // DEC 06/11/2026: fotos base vacías como estándar (SRS §2.1, §2.3: "foto del salón vacía")
              <p role="note" className="mt-1 flex items-start gap-1 rounded-control bg-gold-soft/30 px-2 py-1 text-label font-normal text-gold-ink">
                <span className="material-symbols-outlined text-base" aria-hidden>info</span>
                <span><strong>Mesa montada (modo Reestilizar)</strong>: se detectaron vajilla, copas o centro de mesa. Para vestir la mesa sube también la foto de la zona vacía o con distribución base; con la mesa montada solo se reemplazan elementos y los centros de mesa pueden no tener espacio.</span>
              </p>
            )}
            {photo.disabled_classes.length > 0 && (
              <p className="mt-1 text-label font-normal text-on-surface-variant">Apagadas a mano: {photo.disabled_classes.map((n) => CLASS_LABEL[n] ?? n).join(", ")}</p>
            )}
            {isAdmin && (fixing ? (
              <Corrector photo={photo} locationId={locationId} onDone={() => { setFixing(false); setShown(null); onChange(); }} onCancel={() => setFixing(false)} />
            ) : (
              <button type="button" onClick={() => setFixing(true)} className="mt-2 text-label text-gold hover:underline">Corregir clases</button>
            ))}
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

// Dibuja la foto y encima, en su color, solo las clases encendidas (lee el id de cada pixel del mapa de etiquetas).
function MaskCanvas({ photoUrl, labelsUrl, classes, active }: { photoUrl: string; labelsUrl: string; classes: Record<string, MaskClass>; active: string[] }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [failed, setFailed] = useState(false);
  const key = active.join(",");

  useEffect(() => {
    const load = (url: string) => new Promise<HTMLImageElement>((ok, ko) => {
      const img = new Image();
      img.crossOrigin = "anonymous"; // URL firmada del almacenamiento (manda CORS): sin esto el canvas no se puede leer
      img.onload = () => ok(img);
      img.onerror = ko;
      img.src = url;
    });
    let cancelled = false;
    Promise.all([load(photoUrl), load(labelsUrl)]).then(([photo, labels]) => {
      const canvas = ref.current;
      if (cancelled || !canvas) return;
      const scale = Math.min(1, 900 / Math.max(photo.width, photo.height));
      canvas.width = Math.round(photo.width * scale);
      canvas.height = Math.round(photo.height * scale);
      const ctx = canvas.getContext("2d")!;
      ctx.drawImage(photo, 0, 0, canvas.width, canvas.height);
      const base = ctx.getImageData(0, 0, canvas.width, canvas.height);
      ctx.imageSmoothingEnabled = false; // los ids no se promedian
      ctx.drawImage(labels, 0, 0, canvas.width, canvas.height);
      const ids = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
      const color = new Map(key.split(",").filter(Boolean).map((n) => [classes[n]?.id, classes[n]?.color] as const));
      const px = base.data;
      for (let i = 0; i < px.length; i += 4) {
        const c = color.get(ids[i]);
        for (let k = 0; k < 3; k++) px[i + k] = c ? px[i + k] * 0.45 + c[k] * 0.55 : px[i + k] * 0.45;
      }
      ctx.putImageData(base, 0, 0);
    }).catch(() => setFailed(true));
    return () => { cancelled = true; };
  }, [photoUrl, labelsUrl, classes, key]);

  if (failed) return <p className="p-4 text-label text-on-surface-variant">No se pudo dibujar el mapa de clases.</p>;
  return <canvas ref={ref} role="img" aria-label={`Máscaras: ${active.map((n) => CLASS_LABEL[n] ?? n).join(", ") || "ninguna clase"}`} className="h-full w-full object-contain" />;
}

// DEC 06/11/2026 (extensión aprobada): el ADMIN apaga una clase mal detectada y vuelve a procesar la foto.
function Corrector({ photo, locationId, onDone, onCancel }: { photo: LocationPhoto; locationId: string; onDone: () => void; onCancel: () => void }) {
  const zone = [...new Set([...photo.searched, ...photo.disabled_classes])];
  const [off, setOff] = useState<string[]>(photo.disabled_classes);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function save() {
    setBusy(true);
    setError("");
    try {
      await api(`/locations/${locationId}/photos/${photo.id}/reprocess`, { method: "POST", body: JSON.stringify({ disabled_classes: off }) });
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo volver a procesar");
      setBusy(false);
    }
  }

  return (
    <fieldset className="mt-2 rounded-control border border-outline p-2">
      <legend className="px-1 text-label text-on-surface-variant">Clases que se buscan en esta foto</legend>
      <div className="grid grid-cols-2 gap-1">
        {zone.map((n) => (
          <label key={n} className="flex items-center gap-1.5 text-label font-normal">
            <input type="checkbox" checked={!off.includes(n)} onChange={(e) => setOff(e.target.checked ? off.filter((x) => x !== n) : [...off, n])} className="h-4 w-4 accent-gold" />
            {CLASS_LABEL[n] ?? n}
          </label>
        ))}
      </div>
      <p className="mt-1 text-label font-normal text-on-surface-variant">Apaga lo que se detectó por error (por ejemplo, &ldquo;esto no es una pista&rdquo;).</p>
      {error && <p role="alert" className="mt-1 rounded-control bg-error-bg px-2 py-1 text-label text-error">{error}</p>}
      <div className="mt-2 flex gap-2">
        <button type="button" onClick={save} disabled={busy} className="h-8 flex-1 rounded-control bg-gold text-label text-white hover:bg-gold-ink disabled:opacity-60">{busy ? "Enviando…" : "Volver a procesar"}</button>
        <button type="button" onClick={onCancel} className="h-8 rounded-control border border-outline px-2 text-label hover:bg-surface-low">Cancelar</button>
      </div>
    </fieldset>
  );
}

function UploadCard({ locationId, onUploaded }: { locationId: string; onUploaded: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const form = useRef<HTMLFormElement>(null);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    const body = new FormData(e.currentTarget);
    const file = body.get("file");
    const tooBig = file instanceof File ? photoSizeError(file.size) : null;
    if (tooBig) {
      setError(tooBig);
      return;
    }
    setBusy(true);
    try {
      await api(`/locations/${locationId}/photos`, { method: "POST", body });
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
          Foto de la zona <strong>vacía o con distribución base</strong>: por ejemplo, las mesas con su mantel liso y las sillas
          puestas, sin vajilla ni centros de mesa; la pista despejada; la entrada sin arreglos. JPEG, PNG, WebP o HEIC; máx. 25 MB;
          lado corto de al menos 1024 px.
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
