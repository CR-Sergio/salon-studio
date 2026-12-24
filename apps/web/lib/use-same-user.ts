import { useEffect } from "react";
import { api, type User } from "@/lib/api";

/** Otra pestaña pudo entrar con otra cuenta (la sesión es del navegador): al volver aquí no se captura en la empresa equivocada.
 * `onSame` recibe los datos frescos cuando sigue siendo la misma persona. */
export function useSameUser(userId: string | undefined, onSame?: (me: User) => void) {
  useEffect(() => {
    if (!userId) return;
    let checking = false; // al volver llegan juntos «focus» y «visibilitychange»
    let told = ""; // si tiene cambios sin guardar y decide quedarse, no se le vuelve a preguntar por la misma cuenta
    const check = () => {
      if (checking || document.visibilityState !== "visible") return;
      checking = true;
      api<User>("/auth/me")
        .then((me) => {
          if (me.id === userId) {
            told = "";
            onSame?.(me);
          } else if (me.id !== told) {
            told = me.id;
            window.location.reload();
          }
        })
        .catch(() => {})
        .finally(() => { checking = false; });
    };
    document.addEventListener("visibilitychange", check);
    window.addEventListener("focus", check);
    return () => {
      document.removeEventListener("visibilitychange", check);
      window.removeEventListener("focus", check);
    };
  }, [userId, onSame]);
}
