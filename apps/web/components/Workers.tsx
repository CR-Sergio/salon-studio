"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useConfirm } from "./ConfirmDialog";
import { inputCls } from "./LeadForm";

type Worker = { id: string; full_name: string; email: string };
const reason = (e: unknown) => (e instanceof Error ? e.message : "No se pudo guardar. Inténtalo de nuevo.");

const focusOnOpen = (el: HTMLInputElement | null) => el?.focus();

// MrM 24/12/2026: cuentas para el iPad de la puerta. Las administra el salón y se guardan al momento, como los cupones.
export function Workers() {
  const [workers, setWorkers] = useState<Worker[] | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirm, confirmDialog] = useConfirm();
  const load = useCallback(() => api<Worker[]>("/users/workers").then(setWorkers).catch((e) => setError(reason(e))), []);
  useEffect(() => { void load(); }, [load]);

  async function run(method: string, path: string, done: string, body?: object): Promise<boolean> {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api(`/users/workers${path}`, { method, ...(body && { body: JSON.stringify(body) }) });
      setNotice(done);
      await load();
      return true;
    } catch (e) {
      setError(reason(e));
      if (e instanceof ApiError && e.status === 404) await load(); // otra persona ya lo quitó
      return false;
    } finally {
      setBusy(false);
    }
  }

  const notices = useRef<HTMLDivElement>(null); // el formulario de alta va debajo de la lista
  useEffect(() => { if (error || notice) notices.current?.scrollIntoView({ block: "nearest" }); }, [error, notice]);
  const list = useRef<HTMLUListElement>(null);
  const close = (w: Worker) => {
    setEditing(null);
    requestAnimationFrame(() => document.getElementById(`editar-${w.id}`)?.focus());
  };

  async function create(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const body = Object.fromEntries(new FormData(form));
    if (await run("POST", "", `${body.full_name} ya puede entrar a la app de recepción.`, body)) form.reset();
  }

  async function update(e: React.FormEvent<HTMLFormElement>, w: Worker) {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    // solo lo que cambió: lo demás pudo cambiarlo otra persona mientras tanto
    const body = Object.fromEntries(Object.entries(form).filter(([k, v]) => v.trim() && v !== w[k as keyof Worker]));
    if (!Object.keys(body).length || (await run("PATCH", `/${w.id}`, "Trabajador guardado.", body))) close(w);
  }

  async function remove(w: Worker) {
    if (await confirm({ title: "Quitar trabajador", message: `${w.full_name} ya no podrá entrar a la app de recepción. Las entradas que registró se conservan.`, confirmLabel: "Quitar" }))
      await run("DELETE", `/${w.id}`, `${w.full_name} ya no tiene acceso.`);
    list.current?.focus();
  }

  const fields = (w?: Worker) => (
    <>
      <label className="space-y-1"><span className="text-label text-on-surface-variant">Nombre</span>
        <input name="full_name" ref={w && focusOnOpen} required pattern=".*\S.*" title="Escribe un nombre" maxLength={200} defaultValue={w?.full_name} className={inputCls} /></label>
      <label className="space-y-1"><span className="text-label text-on-surface-variant">Correo para entrar</span>
        <input name="email" type="email" required maxLength={255} defaultValue={w?.email} autoComplete="off" className={inputCls} /></label>
      <label className="space-y-1"><span className="text-label text-on-surface-variant">{w ? "Contraseña nueva (opcional)" : "Contraseña (mínimo 8)"}</span>
        <input name="password" type="password" required={!w} minLength={8} maxLength={72} autoComplete="new-password" className={inputCls} /></label>
    </>
  );
  const button = "h-10 rounded-control border border-outline bg-surface px-4 font-semibold hover:bg-surface-low disabled:opacity-60";

  return (
    <section className="rounded-card border border-outline bg-surface p-6 shadow-card" aria-label="Trabajadores de recepción">
      <h2 className="text-xl font-bold">Trabajadores de recepción</h2>
      <p className="mb-4 text-on-surface-variant">Cuentas para el iPad o teléfono de la puerta. Solo ven el evento del día (y el de la noche anterior), leen los pases y registran o anulan entradas. No ocupan usuarios de tu plan.</p>
      <div ref={notices} className="scroll-mt-4">
      {error && <p role="alert" className="mb-3 rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
      {notice && <p role="status" className="mb-3 rounded-control bg-success-bg px-3 py-2 text-success">{notice}</p>}
      </div>
      <ul ref={list} tabIndex={-1} aria-label="Trabajadores" className="space-y-2 outline-none">
        {workers?.map((w) => (
          <li key={w.id} data-testid="trabajador" className="rounded-control border border-outline/70 p-3">
            {editing === w.id ? (
              <form onSubmit={(e) => update(e, w)} className="grid gap-3 md:grid-cols-3">
                {fields(w)}
                <p className="text-label font-normal text-on-surface-variant md:col-span-3">Si cambias el correo o la contraseña, hay que volver a entrar en los iPads que usan esta cuenta.</p>
                <div className="flex gap-2 md:col-span-3">
                  <button type="submit" disabled={busy} className="h-10 rounded-control bg-gold px-4 font-semibold text-white hover:bg-gold-ink disabled:opacity-60">Guardar trabajador</button>
                  <button type="button" onClick={() => close(w)} className={button}>Cancelar</button>
                </div>
              </form>
            ) : (
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="break-words font-semibold">{w.full_name}</p>
                  <p className="break-all text-label font-normal text-on-surface-variant">{w.email}</p>
                </div>
                <div className="flex gap-2">
                  <button type="button" id={`editar-${w.id}`} onClick={() => setEditing(w.id)} aria-label={`Editar a ${w.full_name}`} className={button}>Editar</button>
                  <button type="button" disabled={busy} onClick={() => remove(w)} aria-label={`Quitar a ${w.full_name}`} className={`${button} text-error`}>Quitar</button>
                </div>
              </div>
            )}
          </li>
        ))}
        {workers?.length === 0 && <li className="text-on-surface-variant">Todavía no hay trabajadores.</li>}
      </ul>
      <form onSubmit={create} aria-label="Agregar trabajador" className="mt-4 grid gap-3 rounded-card bg-surface-low p-4 md:grid-cols-3">
        {fields()}
        <button type="submit" disabled={busy} className="h-10 rounded-control bg-gold font-semibold text-white hover:bg-gold-ink disabled:opacity-60 md:col-span-3">Agregar trabajador</button>
      </form>
      {confirmDialog}
    </section>
  );
}
