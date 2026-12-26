"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { CancelEventDialog } from "@/components/CancelEventDialog";
import { ClosureCharges, type ExtraLine } from "@/components/ClosureCharges";
import { EventSurveyCard } from "@/components/EventSurveyCard";
import { useConfirm } from "@/components/ConfirmDialog";
import { inputCls } from "@/components/LeadForm";
import { usePortal } from "@/components/PortalContext";
import { api, ApiError, EVENT_STATUS_CLS, EVENT_STATUS_LABEL, type CloseResult, type ClosureResult, type EventClosure } from "@/lib/api";
import { cents, dateTime, plural, shortDate } from "@/lib/format";

// Mockup A10 · Cierre del evento (Operativo §2.6, §3.1; SPRINT11B_DISENO §5; Q14, Q30-Q32, Q39). El servidor calcula: la pantalla
// solo captura. Sin cargo final, CFDI, checklist, daños, firma ni depósito en garantía (Q14, Q31).
const CARD = "rounded-card border border-outline bg-surface p-6 shadow-card";
const PREVIEW_MS = 300;
const POLL_MS = 5000;
const by = (name: string | null) => (name ? ` por ${name}` : "");

const HOST_NOTICE_LABEL: Record<string, string> = {
  MODULE_NOT_ENABLED: "el plan no incluye WhatsApp", QUOTA_EXCEEDED: "se llegó al límite de mensajes del plan", NO_CHANNEL: "el salón no tiene WhatsApp activo",
  BROKER_UNAVAILABLE: "el servicio de WhatsApp no respondió",
};

export default function ClosurePage() {
  const { id } = useParams<{ id: string }>();
  const { isAdmin } = usePortal();
  const [data, setData] = useState<EventClosure | null>(null);
  const [typed, setTyped] = useState<string | null>(null);
  const [typedExtras, setExtras] = useState<ExtraLine[] | null>(null);
  const [preview, setPreview] = useState<ClosureResult | null>(null);
  const [repriced, setRepriced] = useState(0); // el servidor calculó otro total: pide la vista previa otra vez
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState("");
  const [previewError, setPreviewError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirm, confirmDialog] = useConfirm();
  const notices = useRef<HTMLDivElement>(null); // «Cerrar evento» queda al final de la pantalla
  useEffect(() => { if (error || notice) notices.current?.scrollIntoView({ block: "nearest" }); }, [error, notice]);

  const fetchClosure = useCallback(() => api<EventClosure>(`/events/${id}/closure`, { cache: "no-store" }).then(setData), [id]);
  const load = useCallback(() => {
    fetchClosure().catch((e) => setError(e instanceof ApiError ? e.message : "No se pudo cargar el cierre"));
  }, [fetchClosure]);
  useEffect(load, [load]);
  const canClose = data?.can_close ?? false;
  useEffect(() => { // la gente sigue entrando mientras esta pantalla está abierta
    if (!canClose) return;
    const t = setInterval(() => fetchClosure().catch(() => undefined), POLL_MS);
    return () => clearInterval(t);
  }, [canClose, fetchClosure]);

  const previous = data?.previous_closure; // reabierto: se parte de lo que decía el cierre anterior
  const attendance = typed ?? String(previous?.attendance ?? (data?.entered_persons || "")); // Q14: la llena la puerta hasta que alguien la corrige; esa corrección no se pierde al reabrir
  const extras = typedExtras ?? previous?.lines.flatMap((l): ExtraLine[] =>
    (l.catalog_item_id ? [{ item: { id: l.catalog_item_id, item_name: l.name, charge_unit: l.charge_unit }, quantity: String(Number(l.quantity)) }] : [])) ?? [];

  const missing = extras.find((x) => !(Number(x.quantity) > 0));
  const invalid = attendance && !/^\d+$/.test(attendance) ? "Los asistentes reales van en número entero." : missing ? `Falta la cantidad de ${missing.item.item_name}.` : "";
  const valid = !!attendance && !invalid;
  const captured = { attendance: Number(attendance), extras: extras.map((x) => ({ catalog_item_id: x.item.id, quantity: x.quantity })) };
  const body = JSON.stringify(captured);

  useEffect(() => {
    setPreview(null);
    if (!canClose) return;
    setPreviewError("");
    if (!valid) return;
    let current = true;
    const t = setTimeout(() => {
      api<ClosureResult>(`/events/${id}/closure/preview`, { method: "POST", body })
        .then((r) => { if (current) setPreview(r); })
        .catch((e) => { if (current) setPreviewError(e instanceof ApiError ? e.message : "No se pudo calcular el cierre"); });
    }, PREVIEW_MS);
    return () => { current = false; clearTimeout(t); };
  }, [id, canClose, valid, body, repriced]);

  if (!data) return <main className="flex-1 px-4 pt-6 md:px-8 text-on-surface-variant">{error || "Cargando…"}</main>;
  const { event } = data;
  const result = data.closure ?? preview;
  const owes = Number(data.balance) > 0;
  const due = owes && (canClose || !!data.closure);

  async function close() {
    if (!preview) return;
    const balance = owes ? `\nQueda un saldo pendiente de ${cents(data!.balance)}: se sigue cobrando desde la cotización.` : "";
    if (!(await confirm({
      title: "Cerrar evento", confirmLabel: "Cerrar evento",
      message: `${preview.attendance} asistentes y ${cents(preview.total)} de consumos extraordinarios. Solo un administrador lo puede reabrir.${data!.sends_survey ? " Programa la encuesta de satisfacción." : ""}${balance}`,
    }))) return;
    setBusy(true);
    setError("");
    try {
      const r = await api<CloseResult>(`/events/${id}/close`, { method: "POST", body: JSON.stringify({ ...captured, entered_persons: data!.entered_persons, total: preview.total }) });
      if (r.replayed) setError(`Este evento ya estaba cerrado${by(r.closed_by)} desde el ${dateTime(r.closed_at)}. Se muestra lo que quedó guardado, no lo que capturaste.`);
      else setNotice("Evento cerrado.");
      load();
    } catch (e) {
      if (e instanceof ApiError && e.code === "TOTAL_CHANGED") {
        setPreview(null); // sin esto «Cerrar evento» se activa un instante con el total viejo
        setRepriced((n) => n + 1);
      }
      await fetchClosure().catch(() => undefined);
      setError(e instanceof ApiError ? e.message : "No se pudo cerrar el evento");
    } finally {
      setBusy(false);
    }
  }

  async function reopen() {
    if (!(await confirm({
      title: "Reabrir evento", confirmLabel: "Reabrir evento",
      message: "Podrás corregir los asistentes y los consumos, y tendrás que volver a cerrarlo. Los consumos ya capturados se conservan con su precio. La encuesta que no haya salido se programa al cerrarlo otra vez, si no han pasado 7 días del evento.",
    }))) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api(`/events/${id}/reopen`, { method: "POST" });
      setTyped(null);
      setExtras(null);
      await fetchClosure();
      setNotice("Evento reabierto. Revisa los asistentes y vuelve a cerrarlo.");
    } catch (e) {
      await fetchClosure().catch(() => undefined);
      setError(e instanceof ApiError ? e.message : "No se pudo reabrir el evento");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex-1 overflow-y-auto bg-background px-4 pb-10 pt-6 md:px-8">
      {confirmDialog}
      <nav aria-label="Ruta" className="flex flex-wrap items-center gap-2 text-on-surface-variant">
        <Link href="/eventos" className="hover:underline">Eventos</Link>
        <span className="material-symbols-outlined text-base" aria-hidden>chevron_right</span>
        <Link href={`/eventos/${id}`} className="hover:underline">{event.title}</Link>
        <span className="material-symbols-outlined text-base" aria-hidden>chevron_right</span>
        <span aria-current="page" className="text-on-surface">Cierre</span>
      </nav>
      <header className="mt-3 border-b border-outline pb-5">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="font-display text-4xl text-on-surface">Cierre del evento</h1>
          <span className={`rounded-full px-3 py-1 text-label ${EVENT_STATUS_CLS[event.status]}`} data-testid="a10-estado">{EVENT_STATUS_LABEL[event.status]}</span>
        </div>
        <p className="mt-1 text-on-surface-variant">Asistencia real, consumos extraordinarios y balance final del servicio.</p>
        <p className="mt-2 flex items-center gap-2 text-on-surface-variant">
          <span className="material-symbols-outlined text-base" aria-hidden>receipt_long</span>
          <Link href={`/cotizador/${data.quotation_id}`} className="font-semibold text-on-surface hover:underline">{data.quote_number}</Link>
        </p>
      </header>

      <div ref={notices} className="scroll-mt-4">
      {notice && <p role="status" className="mt-4 rounded-control bg-success-bg px-3 py-2 text-success">{notice}</p>}
      {[error, previewError].filter(Boolean).map((text) => <p key={text} role="alert" className="mt-4 rounded-control bg-error-bg px-3 py-2 text-error">{text}</p>)}
      </div>

      <div className="mt-6 grid items-start gap-6 xl:grid-cols-[2fr_1fr]">
        <div className="min-w-0 space-y-6">
          {data.cancellation && (
            <section aria-labelledby="cancelado-title" className={CARD}>
              <h2 id="cancelado-title" className="text-card text-error">Evento cancelado</h2>
              <p className="text-on-surface-variant">
                {dateTime(data.cancellation.cancelled_at)}{data.cancellation.cancelled_by ? ` · ${data.cancellation.cancelled_by}` : ""} · {plural(data.cancellation.days_before, "día", "días")} antes del evento
              </p>
              <dl className="mt-4 grid gap-3 sm:grid-cols-3">
                <Fact label="Pagado al cancelar" value={cents(data.cancellation.paid_total)} />
                <Fact label={`Reembolso (${Number(data.cancellation.refund_percentage)} %)`} value={cents(data.cancellation.refund_amount)} />
                <Fact label="Reembolsado" value={cents(data.refunded_total)} />
              </dl>
              <p className="mt-4 break-words text-on-surface"><span className="font-semibold">Motivo:</span> {data.cancellation.reason}</p>
              {data.cancellation.guest_notices && <GuestNotices n={data.cancellation.guest_notices} />}
              {Number(data.refunded_total) < Number(data.cancellation.refund_amount) && (
                <Link href={`/cotizador/${data.quotation_id}`} className="mt-4 inline-block font-semibold text-gold-ink hover:underline">Registrar el reembolso en la cotización</Link>
              )}
            </section>
          )}

          {!data.cancellation && <section aria-labelledby="aforo-title" className={CARD}>
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-outline/60 pb-4">
              <div className="flex items-center gap-3">
                <span className="material-symbols-outlined rounded-control bg-surface-low p-2 text-gold" aria-hidden>groups</span>
                <div>
                  <h2 id="aforo-title" className="text-card text-on-surface">Resumen del Evento &amp; Control de Aforo</h2>
                  <p className="text-on-surface-variant">{plural(data.confirmed_persons, "persona confirmada", "personas confirmadas")}</p>
                </div>
              </div>
              <p className="text-right font-semibold text-on-surface">{event.location}<br /><span className="font-normal text-on-surface-variant">{shortDate(event.event_date)}</span></p>
            </div>
            <div className="mt-5 grid gap-4 sm:grid-cols-3">
              <Tile label="Contratados" value={data.contracted ?? "—"} unit="personas" hint="Aforo base garantizado" />
              <Tile label="Tolerancia pactada" value={data.threshold ?? "—"} unit="umbral máx." hint={`${data.tolerance_guests} sin costo extra`} />
              <div className="rounded-card border border-outline bg-surface-low p-4">
                {canClose ? (
                  <label className="block">
                    <span className="text-label uppercase text-on-surface-variant">Asistentes reales</span>
                    <input type="number" min={0} max={100000} step={1} required value={attendance} onChange={(e) => { setTyped(e.target.value); setError(""); }}
                      className={`${inputCls} mt-1 text-2xl font-bold`} />
                    {previous && <span className="mt-1 block text-on-surface-variant">El cierre anterior decía {previous.attendance}.</span>}
                    <span className="mt-1 block text-on-surface-variant">
                      {data.entered_persons > 0 ? `La puerta registró ${data.entered_persons}: corrígelo si hace falta` : "Capturados a mano"}
                    </span>
                  </label>
                ) : (
                  <>
                    <p className="text-label uppercase text-on-surface-variant">Asistentes reales</p>
                    <p className={`mt-1 text-2xl font-bold ${data.closure?.excess_guests ? "text-error" : "text-on-surface"}`}>{data.closure?.attendance ?? "—"}</p>
                    <p className="text-on-surface-variant">{data.closure ? "Capturados al cerrar" : "Se capturan al cerrar"}</p>
                    {data.closure && data.door_used && data.entered_persons !== data.closure.attendance && <p className="text-error">La puerta registró {data.entered_persons}</p>}
                  </>
                )}
              </div>
            </div>
            {!!result?.excess_guests && (
              <div role="note" className="mt-4 flex flex-wrap items-center gap-3 rounded-card border border-error/40 bg-error-bg p-4 text-error">
                <span className="material-symbols-outlined" aria-hidden>warning</span>
                <p className="min-w-0 flex-1">
                  <strong>{result.excess_guests} {result.excess_guests === 1 ? "invitado" : "invitados"} sobre la tolerancia</strong><br />
                  <span className="text-on-surface">{result.attendance} reales contra {result.threshold} permitidos sin cargo.</span>
                </p>
                <span className="rounded-full bg-surface px-3 py-1 text-label">Cargo aplicable: +{cents(result.lines.find((l) => l.catalog_item_id === null)?.total)}</span>
              </div>
            )}
          </section>}

          {!data.cancellation && <ClosureCharges result={result} editable={canClose} extras={extras} onChange={setExtras} />}
        </div>

        {!data.cancellation && <aside className="space-y-6" aria-label="Acciones y encuesta">
          <section aria-labelledby="acciones-title" className={CARD}>
            <h2 id="acciones-title" className="flex items-center gap-2 text-card text-on-surface">
              <span className="material-symbols-outlined rounded-control bg-surface-low p-2 text-gold" aria-hidden>payments</span>Acciones de cierre
            </h2>
            <dl className="mt-4 space-y-2">
              <Row label="Total contratado" value={cents(data.total)} />
              <Row label="Pagado" value={cents(data.paid_total)} />
              <Row label="Saldo" value={cents(data.balance)} cls={due ? "text-error" : undefined} />
            </dl>
            {due && (
              <p className="mt-2 text-label text-error">Falta cobrar este saldo. {canClose ? "No impide cerrar: se" : "Se"} registra en la <Link href={`/cotizador/${data.quotation_id}`} className="underline">cotización</Link>.</p>
            )}
            {event.status === "CONFIRMED" && (
              <div className="mt-5 space-y-3">
                <button type="button" disabled={!preview || busy} onClick={close}
                  className="flex h-12 w-full items-center justify-center gap-2 rounded-control bg-navy font-semibold text-white hover:opacity-90 disabled:opacity-50">
                  <span className="material-symbols-outlined" aria-hidden>lock</span>Cerrar evento
                </button>
                <p className="text-label text-on-surface-variant">
                  {canClose ? invalid || (attendance ? "Solo un administrador puede reabrirlo." : "Captura los asistentes reales para cerrar.") : `Se puede cerrar desde el ${shortDate(event.event_date)}, el día en que se celebra.`}
                </p>
                {isAdmin && data.can_cancel && (
                  <button type="button" onClick={() => setCancelling(true)}
                    className="flex h-12 w-full items-center justify-center gap-2 rounded-control border border-error font-semibold text-error hover:bg-error-bg">
                    <span className="material-symbols-outlined" aria-hidden>event_busy</span>Cancelar evento
                  </button>
                )}
              </div>
            )}
            {data.closed_at && <p className="mt-4 rounded-control bg-success-bg p-3 text-success">Cerrado el {dateTime(data.closed_at)}{data.closed_by ? ` por ${data.closed_by}` : ""}.</p>}
            {isAdmin && data.closed_at && (
              <button type="button" disabled={busy} onClick={reopen}
                className="mt-3 flex h-12 w-full items-center justify-center gap-2 rounded-control border border-outline bg-surface font-semibold text-on-surface hover:bg-surface-low disabled:opacity-50">
                <span className="material-symbols-outlined" aria-hidden>lock_open</span>Reabrir evento
              </button>
            )}
          </section>
          <EventSurveyCard eventId={id} refreshKey={data.closed_at} />
        </aside>}
      </div>

      {cancelling && (
        <CancelEventDialog eventId={id} title={event.title} onClose={() => setCancelling(false)}
          onCancelled={({ replayed, host_notice: hostNotice, cancelled_at, cancelled_by }) => {
            setCancelling(false);
            load();
            if (replayed) return setError(`Este evento ya estaba cancelado${by(cancelled_by)} desde el ${dateTime(cancelled_at)}. Se conserva el motivo que se guardó entonces.`);
            setNotice(hostNotice ? "Evento cancelado y fecha liberada." : "Evento cancelado y fecha liberada. El anfitrión recibió el aviso por WhatsApp.");
            if (hostNotice) setError(`El aviso no le llegó al anfitrión por WhatsApp: ${HOST_NOTICE_LABEL[hostNotice] ?? "no se pudo enviar"}. Avísale por otro medio.`);
          }} />
      )}
    </main>
  );
}

// P-42: el aviso a los invitados sale en el fondo; aquí se ve a cuántos les llegó y por qué faltan
function GuestNotices({ n }: { n: NonNullable<NonNullable<EventClosure["cancellation"]>["guest_notices"]> }) {
  const lost = n.without_quota + n.failed;
  return (
    <p data-testid="a10-avisos" className={`mt-2 ${lost || !n.enabled ? "text-error" : "text-on-surface"}`}>
      <span className="font-semibold">Aviso a invitados:</span> {n.sent} de {n.recipients} por WhatsApp.
      {n.without_quota > 0 && ` ${plural(n.without_quota, "no salió", "no salieron")} por el límite de mensajes del plan.`}
      {n.failed > 0 && ` ${plural(n.failed, "no salió", "no salieron")} porque WhatsApp no ${n.failed === 1 ? "lo" : "los"} aceptó.`}
      {!n.enabled && n.sent + lost < n.recipients && " El plan no incluye WhatsApp para invitados."}
      {(lost > 0 || !n.enabled) && " Avísales por otro medio."}
    </p>
  );
}

function Tile({ label, value, unit, hint }: { label: string; value: number | string; unit: string; hint: string }) {
  return (
    <div className="rounded-card border border-outline bg-surface-low p-4">
      <p className="text-label uppercase text-on-surface-variant">{label}</p>
      <p className="mt-1 text-on-surface-variant"><span className="text-2xl font-bold text-on-surface">{value}</span> {unit}</p>
      <p className="text-on-surface-variant">{hint}</p>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-control border border-outline p-3">
      <dt className="text-label text-on-surface-variant">{label}</dt>
      <dd className="font-semibold text-on-surface">{value}</dd>
    </div>
  );
}

function Row({ label, value, cls = "text-on-surface" }: { label: string; value: string; cls?: string }) {
  return (
    <div className={`flex justify-between font-semibold ${cls}`}>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}
