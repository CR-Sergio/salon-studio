"use client";

import { useEffect, useRef, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { PhotoBank } from "@/components/PhotoBank";
import { usePortal } from "@/components/PortalContext";
import { api, type Location } from "@/lib/api";
import { changedFields } from "@/lib/changes";

// Recintos · SRS §4 LOCATIONS (name, address, geo_coordinates PostGIS) · Operativo §5 Fase A "Alta de salones".
// Base visual: mockup A09. Fotos base por zona: Fase 2 · Sprint 5 (PhotoBank). Croquis: Fase 4.
export default function LocationsPage() {
  const { locations, reloadLocations, isAdmin, activeLocationId } = usePortal();
  const [editing, setEditing] = useState<Location | "new" | null>(null);
  const [photosOf, setPhotosOf] = useState("");
  const photoLocation = locations.find((l) => l.id === photosOf) ?? locations.find((l) => l.id === activeLocationId) ?? locations[0];

  return (
    <main className="flex-1 overflow-y-auto bg-background px-4 pb-10 pt-6 md:px-8">
      <div className="flex flex-wrap items-start justify-between gap-6 border-b border-outline/60 pb-5">
        <div>
          <h1 className="font-display text-[32px] leading-10 md:text-[40px] md:leading-[48px] text-on-surface">Recintos y zonas</h1>
          <p className="mt-1 max-w-2xl text-on-surface-variant">
            Salones y jardines administrados, con las fotos base de cada zona para la ambientación con IA.
          </p>
        </div>
        {isAdmin && (
          <button type="button" onClick={() => setEditing("new")} className="flex h-10 items-center gap-2 rounded-full bg-gold px-4 font-medium text-white shadow-card hover:bg-gold-ink">
            <span className="material-symbols-outlined text-lg" aria-hidden>add_circle</span>
            Registrar espacio
          </button>
        )}
      </div>

      <div className="my-5 flex items-center gap-2">
        <h2 className="text-card">Espacios registrados</h2>
        <span className="rounded-full bg-surface-high px-2.5 py-0.5 text-label text-on-surface-variant">{locations.length} recintos</span>
      </div>

      {locations.length === 0 ? (
        <div className="rounded-card border border-dashed border-outline bg-surface p-10 text-center">
          <span className="material-symbols-outlined text-4xl text-on-surface-variant" aria-hidden>apartment</span>
          <p className="mt-2 font-medium">Aún no hay recintos</p>
          {isAdmin && <p className="text-on-surface-variant">Empieza con «Registrar espacio».</p>}
        </div>
      ) : (
        <div className="grid grid-cols-[repeat(auto-fill,minmax(260px,1fr))] gap-5">
          {locations.map((loc) => (
            <article key={loc.id} className="flex flex-col rounded-card border border-outline bg-surface p-5 shadow-card">
              <div className="mb-4 flex h-32 items-center justify-center rounded-control bg-gold-soft/40 text-gold-ink dark:bg-gold-soft" aria-hidden>
                <span className="material-symbols-outlined text-5xl">apartment</span>
              </div>
              <h3 className="text-card text-on-surface">{loc.name}</h3>
              <p className="mt-1 text-on-surface-variant">{loc.address || "Sin dirección"}</p>
              {/* A09: superficie y aforos */}
              <dl className="mt-3 grid flex-1 grid-cols-2 gap-2 border-t border-outline/60 pt-3 text-on-surface-variant">
                <div>
                  <dt className="text-label">Superficie</dt>
                  <dd className="font-medium text-on-surface">
                    {loc.area_m2 ? `${Number(loc.area_m2)} m²` : "—"}
                    {loc.length_m && loc.width_m && <span className="block text-label font-medium text-on-surface-variant">{Number(loc.length_m)} m × {Number(loc.width_m)} m</span>}
                  </dd>
                </div>
                <div>
                  <dt className="text-label">Aforo</dt>
                  <dd className="font-medium text-on-surface">
                    <span className="whitespace-nowrap">{loc.banquet_capacity ?? "—"} banq</span> · <span className="whitespace-nowrap">{loc.cocktail_capacity ?? "—"} cóctel</span>
                  </dd>
                </div>
              </dl>
              <div className="mt-3 flex items-center justify-between border-t border-outline/60 pt-3 text-label">
                {loc.lat !== null && loc.lng !== null ? (
                  <a
                    href={`https://www.openstreetmap.org/?mlat=${loc.lat}&mlon=${loc.lng}#map=17/${loc.lat}/${loc.lng}`}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 text-gold-ink hover:underline"
                  >
                    <span className="material-symbols-outlined text-base" aria-hidden>pin_drop</span>
                    {loc.lat.toFixed(4)}, {loc.lng.toFixed(4)}
                  </a>
                ) : (
                  <span className="text-on-surface-variant">Sin coordenadas</span>
                )}
                {isAdmin && (
                  <button type="button" onClick={() => setEditing(loc)} className="rounded-control px-2 py-1 font-medium hover:bg-surface-low" aria-label={`Editar ${loc.name}`}>
                    Editar
                  </button>
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      {photoLocation && (
        <>
          {locations.length > 1 && (
            <label className="mt-8 flex items-center gap-2">
              <span className="whitespace-nowrap text-label text-on-surface-variant">Fotos del recinto</span>
              <select value={photoLocation.id} onChange={(e) => setPhotosOf(e.target.value)} className={`${inputCls} max-w-xs`}>
                {locations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
              </select>
            </label>
          )}
          <PhotoBank key={photoLocation.id} locationId={photoLocation.id} />
        </>
      )}

      <LocationDialog
        location={editing}
        onClose={() => setEditing(null)}
        onSaved={() => {
          setEditing(null);
          reloadLocations();
        }}
      />
    </main>
  );
}

function LocationDialog({ location, onClose, onSaved }: { location: Location | "new" | null; onClose: () => void; onSaved: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const existing = location && location !== "new" ? location : null;

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (location && !d.open) {
      setError("");
      d.showModal();
    }
    if (!location && d.open) d.close();
  }, [location]);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const num = (k: string) => (String(f.get(k) ?? "").trim() === "" ? null : Number(f.get(k)));
    const dec = (k: string) => String(f.get(k) ?? "").trim() || null; // decimales como texto, sin redondeo de float
    const body = {
      name: String(f.get("name")).trim(),
      address: String(f.get("address") ?? "").trim() || null,
      lat: num("lat"),
      lng: num("lng"),
      banquet_capacity: num("banquet_capacity"),
      cocktail_capacity: num("cocktail_capacity"),
      area_m2: dec("area_m2"),
      length_m: dec("length_m"),
      width_m: dec("width_m"),
    };
    const patch = existing && changedFields(body, existing);
    // El punto del mapa es un solo dato: la API pide latitud y longitud juntas
    if (patch && ("lat" in patch || "lng" in patch)) Object.assign(patch, { lat: body.lat, lng: body.lng });
    setBusy(true);
    setError("");
    try {
      await api(existing ? `/locations/${existing.id}` : "/locations", {
        method: existing ? "PATCH" : "POST",
        body: JSON.stringify(patch ?? body),
      });
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo guardar");
    } finally {
      setBusy(false);
    }
  }

  const label = (text: string, el: React.ReactNode, span = "") => (
    <label className={`block space-y-1 ${span}`}>
      <span className="text-label text-on-surface-variant">{text}</span>
      {el}
    </label>
  );

  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="loc-title" className="w-[calc(100%-2rem)] max-w-lg rounded-card border border-outline bg-surface p-0 shadow-card backdrop:bg-black/50">
      {location && (
        <form key={existing?.id ?? "new"} onSubmit={onSubmit} className="space-y-5 p-6">
          <div className="flex items-start justify-between">
            <h2 id="loc-title" className="font-display text-2xl">{existing ? "Editar recinto" : "Registrar espacio"}</h2>
            <button type="button" onClick={onClose} aria-label="Cerrar" className="rounded-control p-2 hover:bg-surface-low">
              <span className="material-symbols-outlined" aria-hidden>close</span>
            </button>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            {label("Nombre *", <input name="name" required maxLength={200} defaultValue={existing?.name} className={inputCls} />, "sm:col-span-2")}
            {label("Dirección", <input name="address" defaultValue={existing?.address ?? ""} className={inputCls} />, "sm:col-span-2")}
            {label("Latitud", <input name="lat" type="number" step="any" min={-90} max={90} defaultValue={existing?.lat ?? ""} className={inputCls} />)}
            {label("Longitud", <input name="lng" type="number" step="any" min={-180} max={180} defaultValue={existing?.lng ?? ""} className={inputCls} />)}
            <p className="sm:col-span-2 text-label text-on-surface-variant">Latitud y longitud van juntas (por ejemplo 25.6714, -100.3093). Se guardan en PostGIS.</p>
            {label("Aforo de banquete (personas)", <input name="banquet_capacity" type="number" min={0} step={1} defaultValue={existing?.banquet_capacity ?? ""} className={inputCls} />)}
            {label("Aforo de cóctel (personas)", <input name="cocktail_capacity" type="number" min={0} step={1} defaultValue={existing?.cocktail_capacity ?? ""} className={inputCls} />)}
            {label("Superficie (m²)", <input name="area_m2" type="number" min={0} step="0.01" defaultValue={existing?.area_m2 ?? ""} className={inputCls} />, "sm:col-span-2")}
            {label("Largo (m)", <input name="length_m" type="number" min={0} step="0.01" defaultValue={existing?.length_m ?? ""} className={inputCls} />)}
            {label("Ancho (m)", <input name="width_m" type="number" min={0} step="0.01" defaultValue={existing?.width_m ?? ""} className={inputCls} />)}
          </div>
          {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
          <div className="flex justify-end gap-3">
            <button type="button" onClick={onClose} className="h-10 rounded-full border border-outline px-4 font-medium hover:bg-surface-low">Cancelar</button>
            <button disabled={busy} className="h-10 rounded-full bg-gold px-5 font-medium text-white hover:bg-gold-ink disabled:opacity-60">
              {busy ? "Guardando…" : "Guardar"}
            </button>
          </div>
        </form>
      )}
    </dialog>
  );
}
