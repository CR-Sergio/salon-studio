// Cliente del core-api (SRS §5: rutas bajo /api/v1)
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
const TOKEN_KEY = "salon.token";

// shortcut: token en localStorage (expuesto a XSS); pasar a cookie httpOnly con un BFF antes de producción
export const session = {
  get: () => (typeof window === "undefined" ? null : localStorage.getItem(TOKEN_KEY)),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

const FIELD_LABEL: Record<string, string> = {
  first_name: "nombre", last_name: "apellido", phone: "teléfono", email: "correo", budget: "presupuesto",
  guest_count: "invitados", tentative_date: "fecha tentativa", score: "puntuación", password: "contraseña",
};

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = session.get();
  const res = await fetch(`${API_URL}/api/v1${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  }).catch(() => {
    throw new ApiError(0, "No se pudo conectar con el servidor. Inténtalo de nuevo.");
  });
  if (res.status === 401 && path !== "/auth/login") {
    session.clear();
    window.location.href = "/login";
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    // 422 de FastAPI trae una lista de errores por campo
    const detail =
      typeof body.detail === "string"
        ? body.detail
        : Array.isArray(body.detail)
          ? `Revisa el campo: ${body.detail.map((d: { loc: string[] }) => FIELD_LABEL[d.loc.at(-1)!] ?? d.loc.at(-1)).join(", ")}`
          : "Revisa los datos e inténtalo de nuevo.";
    throw new ApiError(res.status, detail);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

// Tipos del core-api (SRS §4 LEADS + DEC P-1)
export type Stage = "NEW" | "CONTACTED" | "APPOINTMENT" | "PROPOSAL_SENT" | "QUALIFIED" | "WON" | "LOST";
export type Role = "ADMIN" | "SALES" | "HOST";

export interface User {
  id: string;
  tenant_id: string;
  email: string;
  full_name: string;
  role: Role;
}

export interface Lead {
  id: string;
  first_name: string;
  last_name: string | null;
  phone: string;
  email: string | null;
  stage: Stage;
  budget: string | null;
  event_type: string | null;
  tentative_date: string | null;
  guest_count: number | null;
  source: string | null;
  assigned_user_id: string | null;
  score: number | null;
  next_action: string | null;
  updated_at: string;
}

// Etapas del CRM aprobadas en docs/DECISIONES.md (SRS §4: NEW, QUALIFIED, WON)
export const STAGES: { id: Stage; label: string; dot: string }[] = [
  { id: "NEW", label: "Nuevo", dot: "bg-on-surface-variant" },
  { id: "CONTACTED", label: "Contactado", dot: "bg-outline" },
  { id: "APPOINTMENT", label: "Cita agendada", dot: "bg-gold" },
  { id: "PROPOSAL_SENT", label: "Propuesta enviada", dot: "bg-gold-soft" },
  { id: "QUALIFIED", label: "Calificado", dot: "bg-navy" },
  { id: "WON", label: "Ganado", dot: "bg-success" },
  { id: "LOST", label: "Perdido", dot: "bg-error" },
];

export const ROLE_LABEL: Record<Role, string> = {
  ADMIN: "Gerencia General",
  SALES: "Ejecutivo de Ventas",
  HOST: "Anfitrión",
};
