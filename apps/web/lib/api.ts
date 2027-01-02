// Cliente del core-api (SRS §5: rutas bajo /api/v1)
// DEC 12/11/2026 (Paso 0): sesión en cookie httpOnly + SameSite=Strict que pone el core-api; la web no ve el token.
// /api/v1 es del mismo origen (proxy de next.config.mjs). Las peticiones que modifican repiten la cookie legible
// salon_csrf en X-CSRF-Token (doble envío firmado; el core-api la valida).
import type { Brand } from "@/lib/brand";
import type { PlanElement, PlanTable } from "@/lib/layout-geometry";

const API_BASE = "/api/v1";
const CSRF_COOKIE = "salon_csrf";
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
/** Por qué se mandó a /login: la sesión venció al consultar ("expired") o al guardar ("unsaved"). */
export const EXPIRED_KEY = "salon_session_expired";
let loggedOut = false; // salida a propósito: los 401 que lleguen después no son una sesión vencida

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const hit = document.cookie.split("; ").find((c) => c.startsWith(`${name}=`));
  return hit ? decodeURIComponent(hit.slice(name.length + 1)) : null;
}

function csrfHeader(method: string | undefined): Record<string, string> {
  const token = readCookie(CSRF_COOKIE);
  return token && !SAFE_METHODS.has((method ?? "GET").toUpperCase()) ? { "X-CSRF-Token": token } : {};
}

export const session = {
  /** Pista para la interfaz (la cookie legible existe); quien decide es el core-api con /auth/me. */
  exists: () => readCookie(CSRF_COOKIE) !== null,
  // con CSRF: así el core-api también invalida el JWT (session_version), no solo borra las cookies
  logout: () => {
    loggedOut = true;
    sessionStorage.removeItem(EXPIRED_KEY);
    return fetch(`${API_BASE}/auth/logout`, { method: "POST", headers: csrfHeader("POST") }).catch(() => undefined);
  },
};

export class ApiError extends Error {
  // code: MODULE_NOT_ENABLED, QUOTA_EXCEEDED, LIMIT_REACHED, PROVIDER_NOT_TESTED… (DEC módulos contratables)
  // detail: el cuerpo completo del error (B03: errors[] por fila al importar)
  // body: el cuerpo entero, cuando trae algo además de `detail`
  constructor(public status: number, message: string, public code?: string, public detail?: unknown, public body?: unknown) {
    super(message);
  }
}

const FIELD_LABEL: Record<string, string> = {
  first_name: "nombre", last_name: "apellido", phone: "teléfono", email: "correo", budget: "presupuesto",
  guest_count: "invitados", tentative_date: "fecha tentativa", score: "puntuación", password: "contraseña",
  item_name: "nombre", unit_price: "precio", sku: "SKU", texture_sample_url: "URL de la foto", lat: "latitud", lng: "longitud",
  scheduled_at: "fecha y hora", title: "título", amount: "monto", kind: "tipo de pago", paid_at: "fecha de pago", attendance: "asistentes reales", quantity: "cantidad", reason: "motivo",
  full_name: "nombre", event_type: "tipo de evento", event_date: "fecha del evento", location_id: "recinto", preferred_location_id: "recinto preferido",
  name: "nombre", address: "dirección", banquet_capacity: "cupo de banquete", cocktail_capacity: "cupo de cóctel", area_m2: "superficie", length_m: "largo", width_m: "ancho",
  category: "categoría", charge_unit: "unidad de cobro", notes: "notas", code: "código", discount_percentage: "descuento", valid_until: "vigencia", max_uses: "usos máximos",
  deposit_percentage: "anticipo", tax_percentage: "IVA", tentative_hold_hours: "horas de apartado", quote_validity_days: "vigencia de la cotización",
  party_size: "personas", table_number: "mesa", allergies: "alergias", host_names: "anfitriones", rsvp_deadline: "fecha límite para confirmar", text: "mensaje",
  description: "descripción", dish: "platillo", group_name: "grupo", dress_code: "código de vestimenta", parking: "estacionamiento", reception_time: "hora de recepción",
  coupon_code: "cupón", proposal_note: "nota de la propuesta", next_action: "próxima acción", ambiance_preferences: "preferencias de ambientación", assigned_user_id: "responsable",
  min_guests: "mínimo de invitados", extra_guest_price: "precio por invitado extra", guest_tolerance_percentage: "tolerancia de invitados", max_party_size: "máximo de pases por invitación", holiday_surcharge_percentage: "recargo por festivo",
  refund_percentage: "reembolso", min_days_before: "días de anticipación", second_payment_percentage: "segundo pago", second_payment_days_before: "días del segundo pago",
  final_payment_percentage: "liquidación", final_payment_days_before: "días de la liquidación", tagline: "lema", website: "sitio web", current_code: "código de verificación",
  max_users: "límite de usuarios", max_locations: "límite de recintos", max_renders_month: "límite de renders al mes", max_whatsapp_month: "límite de mensajes al mes",
  contact_phone: "teléfono de contacto", contact_email: "correo de contacto", primary_color: "color principal", dark_color: "color oscuro", brand_name: "nombre comercial",
  phone_number_id: "Phone number ID", waba_id: "WhatsApp Business Account ID", access_token: "Token de acceso", app_secret: "App Secret", verify_token: "Verify token",
};

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }), // multipart: el navegador pone el límite
      ...csrfHeader(init.method),
      ...init.headers,
    },
  }).catch(() => {
    throw new ApiError(0, "No se pudo conectar con el servidor. Inténtalo de nuevo.");
  });
  if (res.status === 401 && !path.startsWith("/auth/login") && !path.startsWith("/auth/totp")) {
    // en sessionStorage y no en la dirección: el portal también manda a /login y la borraría
    if (!loggedOut) {
      if (!SAFE_METHODS.has((init.method ?? "GET").toUpperCase())) sessionStorage.setItem(EXPIRED_KEY, "unsaved");
      else if (!sessionStorage.getItem(EXPIRED_KEY)) sessionStorage.setItem(EXPIRED_KEY, "expired");
    }
    window.location.href = "/login";
  }
  if (res.ok && path === "/auth/me") {
    loggedOut = false;
    sessionStorage.removeItem(EXPIRED_KEY);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    // 422 de FastAPI: lista de errores por campo, o de reglas que cruzan campos (loc = ["body"])
    const fieldError = (d: { loc: (string | number)[]; msg: string }) => {
      const field = String(d.loc.at(-1));
      if (field === "body") return d.msg.replace(/^Value error, /, "");
      const label = FIELD_LABEL[field];
      return label ? `Revisa el campo: ${label}` : "Revisa los datos: un campo tiene un valor que no es válido";
    };
    const detail =
      typeof body.detail === "string"
        ? body.detail
        : Array.isArray(body.detail)
          ? [...new Set(body.detail.map(fieldError))].join(". ")
          : typeof body.detail?.message === "string"
            ? body.detail.message // {code, message}: módulos, límites del plan, proveedor sin probar
            : "Revisa los datos e inténtalo de nuevo.";
    throw new ApiError(res.status, detail, body.detail?.code, body.detail, body);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

// Tipos del core-api (SRS §4 LEADS + DEC P-1)
export type Stage = "NEW" | "CONTACTED" | "APPOINTMENT" | "PROPOSAL_SENT" | "QUALIFIED" | "WON" | "LOST";
export type Role = "ADMIN" | "SALES" | "HOST" | "PLATFORM_OWNER" | "WORKER"; // WORKER: solo la app de recepción (MrM 24/12/2026)

// DEC 06/11/2026: módulos contratables
export type Module = "CORE" | "AMBIENTACION_IA" | "WHATSAPP_COMERCIAL" | "WHATSAPP_INVITADOS" | "CROQUIS_2D" | "CHECKIN_QR";
export const MODULE_LABEL: Record<Module, string> = {
  CORE: "Núcleo (CRM, cotizador, catálogo)", AMBIENTACION_IA: "Ambientación IA", WHATSAPP_COMERCIAL: "WhatsApp comercial",
  WHATSAPP_INVITADOS: "WhatsApp invitados", CROQUIS_2D: "Croquis 2D", CHECKIN_QR: "Check-in QR",
};
export interface Limits {
  max_renders_month: number | null;
  max_users: number | null;
  max_locations: number | null;
  max_whatsapp_month: number | null;
}
export interface TenantPlan {
  id: string;
  name: string;
  timezone: string;
  modules: Module[]; // efectivos: contratados y no apagados en este entorno
  contracted_modules: Module[];
  limits: Partial<Limits>;
  brand: Brand; // DEC 23/12/2026: personalización por empresa
  event_types: { code: EventType; label: string; active: boolean }[];
  stage_labels: Partial<Record<Stage, string>>;
}

export interface User {
  id: string;
  tenant_id: string | null; // null solo para PLATFORM_OWNER
  email: string;
  full_name: string;
  role: Role;
  tenant?: TenantPlan | null;
  totp_enabled?: boolean; // DEC 12/11/2026: verificación en dos pasos del PLATFORM_OWNER
}

// DEC "Listas cerradas"
export type EventType = "BODA" | "XV_ANOS" | "CORPORATIVO" | "ANIVERSARIO" | "OTRO";
export type LeadSource = "WHATSAPP" | "WEB" | "REDES_SOCIALES" | "REFERIDO" | "MANUAL";
export const EVENT_TYPE_LABEL: Record<EventType, string> = {
  BODA: "Boda", XV_ANOS: "XV Años", CORPORATIVO: "Corporativo", ANIVERSARIO: "Aniversario", OTRO: "Otro",
};
export const SOURCE_LABEL: Record<LeadSource, string> = {
  WHATSAPP: "WhatsApp", WEB: "Web", REDES_SOCIALES: "Redes sociales", REFERIDO: "Referido", MANUAL: "Manual",
};
export const SOURCE_ICON: Record<LeadSource, string> = {
  WHATSAPP: "chat", WEB: "language", REDES_SOCIALES: "share", REFERIDO: "group", MANUAL: "edit_note",
};

export type AppointmentStatus = "SCHEDULED" | "CONFIRMED" | "DONE" | "CANCELLED";
export const APPOINTMENT_STATUS_LABEL: Record<AppointmentStatus, string> = {
  SCHEDULED: "Programada", CONFIRMED: "Confirmada", DONE: "Realizada", CANCELLED: "Cancelada",
};

export interface Appointment {
  id: string;
  lead_id: string;
  title: string;
  scheduled_at: string;
  status: AppointmentStatus;
  location_id: string | null;
  notes: string | null;
}

// DEC P-19: forma de SRS §5 /ai/render-decoration
export interface AmbiancePreferences {
  location_photo_id: string | null;
  selected_decoration_ids: string[];
  lighting_preset: "WARM" | "AMBER" | "RGB_PARTY" | "NATURAL_DAY" | null;
}

export interface Lead {
  id: string;
  first_name: string;
  last_name: string | null;
  phone: string | null; // null: llegó por WhatsApp con nombre de usuario y Meta no muestra su teléfono
  email: string | null;
  stage: Stage;
  budget: string | null;
  event_type: EventType | null;
  tentative_date: string | null;
  guest_count: number | null;
  preferred_location_id: string | null;
  source: LeadSource | null;
  assigned_user_id: string | null;
  score: number | null;
  next_action: string | null;
  ambiance_preferences: AmbiancePreferences | null;
  created_at: string;
  updated_at: string;
  archived_at: string | null;
  next_appointment: Appointment | null;
  event: { id: string; status: EventStatus } | null; // el vigente o el más reciente
  deposit_quotation_id: string | null; // aceptada sin evento: espera anticipo
  waiting_advisor: boolean;
}

export interface LeadRef {
  id: string;
  first_name: string;
  last_name: string | null;
  stage: Stage;
  archived_at: string | null;
}

export type LeadWrite = Lead & { possible_duplicates: LeadRef[] };

export interface Activity {
  id: string;
  kind: string;
  description: string;
  user_id: string | null;
  created_at: string;
}

// SRS §4 LOCATIONS
export interface Location {
  id: string;
  name: string;
  address: string | null;
  lat: number | null;
  lng: number | null;
  banquet_capacity: number | null;
  cocktail_capacity: number | null;
  area_m2: string | null;
  length_m: string | null;
  width_m: string | null;
}

// SRS §4 DECORATION_CATALOG + DEC P-7/P-8
export type CatalogCategory =
  | "MANTELERIA_TEXTILES" | "SILLERIA_MOBILIARIO" | "VAJILLA_CRISTALERIA" | "DISENO_FLORAL" | "ILUMINACION"
  | "PISTA_ESCENARIO" | "ENTRADA_RECEPCION" | "EXTERIORES" | "RENTA_RECINTO" | "BANQUETE" | "BEBIDAS" | "LOGISTICA_PERSONAL";
export const CATEGORY_LABEL: Record<CatalogCategory, string> = {
  MANTELERIA_TEXTILES: "Mantelería y textiles",
  SILLERIA_MOBILIARIO: "Sillería y mobiliario",
  VAJILLA_CRISTALERIA: "Vajilla y cristalería",
  DISENO_FLORAL: "Diseño floral",
  ILUMINACION: "Iluminación",
  PISTA_ESCENARIO: "Pista y escenario",
  ENTRADA_RECEPCION: "Entrada y recepción",
  EXTERIORES: "Exteriores",
  RENTA_RECINTO: "Renta del recinto",
  BANQUETE: "Banquete",
  BEBIDAS: "Bebidas",
  LOGISTICA_PERSONAL: "Logística y personal",
};
export type ChargeUnit = "POR_EVENTO" | "POR_PERSONA" | "POR_PIEZA" | "POR_SERVICIO" | "POR_HORA" | "POR_MESA";
export const CHARGE_UNIT_LABEL: Record<ChargeUnit, string> = {
  POR_EVENTO: "por evento", POR_PERSONA: "por persona", POR_PIEZA: "por pieza", POR_SERVICIO: "por servicio",
  POR_HORA: "por hora", POR_MESA: "por mesa",
};

export interface CatalogItem {
  id: string;
  category: CatalogCategory;
  item_name: string;
  texture_sample_url: string | null;
  unit_price: string;
  sku: string;
  charge_unit: ChargeUnit;
  available_in_quoter: boolean;
  archived_at: string | null;
}

export const leadName = (l: { first_name: string; last_name: string | null }) => [l.first_name, l.last_name].filter(Boolean).join(" ");

// Etapas del CRM aprobadas en docs/DECISIONES.md (SRS §4: NEW, QUALIFIED, WON)
export const STAGES: { id: Stage; label: string; dot: string; column: string }[] = [
  { id: "NEW", label: "Nuevo", dot: "bg-cian", column: "bg-cian-bg text-cian" },
  { id: "CONTACTED", label: "Contactado", dot: "bg-gold", column: "bg-gold-soft/40 text-gold-ink dark:bg-gold-soft" },
  { id: "APPOINTMENT", label: "Cita agendada", dot: "bg-violeta", column: "bg-violeta-bg text-violeta" },
  { id: "PROPOSAL_SENT", label: "Propuesta enviada", dot: "bg-rosa", column: "bg-rosa-bg text-rosa" },
  { id: "QUALIFIED", label: "Calificado", dot: "bg-ambar", column: "bg-ambar-bg text-ambar" },
  { id: "WON", label: "Ganado", dot: "bg-success", column: "bg-success-bg text-success" },
  { id: "LOST", label: "Perdido", dot: "bg-on-surface-variant", column: "bg-surface-high text-on-surface" },
];

export const ROLE_LABEL: Record<Role, string> = {
  ADMIN: "Gerencia General",
  SALES: "Ejecutivo de Ventas",
  HOST: "Anfitrión",
  PLATFORM_OWNER: "Dueño de la plataforma",
  WORKER: "Trabajador",
};

// SRS §4 BUSINESS_RULES + DEC P-9 · Operativo §3.1
export interface BusinessRules {
  deposit_percentage: string;
  second_payment_percentage: string;
  second_payment_days_before: number;
  final_payment_percentage: string;
  final_payment_days_before: number;
  tentative_hold_hours: number;
  quote_validity_days: number;
  guest_tolerance_percentage: string;
  extra_guest_price: string;
  volume_discount_tiers: { min_guests: number; discount_percentage: string | number }[];
  volume_discount_categories: CatalogCategory[];
  holiday_surcharge_percentage: string;
  custom_holidays: string[]; // DEC: "MM-DD" cada año o "AAAA-MM-DD" una vez
  excluded_legal_holidays: string[];
  tax_percentage: string;
  max_party_size: number; // pases por invitación, de 1 a 20
  warn_over_capacity: boolean; // avisar si un Excel trae más gente que el aforo
  cancellation_policy_json: { min_days_before: number; refund_percentage: string | number }[];
  updated_at?: string;
}

export interface Coupon {
  id: string;
  code: string;
  discount_percentage: string;
  valid_until: string | null;
  max_uses: number | null;
  active: boolean;
  uses: number;
}

// SRS §4 QUOTATIONS + DEC QUOTATION_ITEMS
export type QuotationStatus = "DRAFT" | "SENT" | "ACCEPTED" | "EXPIRED" | "REJECTED";
export const QUOTATION_STATUS_LABEL: Record<QuotationStatus, string> = {
  DRAFT: "Borrador", SENT: "Enviada", ACCEPTED: "Aceptada", EXPIRED: "Vencida", REJECTED: "Rechazada",
};

export const QUOTATION_STATUS_CLS: Record<QuotationStatus, string> = {
  DRAFT: "bg-surface-high text-on-surface", SENT: "bg-gold-soft text-gold-ink", ACCEPTED: "bg-success-bg text-success",
  EXPIRED: "bg-ambar-bg text-ambar", REJECTED: "bg-error-bg text-error",
};

export interface QuotationSummary {
  id: string;
  lead_id: string;
  quote_number: string;
  status: QuotationStatus;
  subtotal: string;
  discount_amount: string;
  total: string;
  event_date: string | null;
  guest_count: number | null;
  location_id: string | null;
  valid_until: string | null;
  updated_at: string;
  // Sprint 10b: quién aceptó (ONLINE = el cliente en B04, sin sesión), IP y navegador
  acceptance?: { by: "ONLINE" | "USER"; user_id: string | null; ip: string | null; user_agent: string | null } | null;
  date_held_by_other?: boolean; // la fecha y el recinto ya los tiene otro lead (apartado o evento)
}

export interface QuotationItem {
  id: string;
  catalog_item_id: string;
  item_name: string;
  category: CatalogCategory;
  charge_unit: ChargeUnit;
  quantity: string;
  unit_price: string;
  line_total: string;
}

type Amount = { percentage: string; amount: string };
export type InstallmentKind = "DEPOSIT" | "SECOND" | "FINAL";
export type PaymentKind = InstallmentKind | "REFUND"; // P-42
export const PAYMENT_KIND_LABEL: Record<PaymentKind, string> = { DEPOSIT: "Anticipo", SECOND: "2.º pago", FINAL: "Liquidación", REFUND: "Reembolso" };

export interface Payment {
  id: string;
  kind: PaymentKind;
  amount: string;
  paid_at: string;
  notes: string | null;
}

export interface Quotation extends QuotationSummary {
  date_confirmed_elsewhere?: boolean; // el evento de esa fecha es de otra cotización del mismo lead
  coupon_code: string | null;
  surcharge_amount: string;
  tax_amount: string;
  items: QuotationItem[];
  // Sprint 4: flujo comercial (DEC "Diseño del Sprint 4")
  sent_at: string | null;
  accepted_at: string | null;
  payments: Payment[];
  paid_total: string;
  event_id: string | null;
  event_status: EventStatus | null;
  refunded_total: string;
  refund_amount: string | null; // congelado al cancelar (P-42)
  hold_expires_at: string | null;
  // salida de app/pricing.py (core-api)
  breakdown: {
    subtotal: string;
    volume_discount: Amount & { base: string };
    coupon_discount: Amount;
    discount_amount: string;
    discount_source: "VOLUME" | "COUPON" | null;
    holiday_surcharge: Amount & { applies: boolean; name: string | null; base: string };
    tax: Amount & { base: string };
    total: string;
    // due_adjusted: el plazo ya había pasado; vence al aceptar y due_label lo dice (Sprint 10b)
    payments: { kind: InstallmentKind; percentage: string; amount: string; due_date: string | null; due_adjusted: boolean; due_label?: string | null }[];
    tolerance: { percentage: string; guests: number; extra_guest_price: string };
  };
}

// Descarga de archivos con la sesión (p. ej. la cotización en PDF)
export async function download(path: string, filename: string) {
  const res = await fetch(`${API_BASE}${path}`).catch(() => {
    throw new ApiError(0, "No se pudo conectar con el servidor. Inténtalo de nuevo.");
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError(res.status, typeof body.detail === "string" ? body.detail : "No se pudo descargar el archivo");
  }
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  a.click();
  URL.revokeObjectURL(url);
}

// Dashboard A01 (DEC "Diseño del Sprint 4")
export interface Dashboard {
  month: string;
  leads_active: number;
  leads_new_7d: number;
  won: number;
  lost: number;
  conversion_rate: string | null;
  events_month: number;
  events_month_by_type: Record<string, number>;
  deposits_month: string;
  deposits_prev_month: string;
  upcoming_events: {
    id: string; title: string; event_type: EventType | null; event_date: string; location: string; guests: number | null;
    quotation_id: string; quote_number: string; payment_status: string;
  }[];
  upcoming_total: number;
  payment_alerts: {
    event_title: string; quotation_id: string; quote_number: string; installment: string; amount_due: string;
    due_date: string; overdue: boolean; days: number;
  }[];
  events_to_close: { id: string; title: string; event_date: string }[];
  waiting_advisor: { lead_id: string; name: string }[];
}

// Fotos base por zona · SRS §4 LOCATION_PHOTOS + DEC P-27/P-28 · Plan Fase 2 Sprint 5 · A09
export type AreaType = "MESAS" | "ENTRADA" | "PISTA" | "JARDIN";
export const AREA_LABEL: Record<AreaType, string> = {
  MESAS: "Mesas y banquete", PISTA: "Pista y escenario", ENTRADA: "Entrada y foyer", JARDIN: "Jardín y exteriores",
};
export type PhotoStatus = "PROCESSING" | "READY" | "FAILED";
export interface Detection {
  label: string;
  score: number; // confianza 0-1
  area_pct?: number;
}
// DEC 06/11/2026: resumen por clase que devuelve el pre-proceso
export interface MaskClass {
  id: number; // valor del pixel en el mapa de etiquetas
  color: [number, number, number];
  count: number;
  max_score: number;
  area_pct: number;
  protected: boolean; // "fondo": el render nunca lo modifica
}
export const CLASS_LABEL: Record<string, string> = {
  mesa: "Mesa", mantel: "Mantel", silla: "Silla", vajilla: "Vajilla y cristalería", piso: "Piso", fondo: "Fondo",
  pista: "Pista", escenario: "Escenario", arco: "Arco", entrada: "Entrada", carpa: "Carpa",
  copa: "Copas", cubierteria: "Cubertería", servilleta: "Servilletas", camino: "Camino de mesa", centro: "Centro de mesa",
};
export interface LocationPhoto {
  id: string;
  location_id: string;
  area_type: AreaType;
  label: string | null;
  status: PhotoStatus;
  created_at: string;
  photo_url: string;
  depth_preview_url: string | null;
  overlay_url: string | null;
  detections: Detection[];
  classes: Record<string, MaskClass>;
  searched: string[];
  disabled_classes: string[];
  protected: string[];
  segmentation_url: string | null;
  masks_version: number;
  set_table: boolean; // mesa montada (vajilla detectada): se recomienda la foto vacía
  error: string | null;
}

// Panel del PLATFORM_OWNER (DEC 06/11/2026)
export type AiProvider = "LOCAL" | "CLOUD_RUNPOD";
export const PROVIDER_LABEL: Record<AiProvider, string> = { LOCAL: "Local (GPU propia)", CLOUD_RUNPOD: "Nube (RunPod Serverless)" };
export interface TenantAdmin extends Limits {
  id: string;
  name: string;
  timezone: string;
  modules: Module[];
  ai_provider_override: AiProvider | null;
  users: number;
  locations: number;
  usage_month: Record<string, number>;
}
export interface AiJob {
  id: string;
  kind: string;
  status: "QUEUED" | "RUNNING" | "DONE" | "FAILED";
  provider: AiProvider;
  provider_used: AiProvider | null;
  duration_ms: number | null;
  result: Record<string, unknown> | null;
  error: string | null;
}
export interface LlmSettings {
  provider: "LOCAL" | "CLOUD";
  cloud_url: string | null;
  cloud_model: string | null;
  credentials_hint: string | null;
  last_test_ok: boolean | null;
  last_test_detail: string | null;
}

export interface AiOverview {
  active_provider: AiProvider;
  fallback_enabled: boolean;
  llm: LlmSettings; // P-40 (Sprint 10): modelo de lenguaje del bot de WhatsApp
  preview_target_ms: number;
  providers: {
    name: AiProvider;
    requires_credentials: boolean;
    configured: boolean;
    credentials_hint: string | null;
    tested: boolean;
    last_test: { at: string | null; ok: boolean | null; detail: { gpu?: string; vram_mb?: number; duration_ms?: number; error?: string } | null };
  }[];
  metrics: { provider: AiProvider; kind: string; count: number; avg_ms: number; p50_ms: number; p95_ms: number }[];
  history: { at: string; user: string | null; scope: string; from: string; to: string }[];
}
export interface ProviderStatus {
  name: AiProvider;
  online: boolean;
  gpu?: string | null;
  vram_mb?: number;
  vram_free_mb?: number;
  warm_workers?: number;
  error?: string;
}

// Ambientación IA · SRS §5 POST /ai/render-decoration · P-25 (200/202 + GET) · Sprint 7 (HIGH, avance, adjuntar)
export type LightingPreset = "WARM" | "AMBER" | "RGB_PARTY" | "NATURAL_DAY";
export const LIGHTING: { id: LightingPreset; label: string; icon: string }[] = [ // mockup A05 · "Iluminación y Candelabros"
  { id: "WARM", label: "Cálida (2700K)", icon: "light_mode" },
  { id: "AMBER", label: "Ámbar Velas", icon: "local_fire_department" },
  { id: "NATURAL_DAY", label: "Luz de Día", icon: "wb_sunny" },
  { id: "RGB_PARTY", label: "RGB Fiesta", icon: "celebration" },
];
export interface RenderWarning { item_id: string; item_name?: string; code: string; message: string }
export interface Render {
  id: string;
  status: "QUEUED" | "RUNNING" | "DONE" | "FAILED";
  cached: boolean;
  level: "PREVIEW" | "HIGH";
  lighting_preset: LightingPreset;
  location_photo_id: string | null;
  quotation_id: string | null;
  selected_decoration_ids: string[];
  image_url: string | null;
  image_4k_url: string | null;
  progress: number | null;
  checks_ok: boolean; // false: falló el color o la vajilla (conteo/escala); no se adjunta solo
  tableware_check: { plates_before: number; plates_after: number; count_ok: boolean; scale: number[]; scale_ok: boolean; ok: boolean } | null;
  generation_time_ms: number | null;
  provider: AiProvider | null;
  warnings: RenderWarning[];
  error: string | null;
}
export interface RenderImpact {
  current_total: string;
  new_total: string;
  difference: string;
  added: { catalog_item_id: string; item_name: string; quantity: string; unit_price: string; charge_unit: ChargeUnit }[];
  already_in_quotation: string[];
  not_in_quoter: string[];
}

// Sprint 11b · ciclo del evento (Q12, Q30)
export type EventStatus = "CONFIRMED" | "CLOSED" | "CANCELLED";
export const EVENT_STATUS_LABEL: Record<EventStatus, string> = { CONFIRMED: "Confirmado", CLOSED: "Cerrado", CANCELLED: "Cancelado" };
export const EVENT_STATUS_CLS: Record<EventStatus, string> = {
  CONFIRMED: "bg-gold-soft text-gold-ink", CLOSED: "bg-success-bg text-success", CANCELLED: "bg-error-bg text-error",
};

// Sprint 11 · eventos e invitados (SPRINT11_DISENO §6.1, P-44, P-47, Q3, Q5)
export type RsvpStatus = "PENDING" | "CONFIRMED" | "DECLINED";
export const RSVP_LABEL: Record<RsvpStatus, string> = { PENDING: "Pendiente", CONFIRMED: "Confirmado", DECLINED: "No asiste" };
export type LateTap = "CONFIRM" | "DECLINE" | "DISH" | "MOVE";
export const LATE_TAP_LABEL: Record<LateTap, string> = {
  CONFIRM: "Confirmar asistencia", DECLINE: "No podré asistir", DISH: "Elegir platillo", MOVE: "Cambiar el platillo de una persona",
};
export interface EventSummary {
  id: string;
  title: string;
  event_type: EventType | null;
  event_date: string;
  max_capacity: number | null;
  location: string | null;
  status: EventStatus;
  closed_at: string | null;
  cancelled_at: string | null;
}
export interface MenuOption { code: string; name: string; button: string; description?: string | null }
export interface EventDetails {
  configured: boolean;
  host_names: string;
  reception_time: string | null;
  dress_code: string | null;
  parking: string | null;
  menu_options: MenuOption[];
  rsvp_deadline: string | null;
}
export interface GuestRow {
  id: string;
  first_name: string;
  phone: string | null;
  group_name: string | null;
  table_number: number | null;
  party_size: number;
  rsvp_status: RsvpStatus;
  selected_menu: string | null;
  menu_counts: Record<string, number>;
  allergies: string | null;
  needs_high_chair: boolean;
  late_rsvp_at: string | null;
  late_rsvp_tap: LateTap | null;
  invitation: { sent_at: string | null; delivered: boolean; confirmed_at: string | null; pass_sent: boolean } | null;
  /** Solo en la respuesta de confirmar a mano (Q25): por qué el pase no salió por WhatsApp. */
  pass_not_sent?: string | null;
  /** Personas que ya registró la puerta. */
  entered: number;
  /** Cambió de mesa o de pases después de recibir su pase, y todavía no es el día del evento. */
  pass_outdated: boolean;
  pass_party_outdated: boolean;
}
/** MrM 24/12/2026: quien entró cuenta como confirmado aunque no haya contestado (`arrivals.attending`). */
export const rsvpNow = (g: GuestRow): RsvpStatus => (g.entered > 0 ? "CONFIRMED" : g.rsvp_status);
export const rsvpNowLabel = (g: GuestRow) => (rsvpNow(g) === g.rsvp_status ? RSVP_LABEL[g.rsvp_status] : "Confirmado en la puerta");
// Fase 4 · B02 croquis (FASE4_DISENO §4)
type LayoutTableRow = { number: number; name: string | null; seated: number } & (
  | ({ placed: true } & Omit<PlanTable, "number" | "name">)
  | { placed: false }
);
export interface EventLayout {
  event: EventSummary;
  version: number;
  room: { name: string; length_m: number | null; width_m: number | null };
  tables: LayoutTableRow[];
  elements: PlanElement[];
}
export interface ImportErrorRow { row: number; field: string; code: string }
export interface RsvpSummary {
  event: EventSummary & { days_left: number };
  people: { confirmed: number; declined: number; pending: number; total: number; without_table: number };
  dishes: { code: string; name: string; count: number }[];
  invitations: { rows: number; sent: number; not_sent: number };
  rows_with_allergies: number;
  rows_with_high_chair: number;
  late_attempts: { guest_id: string; first_name: string; tap: LateTap; at: string }[];
  /** Q25: filas confirmadas cuyo pase no salió por WhatsApp (sin teléfono o sin cupo). */
  without_pass: { guest_id: string; first_name: string; party_size: number; has_phone: boolean }[];
  /** Pases que dicen otra mesa u otra cantidad. Reenviarlos es opcional. */
  outdated_passes: { guest_id: string; first_name: string; pass_table: number | null; table_number: number | null; pass_party_size?: number; party_size?: number }[];
  /** Fase 4: lo que registró la puerta (Operativo §2.5). */
  arrivals: { people: number; latest: Arrival[]; over_party: Arrival[] };
}
export interface Arrival { guest_id: string; first_name: string; party_size: number; table_number: number | null; people: number; at: string }
/** Q25: por qué no salió el pase. */
export const PASS_NOT_SENT_LABEL: Record<string, string> = {
  NO_PHONE: "la fila no tiene teléfono", QUOTA_EXCEEDED: "se llegó al límite de mensajes del plan", NO_CHANNEL: "el salón no tiene WhatsApp activo",
  PASS_NOT_GENERATED: "no se pudo generar la imagen porque el almacén no responde",
};

// Sprint 11b · A10 cierre, cancelación y encuesta (SPRINT11B_DISENO §5)
export interface ClosureLine { catalog_item_id: string | null; name: string; charge_unit: ChargeUnit; quantity: string; unit_price: string; total: string }
export interface ClosureResult {
  attendance: number;
  contracted: number | null;
  tolerance_guests: number;
  threshold: number | null;
  excess_guests: number;
  extra_guest_price: string;
  lines: ClosureLine[];
  subtotal: string;
  tax_percentage: string;
  tax: string;
  total: string;
  confirmed_persons: number;
}
export interface CancellationQuote { days_before: number; refund_percentage: string; paid_total: string; refund_amount: string; invited_guests?: number }
export interface SendCounts { sent: number; without_quota: number; failed: number }
export interface Cancellation extends CancellationQuote {
  reason: string;
  notify_guests: boolean;
  guest_notices: ({ enabled: boolean; recipients: number } & SendCounts) | null;
  cancelled_at: string;
  cancelled_by: string | null;
}
export type CancelResult = Cancellation & { replayed: boolean; host_notice: string | null };
export interface CloseResult { closed_at: string; closed_by: string | null; replayed: boolean }
export interface EventClosure {
  event: EventSummary;
  quotation_id: string;
  quote_number: string;
  contracted: number | null;
  tolerance_guests: number;
  threshold: number | null;
  extra_guest_price: string;
  tax_percentage: string;
  confirmed_persons: number;
  entered_persons: number; // Fase 4: personas que registró la puerta
  door_used: boolean; // la puerta registró algo, aunque después se haya anulado
  total: string;
  paid_total: string;
  balance: string;
  refunded_total: string;
  can_close: boolean;
  can_cancel: boolean;
  cancellation: Cancellation | null;
  closure: ClosureResult | null;
  previous_closure: ClosureResult | null; // de un evento reabierto: lo que decía el cierre
  closed_at: string | null;
  closed_by: string | null;
  survey_due_at: string | null;
  sends_survey: boolean;
}
export type SurveyQuestion = "salon" | "banquet" | "service";
export interface EventSurvey extends SendCounts {
  enabled: boolean;
  phase: "TOO_LATE" | "UNSCHEDULED" | "SCHEDULED" | "SENDING" | "EXPIRED";
  due_at: string | null;
  recipients: number;
  answered: number;
  averages: Record<SurveyQuestion, number | null>;
  responses: ({ recipient: string; is_host: boolean; comment: string | null } & Record<SurveyQuestion, number | null>)[];
}
