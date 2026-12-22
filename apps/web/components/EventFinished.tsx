import type { EventSummary } from "@/lib/api";
import { dateTime } from "@/lib/format";

// Sprint 11b · un evento cerrado o cancelado queda solo de lectura en B01 y B03 (Q12)
export function EventFinished({ event }: { event: EventSummary }) {
  if (event.status === "CONFIRMED") return null;
  const cancelled = event.status === "CANCELLED";
  const at = cancelled ? event.cancelled_at : event.closed_at;
  return (
    <p role="note" className={`flex items-center gap-2 rounded-card p-4 font-semibold ${cancelled ? "bg-error-bg text-error" : "bg-success-bg text-success"}`}>
      <span className="material-symbols-outlined" aria-hidden>{cancelled ? "event_busy" : "lock"}</span>
      {cancelled ? "Evento cancelado" : "Evento cerrado"}{at ? ` el ${dateTime(at)}` : ""}. Solo se puede consultar.
    </p>
  );
}
