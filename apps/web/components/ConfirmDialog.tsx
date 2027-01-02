"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";

// Confirmación dentro de la app (reemplaza window.confirm: nombre accesible, sin bloquear la página). Mismo <dialog> que NewLeadDialog.
export interface ConfirmOptions {
  title: string; // nombre accesible del diálogo ("Archivar lead")
  message: string;
  confirmLabel: string; // texto del botón que acepta ("Archivar")
}

type Pending = ConfirmOptions & { resolve: (ok: boolean) => void };

// const [confirm, confirmDialog] = useConfirm(); … if (!(await confirm({ … }))) return; … y {confirmDialog} en el JSX
export function useConfirm() {
  const [pending, setPending] = useState<Pending | null>(null);
  const confirm = useCallback((o: ConfirmOptions) => new Promise<boolean>((resolve) => setPending({ ...o, resolve })), []);
  const finish = useCallback((ok: boolean) => setPending((p) => (p?.resolve(ok), null)), []);
  return [confirm, <ConfirmDialog key="confirm" pending={pending} onDone={finish} />] as const;
}

function ConfirmDialog({ pending, onDone }: { pending: Pending | null; onDone: (ok: boolean) => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const msgId = useId();
  useEffect(() => {
    const d = ref.current;
    if (pending && !d?.open) d?.showModal();
    if (!pending && d?.open) d.close();
  }, [pending]);

  return (
    <dialog ref={ref} role="alertdialog" aria-label={pending?.title} aria-describedby={msgId} onCancel={() => onDone(false)}
      className="w-[calc(100%-2rem)] max-w-md rounded-card border border-outline bg-surface p-6 shadow-card backdrop:bg-black/50">
      <h2 className="font-display text-xl text-on-surface">{pending?.title}</h2>
      <p id={msgId} className="mt-2 whitespace-pre-line text-on-surface-variant">{pending?.message}</p>
      <div className="mt-6 flex justify-end gap-2">
        <button type="button" onClick={() => onDone(false)} className="h-10 rounded-control border border-outline px-4 font-semibold">Cancelar</button>
        <button type="button" onClick={() => onDone(true)} className="h-10 rounded-control bg-gold px-4 font-semibold text-white hover:bg-gold-ink">
          {pending?.confirmLabel}
        </button>
      </div>
    </dialog>
  );
}
