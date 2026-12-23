// Nombres que cada empresa da a sus tipos de evento y etapas (DEC 23/12/2026). Los códigos del SRS §4 no cambian.
// Como la zona horaria (lib/format.ts), se fijan antes de pintar el portal: el core-api siempre manda la lista completa.
import { EVENT_TYPE_LABEL, STAGES, type EventType, type Stage, type TenantPlan } from "@/lib/api";

/** Los nombres de fábrica, antes de que una empresa ponga los suyos. */
export const FACTORY_STAGE = Object.fromEntries(STAGES.map((s) => [s.id, s.label])) as Record<Stage, string>;
let offered: EventType[] = Object.keys(EVENT_TYPE_LABEL) as EventType[];

export function setCompanyLabels(plan: Pick<TenantPlan, "event_types" | "stage_labels">) {
  for (const t of plan.event_types) EVENT_TYPE_LABEL[t.code] = t.label;
  for (const s of STAGES) s.label = plan.stage_labels[s.id] ?? s.label; // al anfitrión no le llegan
  offered = plan.event_types.filter((t) => t.active).map((t) => t.code);
}

/** Los que la empresa ofrece, más el que ya tiene el lead aunque se haya dejado de ofrecer. */
export const eventTypeOptions = (current?: EventType | null) =>
  (Object.keys(EVENT_TYPE_LABEL) as EventType[]).filter((t) => offered.includes(t) || t === current).map((t) => [t, EVENT_TYPE_LABEL[t]] as const);
