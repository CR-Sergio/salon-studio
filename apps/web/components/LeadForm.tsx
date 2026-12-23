"use client";

import Link from "next/link";
import { SOURCE_LABEL, leadName, type Lead, type LeadRef, type User } from "@/lib/api";
import { eventTypeOptions } from "@/lib/company-labels";
import { usePortal } from "./PortalContext";

export const inputCls =
  "h-10 w-full rounded-control border border-outline bg-surface-low px-3 focus:border-gold focus:outline-none focus:ring-1 focus:ring-gold";

const Field = ({ label, children }: { label: string; children: React.ReactNode }) => (
  <label className="block space-y-1">
    <span className="text-label text-on-surface-variant">{label}</span>
    {children}
  </label>
);

// El valor actual siempre es una opción: si la lista llega después de abrir el formulario, el select no se queda en «Sin definir»
const withCurrent = <T extends { id: string }>(list: T[], id: string | null | undefined): (T | { id: string })[] =>
  id && !list.some((x) => x.id === id) ? [{ id }, ...list] : list;

// Campos del lead: SRS §4 LEADS + DEC P-1 · listas cerradas de DEC
export function LeadFormFields({ lead, users }: { lead?: Partial<Lead>; users: User[] }) {
  const { locations } = usePortal();
  const v = (k: keyof Lead) => (lead?.[k] ?? "") as string | number;
  const phoneless = lead?.phone === null; // llegó por WhatsApp con nombre de usuario
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Field label="Nombre o empresa *"><input name="first_name" required maxLength={200} defaultValue={v("first_name")} className={inputCls} /></Field>
      <Field label="Apellido / pareja"><input name="last_name" maxLength={200} defaultValue={v("last_name")} className={inputCls} /></Field>
      <Field label={phoneless ? "Teléfono (WhatsApp no lo muestra)" : "Teléfono (WhatsApp) *"}>
        <input name="phone" required={!phoneless} minLength={7} maxLength={40} type="tel" placeholder="81 1234 5678" defaultValue={v("phone")} className={inputCls} />
      </Field>
      <Field label="Correo"><input name="email" type="email" defaultValue={v("email")} className={inputCls} /></Field>
      <Field label="Tipo de evento">
        <select name="event_type" defaultValue={v("event_type")} className={inputCls}>
          <option value="">Sin definir</option>
          {eventTypeOptions(lead?.event_type).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
      </Field>
      <Field label="Fecha tentativa"><input name="tentative_date" type="date" defaultValue={v("tentative_date")} className={inputCls} /></Field>
      <Field label="Invitados"><input name="guest_count" type="number" min={0} defaultValue={v("guest_count")} className={inputCls} /></Field>
      <Field label="Presupuesto estimado (MXN)"><input name="budget" type="number" min={0} step="0.01" defaultValue={v("budget")} className={inputCls} /></Field>
      <Field label="Recinto preferido">
        <select name="preferred_location_id" defaultValue={v("preferred_location_id")} className={inputCls}>
          <option value="">Sin definir</option>
          {withCurrent(locations, lead?.preferred_location_id).map((l) => <option key={l.id} value={l.id}>{"name" in l ? l.name : "El que ya tiene"}</option>)}
        </select>
      </Field>
      <Field label="Canal de origen">
        <select name="source" defaultValue={v("source")} className={inputCls}>
          <option value="">Sin definir</option>
          {Object.entries(SOURCE_LABEL).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
      </Field>
      <Field label="Responsable">
        <select name="assigned_user_id" defaultValue={v("assigned_user_id")} className={inputCls}>
          <option value="">Sin asignar</option>
          {withCurrent(users, lead?.assigned_user_id).map((u) => <option key={u.id} value={u.id}>{"full_name" in u ? u.full_name : "Quien ya lo atiende"}</option>)}
        </select>
      </Field>
      <Field label="Puntuación (0-100)"><input name="score" type="number" min={0} max={100} defaultValue={v("score")} className={inputCls} /></Field>
      <div className="sm:col-span-2">
        <Field label="Próxima acción"><input name="next_action" defaultValue={v("next_action")} className={inputCls} /></Field>
      </div>
    </div>
  );
}

const TEXT = ["first_name", "last_name", "phone", "email", "event_type", "tentative_date", "budget", "preferred_location_id", "source", "assigned_user_id", "next_action"];
const NUM = ["guest_count", "score"];

export function leadPayload(form: HTMLFormElement) {
  const f = new FormData(form);
  const text = (k: string) => String(f.get(k) ?? "").trim() || null;
  return Object.fromEntries([
    ...TEXT.map((k) => [k, text(k)]),
    ...NUM.map((k) => [k, text(k) === null ? null : Number(text(k))]),
  ]);
}

// Solo lo que se cambió desde que se abrió el formulario (`lead`): mientras estaba abierto, el bot pudo capturar otros datos del mismo lead
export function leadChanges(form: HTMLFormElement, lead: Lead) {
  const before = lead as unknown as Record<string, unknown>;
  return Object.fromEntries(Object.entries(leadPayload(form)).filter(([k, v]) => String(v ?? "") !== String(before[k] ?? "")));
}

// DEC: aviso (no bloqueo) de posibles duplicados por teléfono
export function DuplicatesWarning({ duplicates }: { duplicates: LeadRef[] }) {
  if (!duplicates.length) return null;
  return (
    <div role="alert" className="rounded-control border border-gold-soft bg-gold-soft/30 p-3 text-gold-ink">
      <p className="font-semibold">Ojo: este teléfono ya está en {duplicates.length === 1 ? "otro lead" : `${duplicates.length} leads`}.</p>
      <ul className="mt-1 list-inside list-disc">
        {duplicates.map((d) => (
          <li key={d.id}>
            <Link href={`/crm/${d.id}`} className="underline">{leadName(d)}</Link>
            {d.archived_at && " (archivado)"}
          </li>
        ))}
      </ul>
      <p className="mt-1 text-label">Se guardó de todos modos; revisa si es la misma persona.</p>
    </div>
  );
}
