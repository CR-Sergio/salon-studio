import { useEffect, useRef } from "react";
import type { useConfirm } from "@/components/ConfirmDialog";

type Confirm = ReturnType<typeof useConfirm>[0];

/** Salir con cambios sin guardar siempre pregunta: al cerrar la pestaña, con un enlace, con «Salir» y con «Atrás». */
export function useLeaveGuard(dirty: boolean, confirm: Confirm, { message, confirmLabel }: { message: string; confirmLabel: string }) {
  const leaving = useRef(false);
  const guarded = useRef(false);

  useEffect(() => {
    if (!dirty) {
      // ya guardado: la entrada repetida del historial (ver abajo) se salta sola
      if (!guarded.current) return;
      const skip = () => { guarded.current = false; window.history.back(); };
      window.addEventListener("popstate", skip);
      return () => window.removeEventListener("popstate", skip);
    }
    const ask = () => confirm({ title: "Hay cambios sin guardar", message, confirmLabel });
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
  }, [dirty, confirm, message, confirmLabel]);
}
