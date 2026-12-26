"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { EventFinished } from "@/components/EventFinished";
import { useConfirm } from "@/components/ConfirmDialog";
import { usePortal } from "@/components/PortalContext";
import { api, ApiError, LATE_TAP_LABEL, type Arrival, type RsvpSummary } from "@/lib/api";
import { plural, dateTime, shortDate, time } from "@/lib/format";

// B01 · Panel del anfitrión (Op §3.3; SPRINT11_DISENO §6.5). Cuenta PERSONAS (suma de pases, Q5). "Sin recargar" con una
// consulta cada 5 s (atajo del diseño; con muchos anfitriones a la vez, pasar a SSE).
const POLL_MS = 5000;
const BAR = ["bg-navy", "bg-gold", "bg-success", "bg-gold-soft", "bg-on-surface-variant"];

const SENDING = "Enviando…";
// Motivos por los que tampoco saldrían los demás pases
const STOPS_ALL = new Set(["QUOTA_EXCEEDED", "NO_CHANNEL", "MODULE_NOT_ENABLED", "BROKER_UNAVAILABLE"]);

const pct = (n: number, total: number) => (total ? Math.round((n / total) * 100) : 0);

function outdatedText(g: RsvpSummary["outdated_passes"][number]) {
  const changes: string[] = [];
  if (g.table_number !== null && g.table_number !== g.pass_table) changes.push(`${g.pass_table ? `mesa ${g.pass_table}` : "«Mesa por asignar»"}, ahora es la ${g.table_number}`);
  if (g.pass_party_size !== undefined) changes.push(`${plural(g.pass_party_size, "pase", "pases")}, ahora ${g.party_size === 1 ? "es" : "son"} ${g.party_size}`);
  return changes.join("; y dice ");
}

export default function EventPanelPage() {
  const { id } = useParams<{ id: string }>();
  const { user, hasModule } = usePortal();
  const [s, setS] = useState<RsvpSummary | null>(null);
  const [error, setError] = useState("");
  const [resent, setResent] = useState<Record<string, string>>({}); // Q25: resultado de "Reenviar pase" por fila
  const sending = useRef(new Set<string>()); // un doble toque no debe mandar (ni cobrar) dos mensajes
  const [resending, setResending] = useState(false);
  const [confirm, confirmDialog] = useConfirm();

  const load = useCallback(() => {
    api<RsvpSummary>(`/events/${id}/rsvp-summary`, { cache: "no-store" })
      .then((x) => (setS(x), setError("")))
      .catch((e) => setError(e instanceof ApiError ? e.message : "No se pudo cargar el panel"));
  }, [id]);

  useEffect(() => {
    load();
    const t = setInterval(load, POLL_MS);
    return () => clearInterval(t);
  }, [load]);

  /** null si salió; si no, el código del motivo. */
  async function resend(guestId: string): Promise<string | null> {
    if (sending.current.has(guestId)) return null;
    sending.current.add(guestId);
    setResent((r) => ({ ...r, [guestId]: SENDING }));
    try {
      await api(`/events/${id}/guests/${guestId}/pass`, { method: "POST" });
      setResent((r) => ({ ...r, [guestId]: "" }));
      load();
      return null;
    } catch (e) {
      setResent((r) => ({ ...r, [guestId]: e instanceof ApiError ? e.message : "No se pudo reenviar el pase" }));
      return (e instanceof ApiError && e.code) || "NOT_SENT";
    } finally {
      sending.current.delete(guestId);
    }
  }

  async function resendAll(passes: RsvpSummary["outdated_passes"]) {
    const n = plural(passes.length, "pase", "pases");
    if (!(await confirm({ title: "Reenviar pases", message: `Se ${passes.length === 1 ? "manda" : "mandan"} ${n} por WhatsApp con los datos de hoy. Cada uno usa un mensaje de tu plan.`, confirmLabel: `Reenviar ${n}` }))) return;
    setResending(true);
    for (const p of passes) if (STOPS_ALL.has((await resend(p.guest_id)) ?? "")) break;
    setResending(false);
  }

  if (!s) return <main className="flex-1 px-4 pt-6 md:px-8 text-on-surface-variant">{error || "Cargando…"}</main>;
  const { people, event } = s;
  const open = event.status === "CONFIRMED";
  const chosen = s.dishes.reduce((a, d) => a + d.count, 0);

  return (
    <main className="flex-1 overflow-y-auto bg-background px-4 pb-10 pt-6 md:px-8">
      <div className="mx-auto max-w-2xl space-y-5">
        {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">No se pudo actualizar el panel: los números pueden estar atrasados. Se vuelve a intentar solo.</p>}
        <EventFinished event={event} />
        <section className="overflow-hidden rounded-card bg-navy text-white shadow-card">
          <div className="px-6 pb-5 pt-6">
            {open && (
              <span className="inline-flex items-center gap-1 rounded-full bg-gold-soft px-3 py-1 text-label text-gold-ink">
                <span className="material-symbols-outlined text-sm" aria-hidden>favorite</span>{event.days_left < 0 ? "Evento realizado" : "En planeación activa"}
              </span>
            )}
            <p className="mt-4 flex items-center gap-1 text-white/80">
              <span className="material-symbols-outlined text-base" aria-hidden>apartment</span>
              {event.location} · {shortDate(event.event_date)}
            </p>
            <h1 className="font-display text-3xl">{event.title}</h1>
          </div>
          {open && <div className="flex items-center justify-between bg-surface px-6 py-4 text-on-surface">
            <div className="flex items-center gap-3">
              <span className="grid h-11 w-11 place-items-center rounded-full bg-navy text-white">
                <span className="material-symbols-outlined" aria-hidden>hourglass_top</span>
              </span>
              <div>
                <p className="text-on-surface-variant">{event.days_left > 0 ? "Faltan para el gran día" : event.days_left === 0 ? "El gran día" : "El gran día fue hace"}</p>
                <p className="font-display text-2xl">{event.days_left === 0 ? "es hoy" : plural(Math.abs(event.days_left), "día", "días")}</p>
              </div>
            </div>
            <span className="rounded-full border border-outline px-3 py-1 text-label text-gold-ink">{shortDate(event.event_date)}</span>
          </div>}
        </section>

        {hasModule("CHECKIN_QR") && s.arrivals.people > 0 && <Arrivals arrivals={s.arrivals} expected={people.confirmed} />}

        <section aria-labelledby="rsvp-title" className="rounded-card border border-outline bg-surface p-5 shadow-card">
          <div className="flex items-center justify-between gap-2">
            <h2 id="rsvp-title" className="flex items-center gap-2 text-card text-on-surface">
              <span className="material-symbols-outlined text-gold" aria-hidden>group</span>Confirmaciones (RSVP)
            </h2>
            {event.max_capacity && <span className="whitespace-nowrap rounded-full bg-surface-low px-3 py-1 text-label text-on-surface-variant">Aforo: {event.max_capacity} pax</span>}
          </div>
          <div className="mt-4 grid grid-cols-3 gap-2 text-center sm:gap-3" aria-live="polite">
            <div className="rounded-card border border-success/30 bg-success-bg px-1 py-3 text-success sm:px-3">
              <p className="text-label">Confirmados</p>
              <p className="font-display text-3xl" data-testid="b01-confirmados">{people.confirmed}</p>
              <p className="text-label font-normal">de {event.max_capacity ?? people.total}</p>
            </div>
            <div className="rounded-card border border-error/30 bg-error-bg px-1 py-3 text-error sm:px-3">
              <p className="text-label">No asistirán</p>
              <p className="font-display text-3xl" data-testid="b01-declinados">{people.declined}</p>
              <p className="text-label font-normal">Bajas</p>
            </div>
            <div className="rounded-card border border-gold-soft bg-[#FFF8E6] px-1 py-3 sm:px-3 text-gold-ink">
              <p className="text-label">Pendientes</p>
              <p className="font-display text-3xl" data-testid="b01-pendientes">{people.pending}</p>
              <p className="text-label font-normal">Sin respuesta</p>
            </div>
          </div>

          <div className="mt-4 rounded-card bg-surface-low p-4">
            <p className="flex justify-between text-label uppercase text-on-surface">
              <span>Elección de menú banquete</span>
              <span className="normal-case text-on-surface-variant">{plural(chosen, "elección", "elecciones")}</span>
            </p>
            <ul className="mt-3 space-y-3">
              {s.dishes.map((d, i) => (
                <li key={d.code}>
                  <p className="flex justify-between text-on-surface">
                    <span>{d.name}</span>
                    <span>
                      <strong data-testid={`b01-platillo-${d.code}`}>{d.count}</strong>{" "}
                      <span className="text-on-surface-variant">({pct(d.count, people.confirmed)}%)</span>
                    </span>
                  </p>
                  <div className="mt-1 h-2 rounded-full bg-surface-high">
                    <div className={`h-2 rounded-full ${BAR[i % BAR.length]}`} style={{ width: `${pct(d.count, people.confirmed)}%` }} />
                  </div>
                </li>
              ))}
            </ul>
          </div>

          <dl className="mt-4 grid grid-cols-2 gap-3 text-on-surface">
            <div className="rounded-control border border-outline p-3">
              <dt className="text-label text-on-surface-variant">Invitaciones enviadas</dt>
              <dd className="font-semibold">{s.invitations.sent} de {plural(s.invitations.rows, "fila", "filas")}</dd>
            </div>
            <div className="rounded-control border border-outline p-3">
              <dt className="text-label text-on-surface-variant">Personas sin mesa</dt>
              <dd className="font-semibold">{people.without_table}</dd>
            </div>
            <div className="rounded-control border border-outline p-3">
              <dt className="text-label text-on-surface-variant">Filas con alergias</dt>
              <dd className="font-semibold">{s.rows_with_allergies}</dd>
            </div>
            <div className="rounded-control border border-outline p-3">
              <dt className="text-label text-on-surface-variant">Filas con silla para bebé</dt>
              <dd className="font-semibold">{s.rows_with_high_chair}</dd>
            </div>
          </dl>
        </section>

        {open && hasModule("WHATSAPP_INVITADOS") && s.without_pass.length > 0 && (
          <section aria-labelledby="sin-pase-title" className="rounded-card border border-error/30 bg-error-bg p-5 shadow-card">
            <h2 id="sin-pase-title" className="text-card text-error">Sin pase enviado</h2>
            <p className="text-on-surface-variant">Estas filas están confirmadas, pero su pase no salió por WhatsApp (sin teléfono o sin cupo del plan).</p>
            <ul className="mt-3 divide-y divide-outline/60">
              {s.without_pass.map((g) => (
                <li key={g.guest_id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-on-surface" data-testid="b01-sin-pase">
                  <span>
                    <span className="font-semibold">{g.first_name}</span>{" "}
                    <span className="text-on-surface-variant">· {g.party_size} {g.party_size === 1 ? "pase" : "pases"}{g.has_phone ? "" : " · sin teléfono"}</span>
                  </span>
                  <span className="flex items-center gap-2">
                    {resent[g.guest_id] && <span role="status" className="text-label text-error">{resent[g.guest_id]}</span>}
                    <button type="button" disabled={resending || resent[g.guest_id] === SENDING} onClick={() => resend(g.guest_id)} aria-label={`Reenviar pase a ${g.first_name}`}
                      className="rounded-control border border-outline bg-surface px-3 py-1 font-semibold text-on-surface hover:bg-surface-low disabled:opacity-60">
                      Reenviar pase
                    </button>
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )}

        {open && hasModule("WHATSAPP_INVITADOS") && s.outdated_passes.length > 0 && (
          <section aria-labelledby="mesa-vieja-title" className="rounded-card border border-gold-soft bg-[#FFF8E6] p-5 shadow-card">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 id="mesa-vieja-title" className="text-card text-gold-ink">Pases con datos anteriores</h2>
              {s.outdated_passes.length > 1 && (
                <button type="button" disabled={resending} onClick={() => resendAll(s.outdated_passes)} className="rounded-control bg-navy px-3 py-1 font-semibold text-white disabled:opacity-60">
                  {resending ? "Reenviando…" : "Reenviar todos"}
                </button>
              )}
            </div>
            <p className="text-on-surface-variant">Estas filas cambiaron de mesa o de número de pases después de recibir su pase. El pase sigue sirviendo para entrar y la puerta ya ve lo nuevo: reenviarlo es opcional.</p>
            <ul className="mt-3 divide-y divide-outline/60">
              {s.outdated_passes.map((g) => (
                <li key={g.guest_id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-on-surface" data-testid="b01-mesa-anterior">
                  <span><span className="font-semibold">{g.first_name}</span> <span className="text-on-surface-variant">· su pase dice {outdatedText(g)}</span></span>
                  <span className="flex items-center gap-2">
                    {resent[g.guest_id] && <span role="status" className="text-label text-error">{resent[g.guest_id]}</span>}
                    <button type="button" disabled={resending || resent[g.guest_id] === SENDING} onClick={() => resend(g.guest_id)} aria-label={`Reenviar pase a ${g.first_name}`}
                      className="rounded-control border border-outline bg-surface px-3 py-1 font-semibold text-on-surface hover:bg-surface-low disabled:opacity-60">
                      Reenviar pase
                    </button>
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )}

        {s.late_attempts.length > 0 && (
          <section aria-labelledby="late-title" className="rounded-card border border-gold-soft bg-[#FFF8E6] p-5 shadow-card">
            <h2 id="late-title" className="text-card text-gold-ink">Intentos después de la fecha límite</h2>
            <p className="text-on-surface-variant">Estas filas quisieron responder tarde; su respuesta no cambió. El salón puede confirmarlas o declinarlas desde Invitados.</p>
            <ul className="mt-3 divide-y divide-outline/60">
              {s.late_attempts.map((a) => (
                <li key={a.guest_id} className="flex justify-between py-2 text-on-surface">
                  <span className="font-semibold">{a.first_name}</span>
                  <span className="text-on-surface-variant">{LATE_TAP_LABEL[a.tap]} · {dateTime(a.at)}</span>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section aria-labelledby="gestion-title">
          <h2 id="gestion-title" className="mb-2 text-label uppercase text-on-surface-variant">Gestión del evento</h2>
          <Link href={`/eventos/${id}/invitados`} className="flex items-center gap-3 rounded-card border border-outline bg-surface p-4 shadow-card hover:bg-surface-low">
            <span className="material-symbols-outlined rounded-control bg-surface-low p-2 text-on-surface" aria-hidden>badge</span>
            <span>
              <span className="block font-semibold text-on-surface">Invitados</span>
              <span className="text-on-surface-variant">Lista y código QR</span>
            </span>
          </Link>
          {hasModule("CROQUIS_2D") && (
            <Link href={`/eventos/${id}/croquis`} className="mt-3 flex items-center gap-3 rounded-card border border-outline bg-surface p-4 shadow-card hover:bg-surface-low">
              <span className="material-symbols-outlined rounded-control bg-surface-low p-2 text-on-surface" aria-hidden>table_restaurant</span>
              <span>
                <span className="block font-semibold text-on-surface">Croquis de mesas</span>
                <span className="text-on-surface-variant">Distribución a escala y quién se sienta en cada mesa</span>
              </span>
            </Link>
          )}
          {user.role !== "HOST" && (
            <Link href={`/eventos/${id}/cierre`} className="mt-3 flex items-center gap-3 rounded-card border border-outline bg-surface p-4 shadow-card hover:bg-surface-low">
              <span className="material-symbols-outlined rounded-control bg-surface-low p-2 text-on-surface" aria-hidden>lock</span>
              <span>
                <span className="block font-semibold text-on-surface">Cierre del evento</span>
                <span className="text-on-surface-variant">Asistencia, consumos extra, encuesta y cancelación</span>
              </span>
            </Link>
          )}
        </section>
      </div>
      {confirmDialog}
    </main>
  );
}

// Operativo §2.5: la entrada "notifica al anfitrión en su panel". Q19: dos teléfonos sin red pueden admitir de más; aquí se ve.
function Arrivals({ arrivals, expected }: { arrivals: RsvpSummary["arrivals"]; expected: number }) {
  const row = (a: Arrival) => `${a.table_number ? `Mesa ${a.table_number} · ` : ""}${time(a.at)}`;
  return (
    <section aria-labelledby="llegadas-title" className="rounded-card border border-outline bg-surface p-5 shadow-card">
      <div className="flex items-center justify-between gap-2">
        <h2 id="llegadas-title" className="flex items-center gap-2 text-card text-on-surface">
          <span className="material-symbols-outlined text-gold" aria-hidden>how_to_reg</span>Llegadas
        </h2>
        <p className="text-on-surface-variant" aria-live="polite">
          <strong className="font-display text-2xl text-on-surface" data-testid="b01-llegadas">{arrivals.people}</strong> {arrivals.people === 1 ? "persona" : "personas"} · {plural(expected, "confirmada", "confirmadas")}
        </p>
      </div>
      {arrivals.over_party.length > 0 && (
        <div role="note" className="mt-3 rounded-control bg-error-bg p-3 text-error">
          <p className="font-semibold">Entraron más personas que pases</p>
          <ul>{arrivals.over_party.map((a) => <li key={a.guest_id}>{a.first_name}: {a.people} de {plural(a.party_size, "pase", "pases")}</li>)}</ul>
        </div>
      )}
      <ul className="mt-3 divide-y divide-outline/60">
        {arrivals.latest.map((a) => (
          <li key={a.guest_id} className="flex justify-between gap-3 py-2 text-on-surface">
            <span><span className="font-semibold">{a.first_name}</span> <span className="text-on-surface-variant">· {a.people} de {a.party_size}</span></span>
            <span className="whitespace-nowrap text-on-surface-variant">{row(a)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
