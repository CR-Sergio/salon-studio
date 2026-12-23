import { useEffect } from "react";
import { api, type User } from "@/lib/api";

/** Otra pestaña pudo entrar con otra cuenta (la sesión es del navegador): al volver aquí no se captura en la empresa equivocada. */
export function useSameUser(userId: string | undefined) {
  useEffect(() => {
    if (!userId) return;
    const check = () => {
      if (document.visibilityState === "visible") api<User>("/auth/me").then((me) => { if (me.id !== userId) window.location.reload(); }).catch(() => {});
    };
    document.addEventListener("visibilitychange", check);
    window.addEventListener("focus", check);
    return () => {
      document.removeEventListener("visibilitychange", check);
      window.removeEventListener("focus", check);
    };
  }, [userId]);
}
