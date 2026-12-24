"use client";

import { useEffect, useState } from "react";
import { api, type EventSurvey, type SurveyQuestion } from "@/lib/api";
import { dateTime, plural } from "@/lib/format";

// A10 · Encuesta de Satisfacción (Operativo §2.6, P-46, Q28, Q29, Q37). Sin NPS ni enlace externo: se contesta en WhatsApp
const QUESTIONS: Record<SurveyQuestion, string> = { salon: "Salón", banquet: "Banquete", service: "Servicio" };

function status(s: EventSurvey) {
  if (!s.enabled) return "Tu plan no incluye WhatsApp para invitados: no se envía.";
  if (s.phase === "TOO_LATE" && !s.sent) return "No se envía: el evento se cerró o se va a cerrar más de 7 días después de celebrarse.";
  if (s.sent) return `Enviada a ${s.sent} de ${s.recipients}.`;
  if (!s.due_at || s.phase === "UNSCHEDULED") return "Se programa al cerrar el evento.";
  if (s.phase === "SCHEDULED") return `Programada para el ${dateTime(s.due_at)} por WhatsApp.`;
  if (s.phase === "SENDING") return "Saliendo por WhatsApp.";
  return `No salió: estaba programada para el ${dateTime(s.due_at)} y se intenta solo por 2 días.`;
}

export function EventSurveyCard({ eventId, refreshKey }: { eventId: string; refreshKey: string | null }) {
  const [s, setS] = useState<EventSurvey | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    api<EventSurvey>(`/events/${eventId}/survey`, { cache: "no-store" }).then((x) => (setS(x), setError(false))).catch(() => setError(true));
  }, [eventId, refreshKey]);

  return (
    <section aria-labelledby="encuesta-title" className="rounded-card border border-outline bg-surface p-6 shadow-card">
      <h2 id="encuesta-title" className="flex items-center gap-2 text-card text-on-surface">
        <span className="material-symbols-outlined rounded-control bg-surface-low p-2 text-gold" aria-hidden>sms</span>Encuesta de Satisfacción
      </h2>
      {error && <p role="alert" className="mt-3 text-error">No se pudo cargar la encuesta.</p>}
      {s && (
        <div className="mt-4 space-y-3 text-on-surface">
          <p><strong>Estatus:</strong> {status(s)}</p>
          {s.enabled && (s.phase !== "TOO_LATE" || s.sent > 0) && <p><strong>Destinatarios:</strong> {s.recipients}, entre el anfitrión y los invitados confirmados.</p>}
          {s.without_quota > 0 && <p className="text-error"><strong>Sin cupo:</strong> {plural(s.without_quota, "no salió", "no salieron")} porque se llegó al límite de mensajes del plan.</p>}
          {s.failed > 0 && <p className="text-error"><strong>Con falla:</strong> {plural(s.failed, "no salió", "no salieron")} porque WhatsApp no {s.failed === 1 ? "la" : "las"} aceptó.</p>}
          {s.sent > 0 && <p><strong>Respuestas:</strong> <span data-testid="a10-respuestas">{s.answered}</span></p>}
          {s.answered > 0 && (
            <>
              <dl className="grid grid-cols-3 gap-2 text-center">
                {(Object.keys(QUESTIONS) as SurveyQuestion[]).map((q) => (
                  <div key={q} className="rounded-control bg-surface-low p-3">
                    <dt className="text-label text-on-surface-variant">{QUESTIONS[q]}</dt>
                    <dd className="text-2xl font-bold">{s.averages[q] ?? "—"}</dd>
                  </div>
                ))}
              </dl>
              <ul aria-label="Respuestas de la encuesta" className="max-h-96 divide-y divide-outline/60 overflow-y-auto">
                {s.responses.map((r, i) => (
                  <li key={i} className="py-3">
                    <p className="font-semibold">{r.is_host ? "Anfitrión" : r.recipient}</p>
                    <p className="text-on-surface-variant">
                      {(Object.keys(QUESTIONS) as SurveyQuestion[]).filter((q) => r[q]).map((q) => `${QUESTIONS[q]} ${r[q]}`).join(" · ") || "Sin calificaciones"}
                    </p>
                    {r.comment && <p className="mt-1 break-words italic">“{r.comment}”</p>}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
    </section>
  );
}
