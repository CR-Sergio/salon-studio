"use client";

import { useCallback, useEffect, useState } from "react";
import { inputCls } from "@/components/LeadForm";
import { PROVIDER_LABEL, api, type AiJob, type AiOverview, type AiProvider, type LlmSettings, type ProviderStatus } from "@/lib/api";
import { dateTime } from "@/lib/format";

// Panel "Procesamiento IA" (DEC 06/11/2026, P-22): proveedor global, prueba de conexión obligatoria antes de activar,
// credenciales de la nube enmascaradas, respaldo automático, estado, métricas, benchmark e historial.
const KIND_LABEL: Record<string, string> = {
  PREPROCESS: "Pre-proceso de fotos", RENDER_PREVIEW: "Render vista previa", RENDER_HIGH: "Render alta calidad", TEST: "Prueba de conexión",
  EMBED_ITEM: "Muestra de textura del catálogo",
};
const SCOPE_LABEL: Record<string, string> = {
  GLOBAL: "Proveedor de IA de todos los salones", FALLBACK: "Respaldo automático", LLM: "Modelo del bot de WhatsApp",
  "CREDENTIALS:CLOUD_RUNPOD": "Credenciales de RunPod", "CREDENTIALS:LLM_CLOUD": "Credenciales del modelo en la nube",
};
const VALUE_LABEL: Record<string, string> = {
  ...PROVIDER_LABEL, LOCAL: "Local", CLOUD: "Nube", GLOBAL: "El de todos", True: "Activado", False: "Desactivado",
};
const scopeLabel = (scope: string) => (scope.startsWith("TENANT:") ? `Proveedor de IA de ${scope.slice(7)}` : SCOPE_LABEL[scope] ?? scope);
const valueLabel = (v: string | null) => (v === null ? "—" : VALUE_LABEL[v] ?? v);
const sec = (ms?: number | null) => (ms == null ? "—" : `${(ms / 1000).toFixed(2)} s`);
const when = (iso?: string | null) => (iso ? dateTime(iso) : "—");

const TEST_LIMIT_MS = 3 * 60_000;
const TEST_TIMEOUT =
  "La prueba lleva 3 minutos sin respuesta. Revisa que el servicio de IA esté encendido. Si termina después, verás el resultado en «Última prueba» al recargar la página.";

async function waitJob(id: string, limitMs = Infinity): Promise<AiJob> {
  const deadline = Date.now() + limitMs;
  for (;;) {
    const job = await api<AiJob>(`/platform/ai/jobs/${id}`);
    if (job.status === "DONE" || job.status === "FAILED") return job;
    if (Date.now() >= deadline) return { ...job, status: "FAILED", error: TEST_TIMEOUT };
    await new Promise((r) => setTimeout(r, 1500));
  }
}

export default function AiPanelPage() {
  const [data, setData] = useState<AiOverview | null>(null);
  const [status, setStatus] = useState<ProviderStatus[]>([]);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<AiOverview>("/platform/ai").then(setData).catch((e) => setError(e.message));
    api<{ providers: ProviderStatus[] }>("/platform/ai/status").then((r) => setStatus(r.providers)).catch(() => setStatus([]));
  }, []);
  useEffect(load, [load]);

  async function act(fn: () => Promise<unknown>) {
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo completar");
    }
    load();
  }

  if (!data) return <p className="text-on-surface-variant">{error || "Cargando…"}</p>;

  return (
    <>
      <div className="border-b border-outline/60 pb-5">
        <h1 className="font-display text-[32px] leading-10">Procesamiento IA</h1>
        <p className="mt-1 text-on-surface-variant">
          Dónde corre la IA de todos los salones. El cambio aplica a los trabajos nuevos; los que ya están en curso terminan en su proveedor.
        </p>
      </div>
      {error && <p role="alert" className="mt-4 rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}

      <div className="mt-6 grid gap-5 md:grid-cols-2">
        {data.providers.map((p) => (
          <ProviderCard key={p.name} provider={p} active={data.active_provider === p.name} live={status.find((s) => s.name === p.name)}
            onActivate={() => act(() => api("/platform/ai/active", { method: "PUT", body: JSON.stringify({ provider: p.name }) }))}
            onChanged={load} />
        ))}
      </div>

      <label className="mt-5 flex items-center gap-3 rounded-card border border-outline bg-surface p-4 shadow-card">
        <input type="checkbox" checked={data.fallback_enabled} className="h-5 w-5 accent-gold"
          onChange={(e) => act(() => api("/platform/ai/fallback", { method: "PUT", body: JSON.stringify({ enabled: e.target.checked }) }))} />
        <span>
          <span className="font-semibold">Respaldo automático</span>
          <span className="block text-on-surface-variant">Si el proveedor activo falla, el trabajo se reintenta en el otro (solo si ya pasó su prueba de conexión).</span>
        </span>
      </label>

      <LlmCard llm={data.llm} onChanged={load} />
      <Metrics data={data} />
      <Benchmark active={data.active_provider} onDone={load} />

      <section className="mt-6 rounded-card border border-outline bg-surface p-5 shadow-card">
        <h2 className="text-card">Historial de cambios</h2>
        {data.history.length === 0 ? <p className="mt-2 text-on-surface-variant">Sin cambios todavía.</p> : (
          <div className="mt-3 overflow-x-auto"><table className="w-full min-w-[640px] text-left">
            <thead className="text-label text-on-surface-variant"><tr><th className="py-2">Fecha</th><th>Quién</th><th>Qué</th><th>Antes</th><th>Después</th></tr></thead>
            <tbody>
              {data.history.map((h, i) => (
                <tr key={i} className="border-t border-outline/50">
                  <td className="py-2">{when(h.at)}</td><td>{h.user ?? "—"}</td><td>{scopeLabel(h.scope)}</td><td>{valueLabel(h.from)}</td><td>{valueLabel(h.to)}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
        )}
      </section>
    </>
  );
}

function ProviderCard({ provider: p, active, live, onActivate, onChanged }: {
  provider: AiOverview["providers"][number]; active: boolean; live?: ProviderStatus; onActivate: () => void; onChanged: () => void;
}) {
  const [testing, setTesting] = useState(false);
  const [result, setResult] = useState<AiJob | null>(null);
  const [credError, setCredError] = useState("");

  async function test() {
    setTesting(true);
    setResult(null);
    try {
      const job = await api<AiJob>(`/platform/ai/providers/${p.name}/test`, { method: "POST" });
      setResult(await waitJob(job.id, TEST_LIMIT_MS));
    } catch (e) {
      setResult({ status: "FAILED", error: e instanceof Error ? e.message : "Error" } as AiJob);
    }
    setTesting(false);
    onChanged();
  }

  async function saveCredentials(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget; // después del await React ya no lo conserva
    const f = new FormData(form);
    setCredError("");
    try {
      await api(`/platform/ai/providers/${p.name}/credentials`, { method: "PUT", body: JSON.stringify({ api_key: f.get("api_key"), endpoint_id: f.get("endpoint_id") }) });
      form.reset();
      onChanged();
    } catch (err) {
      setCredError(err instanceof Error ? err.message : "No se pudieron guardar");
    }
  }

  const last = p.last_test;
  return (
    <article className={`rounded-card border bg-surface p-5 shadow-card ${active ? "border-gold ring-1 ring-gold" : "border-outline"}`}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-card">{PROVIDER_LABEL[p.name]}</h2>
          <p className="text-label font-normal text-on-surface-variant">
            {live ? (live.online ? `En línea · ${live.gpu ?? "sin GPU"}${live.vram_mb ? ` · VRAM ${live.vram_free_mb ?? "?"}/${live.vram_mb} MB libres` : ""}${live.warm_workers != null ? ` · ${live.warm_workers} workers tibios` : ""}` : `Fuera de línea${live.error ? ` · ${live.error}` : ""}`) : "Consultando estado…"}
          </p>
        </div>
        {active ? (
          <span className="rounded-full bg-gold/10 px-2.5 py-1 text-label text-gold">Activo</span>
        ) : (
          <button type="button" onClick={onActivate} disabled={!p.tested} title={p.tested ? undefined : "Primero pasa la prueba de conexión"}
            className="h-9 rounded-control bg-gold px-3 font-semibold text-white hover:bg-gold-ink disabled:cursor-not-allowed disabled:opacity-50">
            Activar
          </button>
        )}
      </div>

      <dl className="mt-4 grid grid-cols-2 gap-2 border-t border-outline/60 pt-3 text-on-surface-variant">
        <div><dt className="text-label">Última prueba</dt><dd className="text-on-surface">{last.at && (p.tested || !last.ok) ? `${when(last.at)} · ${last.ok ? "OK" : "Falló"}` : "Sin probar"}</dd></div>
        <div><dt className="text-label">Resultado</dt><dd className="text-on-surface">{last.detail?.error ?? (last.detail?.gpu ? `${last.detail.gpu} · ${sec(last.detail.duration_ms)}` : "—")}</dd></div>
        {p.requires_credentials && <div className="col-span-2"><dt className="text-label">Credenciales</dt><dd className="text-on-surface">{p.credentials_hint ?? "Sin capturar"}</dd></div>}
      </dl>

      {p.requires_credentials && (
        <form onSubmit={saveCredentials} className="mt-4 grid gap-3 border-t border-outline/60 pt-3 sm:grid-cols-2">
          <label className="space-y-1"><span className="text-label text-on-surface-variant">API key de RunPod</span>
            <input name="api_key" type="password" required minLength={10} autoComplete="off" className={inputCls} /></label>
          <label className="space-y-1"><span className="text-label text-on-surface-variant">Endpoint ID</span>
            <input name="endpoint_id" required autoComplete="off" className={inputCls} /></label>
          <p className="text-label font-normal text-on-surface-variant sm:col-span-2">Se guardan cifradas y nunca se vuelven a mostrar completas. Al cambiarlas, los renders vuelven a Local hasta que pases la prueba y lo actives otra vez.</p>
          {credError && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error sm:col-span-2">{credError}</p>}
          <button className="h-9 sm:col-span-2 rounded-control border border-outline font-semibold hover:bg-surface-low">Guardar credenciales</button>
        </form>
      )}

      <div className="mt-4 flex items-center gap-3 border-t border-outline/60 pt-3">
        <button type="button" onClick={test} disabled={testing || (p.requires_credentials && !p.configured)}
          className="flex h-9 items-center gap-1.5 rounded-control border border-outline px-3 font-semibold hover:bg-surface-low disabled:opacity-50">
          <span className={`material-symbols-outlined text-lg ${testing ? "animate-spin" : ""}`} aria-hidden>{testing ? "sync" : "network_check"}</span>
          {testing ? "Probando…" : "Probar conexión"}
        </button>
        {result && (
          <p role="status" className={result.status === "DONE" ? "text-success" : "text-error"}>
            {result.status === "DONE" ? `OK · ${String(result.result?.gpu ?? "")} · ${sec(result.duration_ms)}` : `Error: ${result.error}`}
          </p>
        )}
      </div>
    </article>
  );
}

// P-40 (Sprint 10): el modelo de lenguaje del bot. LOCAL = Ollama (4B en GPU, 2B en CPU mientras hay render);
// NUBE = cualquier servicio compatible con OpenAI (solo la interfaz). Activar la nube exige una prueba exitosa.
function LlmCard({ llm, onChanged }: { llm: LlmSettings; onChanged: () => void }) {
  const [busy, setBusy] = useState("");
  const [result, setResult] = useState<{ ok: boolean; detail: string } | null>(null);
  const [error, setError] = useState("");

  async function run(key: string, fn: () => Promise<unknown>) {
    setBusy(key);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo completar");
    }
    setBusy("");
    onChanged();
  }

  const test = (provider: "LOCAL" | "CLOUD") => run(`test-${provider}`, async () => {
    setResult(null);
    setResult(await api<{ ok: boolean; detail: string }>("/platform/ai/llm/test", { method: "POST", body: JSON.stringify({ provider }) }));
  });
  const activate = (provider: "LOCAL" | "CLOUD") =>
    run(`active-${provider}`, () => api("/platform/ai/llm/active", { method: "PUT", body: JSON.stringify({ provider }) }));

  function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    run("save", async () => {
      await api("/platform/ai/llm/cloud", { method: "PUT", body: JSON.stringify({ url: f.get("url"), model: f.get("model"), api_key: f.get("api_key") }) });
      form.reset();
    });
  }

  const options = [
    { code: "LOCAL" as const, title: "Local · Ollama", text: "Qwen3.5 4B en la GPU; 2B en CPU mientras hay un render (no le quita VRAM). Gratis." },
    { code: "CLOUD" as const, title: "Nube · compatible con OpenAI", text: llm.cloud_model ? `${llm.cloud_model} · ${llm.cloud_url} · ${llm.credentials_hint ?? ""}` : "Sin conexión guardada" },
  ];
  return (
    <section className="mt-6 rounded-card border border-outline bg-surface p-5 shadow-card" aria-labelledby="llm-title">
      <h2 id="llm-title" className="text-card">Modelo de lenguaje del bot de WhatsApp</h2>
      <p className="text-on-surface-variant">Contesta las dudas con la base de conocimiento de cada salón. Precios, fechas y apartados no los decide el modelo.</p>
      {error && <p role="alert" className="mt-3 rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        {options.map((o) => {
          const active = llm.provider === o.code;
          const canActivate = o.code === "LOCAL" || !!llm.last_test_ok;
          return (
            <article key={o.code} className={`rounded-card border p-4 ${active ? "border-gold ring-1 ring-gold" : "border-outline"}`}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h3 className="font-semibold">{o.title}</h3>
                  <p className="text-label font-normal text-on-surface-variant">{o.text}</p>
                  {o.code === "CLOUD" && llm.last_test_ok != null && (
                    <p className={`text-label font-normal ${llm.last_test_ok ? "text-success" : "text-error"}`}>Última prueba: {llm.last_test_detail}</p>
                  )}
                </div>
                {active ? <span className="rounded-full bg-gold/10 px-2.5 py-1 text-label text-gold">Activo</span> : (
                  <button type="button" onClick={() => activate(o.code)} disabled={!canActivate || !!busy}
                    title={canActivate ? undefined : "Primero pasa la prueba"}
                    className="h-9 rounded-control bg-gold px-3 font-semibold text-white hover:bg-gold-ink disabled:cursor-not-allowed disabled:opacity-50">Activar</button>
                )}
              </div>
              <button type="button" onClick={() => test(o.code)} disabled={!!busy || (o.code === "CLOUD" && !llm.cloud_model)}
                className="mt-3 flex h-9 items-center gap-1.5 rounded-control border border-outline px-3 font-semibold hover:bg-surface-low disabled:opacity-50">
                <span className={`material-symbols-outlined text-lg ${busy === `test-${o.code}` ? "animate-spin" : ""}`} aria-hidden>
                  {busy === `test-${o.code}` ? "sync" : "network_check"}</span>
                {busy === `test-${o.code}` ? "Probando…" : "Probar"}
              </button>
            </article>
          );
        })}
      </div>
      {result && <p role="status" className={`mt-3 ${result.ok ? "text-success" : "text-error"}`}>{result.ok ? "OK · " : "Error · "}{result.detail}</p>}
      <form onSubmit={save} className="mt-4 grid gap-3 border-t border-outline/60 pt-4 md:grid-cols-3">
        <label className="space-y-1"><span className="text-label text-on-surface-variant">URL base (https)</span>
          <input name="url" type="url" required pattern="https://.*" placeholder="https://…/v1" autoComplete="off" className={inputCls} /></label>
        <label className="space-y-1"><span className="text-label text-on-surface-variant">Modelo</span>
          <input name="model" required autoComplete="off" className={inputCls} /></label>
        <label className="space-y-1"><span className="text-label text-on-surface-variant">API key</span>
          <input name="api_key" type="password" required minLength={20} autoComplete="off" className={inputCls} /></label>
        <p className="text-label font-normal text-on-surface-variant md:col-span-3">La llave se guarda cifrada y no se vuelve a mostrar. Cambiar la conexión regresa el bot a Local hasta que la pruebes.</p>
        <button disabled={!!busy} className="h-9 rounded-control border border-outline font-semibold hover:bg-surface-low md:col-span-3">Guardar conexión de la nube</button>
      </form>
    </section>
  );
}

function Metrics({ data }: { data: AiOverview }) {
  const target = data.preview_target_ms;
  return (
    <section className="mt-6 rounded-card border border-outline bg-surface p-5 shadow-card">
      <h2 className="text-card">Tiempos reales por proveedor</h2>
      <p className="text-on-surface-variant">
        Meta del render de vista previa: p95 menor a {sec(target)}. Queda <strong>pendiente</strong> hasta medirla con renders reales en un proveedor capaz.
      </p>
      {data.metrics.length === 0 ? <p className="mt-3 text-on-surface-variant">Aún no hay trabajos terminados.</p> : (
        <div className="mt-3 overflow-x-auto"><table className="w-full min-w-[640px] text-left tabular-nums">
          <thead className="text-label text-on-surface-variant"><tr><th className="py-2">Proveedor</th><th>Trabajo</th><th>Cantidad</th><th>Promedio</th><th>p50</th><th>p95</th></tr></thead>
          <tbody>
            {data.metrics.map((m) => {
              const render = m.kind === "RENDER_PREVIEW";
              return (
                <tr key={`${m.provider}-${m.kind}`} className="border-t border-outline/50">
                  <td className="py-2">{PROVIDER_LABEL[m.provider]}</td><td>{KIND_LABEL[m.kind] ?? m.kind}</td><td>{m.count}</td>
                  <td>{sec(m.avg_ms)}</td><td>{sec(m.p50_ms)}</td>
                  <td className={render ? (m.p95_ms < target ? "text-success" : "text-error") : ""}>{sec(m.p95_ms)}</td>
                </tr>
              );
            })}
          </tbody>
        </table></div>
      )}
    </section>
  );
}

function Benchmark({ active, onDone }: { active: AiProvider; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState<AiJob | null>(null);
  const [error, setError] = useState("");

  async function run(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    setJob(null);
    try {
      const started = await api<AiJob>("/platform/ai/benchmark", { method: "POST", body: JSON.stringify({ provider: f.get("provider"), n: Number(f.get("n")) }) });
      setJob(await waitJob(started.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo correr");
    }
    setBusy(false);
    onDone();
  }

  const r = job?.result as { stage?: string; n?: number; p50_ms?: number; p95_ms?: number; target_ms?: number; meets_target?: boolean | null; render_available?: boolean } | null;
  return (
    <section className="mt-6 rounded-card border border-outline bg-surface p-5 shadow-card">
      <h2 className="text-card">Benchmark</h2>
      <form onSubmit={run} className="mt-3 flex flex-wrap items-end gap-3">
        <label className="space-y-1"><span className="text-label text-on-surface-variant">Proveedor</span>
          <select name="provider" defaultValue={active} className={inputCls}>
            {(Object.keys(PROVIDER_LABEL) as AiProvider[]).map((p) => <option key={p} value={p}>{PROVIDER_LABEL[p]}</option>)}
          </select></label>
        <label className="space-y-1"><span className="text-label text-on-surface-variant">Corridas</span>
          <input name="n" type="number" min={1} max={200} defaultValue={50} className={`${inputCls} w-28`} /></label>
        <button disabled={busy} className="h-touch md:h-10 rounded-control bg-gold px-4 font-semibold text-white hover:bg-gold-ink disabled:opacity-60">{busy ? "Corriendo…" : "Correr benchmark"}</button>
      </form>
      {error && <p role="alert" className="mt-3 rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
      {job?.status === "FAILED" && <p role="alert" className="mt-3 text-error">Falló: {job.error}</p>}
      {r && (
        <div role="status" className="mt-4 space-y-1">
          <p className="tabular-nums">{r.n} corridas · p50 {sec(r.p50_ms)} · p95 {sec(r.p95_ms)}</p>
          {r.render_available === false ? (
            <p className="text-on-surface-variant">Se midió el pre-proceso de fotos ({r.stage}): el render aún no está disponible. La meta de render menor a {sec(r.target_ms)} sigue pendiente.</p>
          ) : (
            <p className={r.meets_target ? "text-success" : "text-error"}>{r.meets_target ? "Cumple" : "No cumple"} la meta: p95 menor a {sec(r.target_ms)}.</p>
          )}
        </div>
      )}
    </section>
  );
}
