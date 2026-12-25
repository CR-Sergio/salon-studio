"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { EventDetailsForm } from "@/components/EventDetailsForm";
import { useConfirm } from "@/components/ConfirmDialog";
import { EventFinished } from "@/components/EventFinished";
import { GuestEditDialog } from "@/components/GuestEditDialog";
import { usePortal } from "@/components/PortalContext";
import { api, ApiError, PASS_NOT_SENT_LABEL, RSVP_LABEL, rsvpNow, rsvpNowLabel, type EventDetails, type EventSummary, type GuestRow, type ImportErrorRow, type RsvpStatus } from "@/lib/api";
import { plural, shortDate } from "@/lib/format";

// B03 · Lista de invitados y RSVP (Op §2.4; SPRINT11_DISENO §6.1). Importa el .xlsx (nombre, teléfono, grupo, mesa y pases;
// todo o nada, Q6) y manda las invitaciones por WhatsApp (un lote que no cabe en el cupo se rechaza completo, Q7).
// Q6: sin plantilla para descargar, sin alta manual y sin borrado de invitados (no están en los documentos).
const ERROR_LABEL: Record<string, string> = {
  REQUIRED: "falta el dato", BAD_PHONE: "teléfono no válido", DUPLICATE_IN_FILE: "teléfono repetido en el archivo",
  DUPLICATE_IN_EVENT: "teléfono que ya está en el evento", BAD_TABLE: "mesa no válida", BAD_PARTY_SIZE: "número de pases no válido",
  TOO_LONG: "texto demasiado largo", BAD_FILE: "no es un archivo .xlsx válido", EMPTY: "el archivo no trae invitados",
  FILE_TOO_LARGE: "el archivo es demasiado grande",
  UNKNOWN_COLUMN: "columna que no entiendo; si trae los pases o la mesa, llámala «Pases» o «Mesa», y si no, cámbiale el nombre",
};
const STATUS_CLS: Record<RsvpStatus, string> = {
  CONFIRMED: "bg-success-bg text-success", PENDING: "bg-gold-soft text-gold-ink", DECLINED: "bg-surface-high text-on-surface-variant",
};
type Flag = "" | "allergies" | "chair" | "no_table";

// El lote sale después de responder: la lista se vuelve a pedir hasta que esté entregado, con tope
const BATCH_POLL_MS = 3000;
const BATCH_WAIT_MS = 10 * 60_000;

const needsTable = (g: GuestRow) => g.table_number === null && rsvpNow(g) !== "DECLINED";

function movedText({ guest: g, tableChanged }: { guest: GuestRow; tableChanged: boolean }) {
  if (!g.pass_party_outdated) return `${g.first_name} ahora está en la mesa ${g.table_number}, pero su pase dice otra mesa.`;
  const size = `${g.first_name} ahora tiene ${plural(g.party_size, "pase", "pases")}`;
  return tableChanged && g.table_number !== null ? `${size} y está en la mesa ${g.table_number}, pero su pase dice otros datos.` : `${size}, pero su pase dice otra cantidad.`;
}

export default function GuestsPage() {
  const { id } = useParams<{ id: string }>();
  const { hasModule } = usePortal();
  const [guests, setGuests] = useState<GuestRow[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [listError, setListError] = useState("");
  const [batch, setBatch] = useState<{ ids: Set<string>; until: number } | null>(null);
  const [confirm, confirmDialog] = useConfirm();
  const [details, setDetails] = useState<EventDetails | null>(null);
  const [event, setEvent] = useState<EventSummary | null>(null);
  const [importErrors, setImportErrors] = useState<ImportErrorRow[]>([]);
  const [maxParty, setMaxParty] = useState<number>();
  const [overCapacity, setOverCapacity] = useState<{ people: number; limit: number } | null>(null);
  const [moved, setMoved] = useState<{ guest: GuestRow; tableChanged: boolean } | null>(null); // cambió de mesa o de pases y su pase dice lo anterior
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<GuestRow | null>(null);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState<RsvpStatus | "">("");
  const [group, setGroup] = useState("");
  const [flag, setFlag] = useState<Flag>("");

  const notices = useRef<HTMLDivElement>(null);
  useEffect(() => { // salen arriba de la tabla: quien guardó una fila de más abajo no los vería
    if (notice || error || listError || moved || overCapacity || importErrors.length) notices.current?.scrollIntoView({ block: "nearest" });
  }, [notice, error, listError, moved, overCapacity, importErrors]);

  const load = useCallback(() => api<GuestRow[]>(`/events/${id}/guests`, { cache: "no-store" })
    .then((rows) => {
      setGuests(rows);
      setLoaded(true);
      setListError("");
      return rows;
    })
    .catch(() => {
      setListError("No se pudo cargar la lista de invitados.");
      return null;
    }), [id]);

  useEffect(() => {
    if (!batch) return;
    const t = setInterval(async () => {
      const rows = await load();
      if (rows?.every((g) => !batch.ids.has(g.id) || g.invitation?.delivered) || Date.now() > batch.until) setBatch(null);
    }, BATCH_POLL_MS);
    return () => clearInterval(t);
  }, [batch, load]);

  useEffect(() => {
    load();
    api<EventSummary[]>("/events").then((all) => setEvent(all.find((e) => e.id === id) ?? null)).catch(() => undefined);
    api<EventDetails>(`/events/${id}/details`).then(setDetails).catch((e) => setError(e instanceof ApiError ? e.message : "Evento no encontrado"));
  }, [id, load]);

  /** Abre la fila como está ahora en el servidor, no como estaba al cargar la lista. */
  async function edit(g: GuestRow) {
    const fresh = await api<GuestRow[]>(`/events/${id}/guests`, { cache: "no-store" }).catch(() => null);
    if (fresh) setGuests(fresh);
    setEditing(fresh?.find((x) => x.id === g.id) ?? g);
  }

  const open = event?.status === "CONFIRMED";
  const people = (s?: RsvpStatus) => guests.filter((g) => !s || rsvpNow(g) === s).reduce((a, g) => a + g.party_size, 0);
  const groups = useMemo(() => [...new Set(guests.map((g) => g.group_name).filter(Boolean))] as string[], [guests]);
  const menu = details?.menu_options ?? [];
  const dishTotals = menu.map((m) => ({ ...m, count: guests.filter((g) => g.rsvp_status === "CONFIRMED").reduce((a, g) => a + (g.menu_counts[m.code] ?? 0), 0) }));
  const shown = guests.filter((g) =>
    (!status || rsvpNow(g) === status) && (!group || g.group_name === group) &&
    (flag !== "allergies" || !!g.allergies) && (flag !== "chair" || g.needs_high_chair) && (flag !== "no_table" || needsTable(g)) &&
    (!q || `${g.first_name} ${g.phone} ${g.group_name ?? ""} ${g.table_number ?? ""}`.toLowerCase().includes(q.toLowerCase())));

  async function importFile(file: File) {
    setBusy(true);
    setError("");
    setNotice("");
    setOverCapacity(null);
    setImportErrors([]);
    const body = new FormData();
    body.append("file", file);
    try {
      const r = await api<{ imported: number; over_capacity: { people: number; limit: number } | null }>(`/events/${id}/guests/import`, { method: "POST", body });
      setNotice(`Se ${r.imported === 1 ? "importó" : "importaron"} ${plural(r.imported, "fila", "filas")}.`);
      setOverCapacity(r.over_capacity);
      load();
    } catch (e) {
      const detail = (e instanceof ApiError ? e.detail : null) as { errors?: ImportErrorRow[]; max_party_size?: number } | null;
      setImportErrors(detail?.errors ?? []);
      setMaxParty(detail?.max_party_size);
      setError(e instanceof ApiError ? e.message : "No se pudo importar");
    } finally {
      setBusy(false);
    }
  }

  async function sendInvitations() {
    setBusy(true);
    const unsent = ((await load()) ?? guests).filter((g) => !g.invitation?.sent_at);
    const n = plural(unsent.length, "invitación", "invitaciones");
    if (unsent.length && !(await confirm({ title: "Enviar invitaciones", message: `Se ${unsent.length === 1 ? "manda" : "mandan"} ${n} por WhatsApp. Cada una usa un mensaje de tu plan y no se puede deshacer.`, confirmLabel: `Enviar ${n}` }))) {
      setBusy(false);
      return;
    }
    setError("");
    setNotice("");
    try {
      const r = await api<{ queued: number }>(`/events/${id}/invitations/send`, { method: "POST" });
      setNotice(r.queued ? `Se ${r.queued === 1 ? "está" : "están"} enviando ${plural(r.queued, "invitación", "invitaciones")} por WhatsApp.` : "Todas las filas ya recibieron su invitación.");
      if (r.queued) setBatch({ ids: new Set(unsent.map((g) => g.id)), until: Date.now() + BATCH_WAIT_MS });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "No se pudieron enviar las invitaciones");
    } finally {
      setBusy(false);
    }
  }

  async function resendPass(g: GuestRow) {
    setBusy(true);
    setError("");
    try {
      await api(`/events/${id}/guests/${g.id}/pass`, { method: "POST" });
      setMoved(null);
      setNotice(g.pass_party_outdated ? `El pase de ${g.first_name} salió con ${plural(g.party_size, "pase", "pases")}.` : `El pase de ${g.first_name} salió con la mesa ${g.table_number}.`);
      load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "No se pudo reenviar el pase");
    } finally {
      setBusy(false);
    }
  }

  const chip = (active: boolean) =>
    `whitespace-nowrap rounded-full border px-3 py-1 text-label ${active ? "border-navy bg-navy text-white" : "border-outline bg-surface text-on-surface hover:bg-surface-low"}`;

  const listAlert = listError && (
    <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-control bg-error-bg px-3 py-2 text-error">
      <p>{listError}{loaded && " Lo que ves puede estar atrasado."}</p>
      <button type="button" onClick={load} className="rounded-control border border-error px-3 py-1 font-semibold">Reintentar</button>
    </div>
  );
  // sin la primera carga no hay cifras que mostrar: un cero se leería como "se borró la lista"
  if (!loaded) return <main className="flex-1 px-4 pt-6 text-on-surface-variant md:px-8">{listAlert || "Cargando…"}</main>;

  return (
    <main className="flex-1 space-y-6 overflow-y-auto bg-background px-4 pb-10 pt-6 md:px-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-4xl text-on-surface">Lista de Invitados &amp; RSVP</h1>
          <p className="mt-2 max-w-2xl text-on-surface-variant">Asistencias, platillos, alergias y mesa de cada invitado. Cada fila puede cubrir varios pases.</p>
        </div>
        {open && <div className="flex flex-wrap gap-3">
          <label className={`flex cursor-pointer items-center gap-2 rounded-control border border-outline bg-surface px-4 py-2 font-semibold text-on-surface shadow-card hover:bg-surface-low ${busy ? "pointer-events-none opacity-60" : ""}`}>
            <span className="material-symbols-outlined" aria-hidden>upload_file</span>
            Importar Excel (.xlsx)
            <input type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" className="sr-only"
              onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) importFile(f); }} />
          </label>
          {hasModule("WHATSAPP_INVITADOS") && (
            <button type="button" disabled={busy || guests.length === 0} onClick={sendInvitations}
              className="flex items-center gap-2 rounded-control bg-gold px-4 py-2 font-semibold text-white shadow-card hover:bg-gold-ink disabled:opacity-60">
              <span className="material-symbols-outlined" aria-hidden>chat</span>
              Enviar invitaciones por WhatsApp
            </button>
          )}
        </div>}
      </div>
      {open && <p className="text-label font-normal text-on-surface-variant">Columnas: Nombre, Teléfono, Grupo, Mesa y Pases. Solo Nombre y Teléfono son obligatorias.</p>}
      {event && <EventFinished event={event} />}

      <div ref={notices} className="scroll-mt-4 space-y-3 empty:hidden">
      {listAlert}
      {notice && <p role="status" className="rounded-control bg-success-bg px-3 py-2 text-success">{notice}</p>}
      {error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{error}</p>}
      {overCapacity && (
        <p role="alert" className="rounded-control bg-gold-soft px-3 py-2 text-gold-ink">
          La lista suma {overCapacity.people} personas y el aforo contratado, con su tolerancia, es de {overCapacity.limit}. La lista se guardó completa.
        </p>
      )}
      {moved && (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-control bg-gold-soft px-3 py-2 text-gold-ink">
          <p>{movedText(moved)} El pase sigue sirviendo para entrar; reenviarlo es opcional y usa un mensaje de WhatsApp.</p>
          <span className="flex gap-2">
            <button type="button" disabled={busy} onClick={() => resendPass(moved.guest)} className="rounded-control bg-navy px-3 py-1 font-semibold text-white disabled:opacity-60">Reenviar pase</button>
            <button type="button" onClick={() => setMoved(null)} className="rounded-control border border-gold-ink px-3 py-1 font-semibold">Ahora no</button>
          </span>
        </div>
      )}
      {importErrors.length > 0 && (
        <section aria-label="Errores del archivo" className="rounded-card border border-error/40 bg-surface p-4">
          <p className="font-semibold text-error">No se guardó nada. Corrige estas filas y vuelve a subir el archivo:</p>
          <ul className="mt-2 list-disc pl-6 text-on-surface">
            {importErrors.map((x, i) => (
              <li key={i}>{x.row > 0 ? `Fila ${x.row}` : "Archivo"} · {x.field}: {x.code === "BAD_PARTY_SIZE" && maxParty ? `pases de 1 a ${maxParty}` : ERROR_LABEL[x.code] ?? x.code}</li>
            ))}
          </ul>
        </section>
      )}
      </div>

      {details && open && (
        <details open={!details.configured} className="rounded-card border border-outline bg-surface p-5 shadow-card">
          <summary className="cursor-pointer text-card text-on-surface">
            Datos del evento {details.configured ? `· ${details.host_names}${details.rsvp_deadline ? ` · confirmar antes del ${shortDate(details.rsvp_deadline)}` : ""}` : "(complétalos antes de enviar invitaciones)"}
          </summary>
          <div className="mt-4">
            <EventDetailsForm key={String(details.configured)} eventId={id} details={details} onSaved={(d) => { setError(""); setDetails(d); }} />
          </div>
        </details>
      )}

      <div className="grid gap-6 xl:grid-cols-[1.4fr_1fr]">
        <section aria-labelledby="estatus-title" className="rounded-card border border-outline bg-surface p-5 shadow-card">
          <h2 id="estatus-title" className="text-card text-on-surface">Estatus general de confirmación</h2>
          <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
            {([["Total invitados", people(), "bg-surface-low text-on-surface"], ["Confirmados", people("CONFIRMED"), "bg-success-bg text-success"],
              ["Pendientes", people("PENDING"), "bg-[#FFF8E6] text-gold-ink"], ["No asistirán", people("DECLINED"), "bg-surface-low text-on-surface-variant"]] as const)
              .map(([label, n, cls]) => (
                <div key={label} className={`rounded-card p-3 ${cls}`}>
                  <p className="text-label">{label}</p>
                  <p className="font-display text-3xl">{n}</p>
                  <p className="text-label font-normal">personas</p>
                </div>
              ))}
          </div>
        </section>
        <section aria-labelledby="menu-title" className="rounded-card border border-outline bg-surface p-5 shadow-card">
          <h2 id="menu-title" className="text-card text-on-surface">Selección de menú para banquete</h2>
          <ul className="mt-3 space-y-2">
            {dishTotals.map((m) => (
              <li key={m.code} className="flex justify-between rounded-control bg-surface-low px-3 py-2">
                <span>{m.name}</span>
                <span><strong>{m.count}</strong> platos</span>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section aria-label="Invitados" className="rounded-card border border-outline bg-surface shadow-card">
        <div className="space-y-3 border-b border-outline p-4">
          <div className="flex flex-wrap items-center gap-3">
            <label className="relative min-w-0 flex-1 basis-72">
              <span className="sr-only">Buscar invitado</span>
              <span className="material-symbols-outlined absolute left-3 top-2 text-on-surface-variant" aria-hidden>search</span>
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar por nombre, familia, teléfono o mesa…"
                className="h-10 w-full rounded-control border border-outline bg-background pl-10 pr-3" />
            </label>
            <div role="group" aria-label="Estado RSVP" className="flex flex-wrap gap-1">
              {(["", "CONFIRMED", "PENDING", "DECLINED"] as const).map((s) => (
                <button key={s || "todos"} type="button" aria-pressed={status === s} onClick={() => setStatus(s)} className={chip(status === s)}>
                  {s ? RSVP_LABEL[s] : "Todos"} ({guests.filter((g) => !s || rsvpNow(g) === s).length})
                </button>
              ))}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-label text-on-surface-variant">GRUPO:</span>
            <button type="button" aria-pressed={!group} onClick={() => setGroup("")} className={chip(!group)}>Todos los grupos</button>
            {groups.map((g) => (
              <button key={g} type="button" aria-pressed={group === g} onClick={() => setGroup(g)} className={chip(group === g)}>
                {g} ({guests.filter((x) => x.group_name === g).length})
              </button>
            ))}
            <span className="mx-2 hidden h-5 w-px bg-outline 2xl:block" />
            {([["allergies", "Con alergias", (g: GuestRow) => !!g.allergies], ["chair", "Silla para bebé", (g: GuestRow) => g.needs_high_chair],
              ["no_table", "Sin mesa asignada", needsTable]] as const).map(([f, label, test]) => (
              <button key={f} type="button" aria-pressed={flag === f} onClick={() => setFlag(flag === f ? "" : f)} className={chip(flag === f)}>
                {label} ({guests.filter(test).length})
              </button>
            ))}
          </div>
        </div>
        <div className="relative overflow-x-auto"><table className="w-full text-left">
          <thead className="bg-surface-low text-label uppercase text-on-surface-variant">
            <tr>
              <th className="py-3 pl-4 pr-3">Invitado / teléfono</th><th className="px-3 py-3">Grupo</th><th className="px-3 py-3">Pases</th>
              <th className="px-3 py-3">Estado RSVP</th><th className="px-3 py-3">Platillo</th><th className="px-3 py-3">Mesa</th>
              <th className="px-3 py-3">Alergias</th><th className="px-3 py-3">Silla bebé</th><th className="px-3 py-3">WhatsApp</th>
              <th className="sticky right-0 bg-surface-low px-2 py-3"><span className="sr-only">Acciones</span></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-outline/60">
            {shown.map((g) => (
              <tr key={g.id} data-testid="guest-row">
                <td className="min-w-40 py-3 pl-4 pr-3">
                  <p className={`font-semibold ${rsvpNow(g) === "DECLINED" ? "line-through text-on-surface-variant" : "text-on-surface"}`}>{g.first_name}</p>
                  <p className="text-label font-normal text-on-surface-variant">{g.phone}</p>
                  <p className="mt-1 flex flex-wrap items-center gap-2 text-label xl:hidden">
                    <span className={`rounded-full px-2 py-0.5 ${STATUS_CLS[rsvpNow(g)]}`}>{rsvpNowLabel(g)}</span>
                    <span className="whitespace-nowrap text-on-surface">{g.table_number ? `Mesa ${g.table_number}` : "Sin mesa"}</span>
                  </p>
                </td>
                <td className="px-3 py-3">{g.group_name && <span className="whitespace-nowrap rounded-control bg-surface-low px-2 py-1 text-label">{g.group_name}</span>}</td>
                <td className="px-3 py-3">{g.party_size}</td>
                <td className="px-3 py-3"><span className={`whitespace-nowrap rounded-full px-3 py-1 text-label ${STATUS_CLS[rsvpNow(g)]}`}>{rsvpNowLabel(g)}</span></td>
                <td className="px-3 py-3">
                  {Object.keys(g.menu_counts).length ? (
                    menu.filter((m) => g.menu_counts[m.code]).map((m) => <p key={m.code}>{m.name} ×{g.menu_counts[m.code]}</p>)
                  ) : (
                    <span className="whitespace-nowrap italic text-on-surface-variant">Sin elección</span>
                  )}
                </td>
                <td className="whitespace-nowrap px-3 py-3">{g.table_number ? `Mesa ${g.table_number}` : <span className="whitespace-nowrap rounded-control bg-surface-low px-2 py-1 text-label">Sin asignar</span>}</td>
                <td className="px-3 py-3">{g.allergies ? <span className="rounded-control bg-error-bg px-2 py-1 text-label text-error">{g.allergies}</span> : "—"}</td>
                <td className="px-3 py-3">{g.needs_high_chair ? "Sí" : "—"}</td>
                <td className="whitespace-nowrap px-3 py-3 text-label">
                  {!g.invitation?.sent_at ? "Sin enviar" : g.invitation.confirmed_at ? "Respondida" : g.invitation.delivered ? "Enviada" : "Enviando"}
                  {g.late_rsvp_at && <p className="text-gold-ink">Respondió tarde</p>}
                </td>
                <td className="sticky right-0 bg-surface px-2 py-3">
                  {open && (
                    <button type="button" onClick={() => edit(g)} aria-label={`Editar a ${g.first_name}`} className="rounded-control p-2 hover:bg-surface-low">
                      <span className="material-symbols-outlined" aria-hidden>edit</span>
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
        <p className="p-4 text-on-surface-variant">Mostrando {shown.length} de {plural(guests.length, "fila", "filas")} ({people()} personas)</p>
      </section>

      <GuestEditDialog eventId={id} guest={editing} menu={menu} onClose={() => setEditing(null)} onStale={edit}
        onSaved={(g) => {
          setNotice("");
          setError("");
          const before = guests.find((x) => x.id === g.id);
          setGuests((all) => all.map((x) => (x.id === g.id ? g : x)));
          const tableChanged = g.table_number !== before?.table_number;
          const changed = tableChanged || g.party_size !== before?.party_size;
          setMoved(hasModule("WHATSAPP_INVITADOS") && g.pass_outdated && changed ? { guest: g, tableChanged } : null);
          // Q25: confirmar a mano manda el pase por WhatsApp; si no sale, B01 lo marca "sin pase enviado"
          if (g.pass_not_sent === "MODULE_NOT_ENABLED") setNotice(`${g.first_name} quedó confirmada.`);
          else if (g.pass_not_sent) setError(`${g.first_name} quedó confirmada, pero su pase no salió por WhatsApp: ${PASS_NOT_SENT_LABEL[g.pass_not_sent] ?? "inténtalo desde el panel"}. Reenvíalo desde el panel del evento.`);
          else if (g.pass_not_sent === null) setNotice(`${g.first_name} quedó confirmada y su pase salió por WhatsApp.`);
        }} />
      {confirmDialog}
    </main>
  );
}
