"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useConfirm } from "@/components/ConfirmDialog";
import { EventFinished } from "@/components/EventFinished";
import type { Selection } from "@/components/floor/FloorPlan";
import { ElementEditor, TableEditor } from "@/components/floor/PieceEditor";
import { UnseatedPanel } from "@/components/floor/UnseatedPanel";
import { usePortal } from "@/components/PortalContext";
import { api, rsvpNow, type EventDetails, type GuestRow, type MenuOption } from "@/lib/api";
import { plural, shortDate } from "@/lib/format";
import {
  ELEMENT_PRESET, type ElementKind, findSpot, fitsRoom, keepInside, type Plan, type PlanElement, type PlanTable, type Room, TABLE_PRESET, type TableShape, warnings, type Warning,
} from "@/lib/layout-geometry";
import { useLayout } from "@/lib/use-layout";
import { useLeaveGuard } from "@/lib/use-leave-guard";

// Mockup B02 · Croquis de mesas (Operativo §2.4; SRS §6 Fase 4; docs/FASE4_DISENO.md §4). Se guarda solo.
// Sin asiento por asiento ("Puesto 01") ni preferencias de menú en el reparto: los documentos no los piden (DECISIONES 23/12/2026).
const FloorPlan = dynamic(() => import("@/components/floor/FloorPlan"), { ssr: false, loading: () => <p className="p-6 text-on-surface-variant">Cargando el plano…</p> });

const TABLES: { shape: TableShape; label: string; icon: string }[] = [
  { shape: "ROUND", label: "Redonda", icon: "circle" }, { shape: "RECTANGULAR", label: "Rectangular", icon: "rectangle" }, { shape: "VIP", label: "Mesa de honor VIP", icon: "stars" },
];
const ELEMENTS: { kind: ElementKind; icon: string }[] = [
  { kind: "STAGE", icon: "speaker" }, { kind: "DANCE_FLOOR", icon: "nightlife" }, { kind: "BAR", icon: "local_bar" }, { kind: "ENTRANCE", icon: "door_front" },
];
const [MAX_TABLES, MAX_ELEMENTS] = [300, 30]; // los topes de LayoutIn
const ZOOMS = [0.5, 0.75, 1, 1.25, 1.5, 2, 3];
const TOOL = "inline-flex min-h-touch items-center gap-2 rounded-full border border-outline bg-surface px-3.5 font-medium text-on-surface hover:bg-surface-low disabled:cursor-not-allowed disabled:opacity-40";

const warningText = (w: Warning) =>
  w.kind === "AISLE" ? `Pasillo de meseros estrecho (${w.aisle_m.toFixed(2)} m, mínimo 1.20 m) entre las mesas ${w.tables[0]} y ${w.tables[1]}`
    : w.kind === "OVERLAP" ? `Las mesas ${w.tables[0]} y ${w.tables[1]} se enciman`
      : w.kind === "ON_ELEMENT" ? `La mesa ${w.table} está encima de ${w.element}` : `${w.name} quedó fuera del recinto`;
const tablesOf = (w: Warning) => (w.kind === "ON_ELEMENT" ? [w.table] : w.kind === "OUTSIDE" ? ("table" in w.piece ? [w.piece.table] : []) : w.tables);
const pieceOf = (w: Warning): NonNullable<Selection> => (w.kind === "OUTSIDE" ? w.piece : { table: tablesOf(w)[0] });
/** Quien toca el plano en un teléfono no sale del campo que estaba escribiendo: lo escrito se aplica a su pieza antes de elegir otra. */
const finishTyping = () => { if (document.activeElement instanceof HTMLInputElement) document.activeElement.blur(); };

export default function LayoutPage() {
  const { id } = useParams<{ id: string }>();
  const { hasModule, user } = usePortal();
  const enabled = hasModule("CROQUIS_2D");
  if (!enabled) return <main className="flex-1 px-4 pt-6 text-on-surface-variant md:px-8">El croquis de mesas no está en el plan de tu salón.</main>;
  return <LayoutEditor eventId={id} role={user.role} />;
}

function LayoutEditor({ eventId, role }: { eventId: string; role: string }) {
  const editor = useLayout(eventId);
  const { layout, plan, change, seatedAt, pending } = editor;
  const [listed, setListed] = useState<GuestRow[] | null>(null);
  const guests = listed ?? [];
  const asked = useRef(0);
  const [menu, setMenu] = useState<MenuOption[]>([]);
  const [selection, choose] = useState<Selection>(null);
  const setSelection = useCallback((s: Selection) => { finishTyping(); choose(s); }, []);
  const [zoom, setZoom] = useState(1);
  const [notice, setNotice] = useState("");
  const [confirm, confirmDialog] = useConfirm();

  const loadGuests = useCallback(() => {
    const mine = ++asked.current; // una respuesta vieja que llega tarde no pisa a la nueva
    api<GuestRow[]>(`/events/${eventId}/guests`, { cache: "no-store" }).then((all) => { if (mine === asked.current) setListed(all.filter((g) => rsvpNow(g) !== "DECLINED")); }).catch(() => undefined);
  }, [eventId]);
  useEffect(() => {
    api<EventDetails>(`/events/${eventId}/details`).then((d) => setMenu(d.menu_options)).catch(() => undefined);
  }, [eventId]);
  useEffect(loadGuests, [loadGuests, editor.reloads, editor.seating]); // si otra persona cambió el croquis o sentó a alguien, la lista también
  useLeaveGuard(editor.dirty && editor.error !== "", confirm, { message: "Tu último cambio no llegó al servidor. Si sales, se guarda cuando vuelvas a abrir este croquis en esta pestaña.", confirmLabel: "Salir" });

  const size = layout?.room;
  const room = useMemo<Room | null>(() => (size?.length_m && size.width_m ? { length_m: size.length_m, width_m: size.width_m } : null), [size?.length_m, size?.width_m]);
  const alerts = useMemo(() => (room ? warnings(plan, room) : []), [plan, room]);
  const alerted = useMemo(() => new Set(alerts.flatMap(tablesOf)), [alerts]);

  if (!layout) return <main className="flex-1 px-4 pt-6 text-on-surface-variant md:px-8">{editor.error || "Cargando…"}</main>;
  const { event } = layout;
  const editable = event.status === "CONFIRMED";
  const table = selection && "table" in selection ? plan.tables.find((t) => t.number === selection.table) ?? null : null;
  const elementIndex = selection && "element" in selection ? selection.element : -1;
  const element = plan.elements[elementIndex] ?? null;
  const total = guests.reduce((a, g) => a + g.party_size, 0);
  const waiting = guests.filter((g) => g.table_number === null);
  const seated = total - waiting.reduce((a, g) => a + g.party_size, 0);
  const seats = plan.tables.reduce((a, t) => a + t.seats, 0);

  const edit = (next: (current: Plan) => Plan) => { setNotice(""); change(next); };
  const setTable = (t: PlanTable) => edit((p) => ({ ...p, tables: p.tables.map((x) => (x.number === t.number ? t : x)) }));
  const setElement = (e: PlanElement, i = elementIndex) => edit((p) => ({ ...p, elements: p.elements.map((x, j) => (j === i ? e : x)) }));

  function shrinkToRoom<T extends PlanTable | PlanElement>(r: Room, p: T): T {
    if (fitsRoom(r, p)) return p;
    const length_m = Math.min(p.length_m, r.length_m);
    return { ...p, length_m, width_m: "shape" in p && p.shape === "ROUND" ? length_m : Math.min(p.width_m, r.width_m) };
  }

  function newTable(r: Room, current: Plan, number: number, shape: TableShape, name: string | null, atLeast = 0): PlanTable {
    const preset = TABLE_PRESET[shape];
    return findSpot(r, current, shrinkToRoom(r, { number, name, shape, x_m: 0, y_m: 0, rotation_deg: 0, ...preset, seats: Math.min(40, Math.max(preset.seats, atLeast)) }));
  }

  function addTable(shape: TableShape) {
    finishTyping();
    const number = editor.nextNumber;
    edit((p) => ({ ...p, tables: [...p.tables, newTable(room!, p, number, shape, null)] }));
    setSelection({ table: number });
  }

  function addElement(kind: ElementKind) {
    finishTyping();
    const same = plan.elements.filter((e) => e.kind === kind).length;
    const preset = ELEMENT_PRESET[kind];
    const piece = shrinkToRoom(room!, { kind, x_m: 0, y_m: 0, rotation_deg: 0, ...preset, name: same ? `${preset.name} ${same + 1}` : preset.name });
    edit((p) => ({ ...p, elements: [...p.elements, findSpot(room!, p, piece)] }));
    setSelection({ element: plan.elements.length });
  }

  function placePending() {
    edit((current) => pending.reduce((p, t) => ({ ...p, tables: [...p.tables, newTable(room!, p, t.number, "ROUND", t.name, t.seated)] }), current));
  }

  function show(w: Warning) {
    const which = pieceOf(w);
    setSelection(which);
    if (w.kind !== "OUTSIDE" || !editable) return;
    const back = <T extends PlanTable | PlanElement>(p: T) => keepInside(room!, shrinkToRoom(room!, p));
    if ("table" in which) setTable(back(plan.tables.find((t) => t.number === which.table)!));
    else setElement(back(plan.elements[which.element]), which.element);
  }

  function rotate() {
    const turn = <T extends PlanTable | PlanElement>(p: T): T | null => {
      for (const step of [45, 90]) { // en un recinto angosto puede caber a 90° y no a 45°
        const turned = { ...p, rotation_deg: (p.rotation_deg + step) % 360 };
        if (fitsRoom(room!, turned)) return keepInside(room!, turned);
      }
      return null;
    };
    const [t, e] = [table && turn(table), element && turn(element)];
    if (t) setTable(t);
    if (e) setElement(e);
  }

  async function removeTable(t: PlanTable) {
    const here = guests.filter((g) => g.table_number === t.number);
    if (here.length) {
      const people = here.reduce((a, g) => a + g.party_size, 0);
      if (!(await confirm({ title: `Quitar la mesa ${t.number}`, message: `${plural(people, "persona queda", "personas quedan")} sin mesa.`, confirmLabel: "Quitar mesa" }))) return;
      if (!(await seatThem(here, null))) return;
    }
    edit((p) => ({ ...p, tables: p.tables.filter((x) => x.number !== t.number) }));
    setSelection(null);
  }

  async function seatThem(rows: GuestRow[], number: number | null) {
    const done = await editor.seat(rows, number);
    if (done) setListed((all) => all && all.map((g) => (rows.some((r) => r.id === g.id) ? { ...g, table_number: number } : g)));
    loadGuests();
    return !!done;
  }

  function seat(g: GuestRow, number: number | null) {
    setNotice("");
    void seatThem([g], number);
  }

  async function autoSeat() {
    const r = await editor.autoSeat();
    loadGuests();
    if (!r) return;
    const free = r.tables.reduce((a, t) => a + (t.placed && t.shape !== "VIP" ? Math.max(0, t.seats - t.seated) : 0), 0);
    const why = free < r.unassigned_people ? "faltan lugares" : "ninguna mesa tiene suficientes lugares juntos";
    setNotice(`${r.assigned_people === 1 ? "Se sentó" : "Se sentaron"} ${plural(r.assigned_people, "persona", "personas")}.${r.unassigned_people ? ` ${plural(r.unassigned_people, "sigue", "siguen")} sin mesa: ${why}.` : ""}`);
  }

  const zoomBy = (step: number) => setZoom((z) => ZOOMS[Math.min(ZOOMS.length - 1, Math.max(0, ZOOMS.indexOf(z) + step))]);

  return (
    <main className="flex-1 space-y-4 overflow-y-auto bg-background px-4 pb-10 pt-6 md:px-8">
      {confirmDialog}
      <nav aria-label="Ruta" className="flex flex-wrap items-center gap-2 text-on-surface-variant">
        <Link href="/eventos" className="hover:underline">Eventos</Link>
        <span className="material-symbols-outlined text-base" aria-hidden>chevron_right</span>
        <Link href={`/eventos/${eventId}`} className="hover:underline">{event.title}</Link>
        <span className="material-symbols-outlined text-base" aria-hidden>chevron_right</span>
        <span aria-current="page" className="text-on-surface">Croquis de mesas</span>
      </nav>
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-[32px] leading-10 md:text-[40px] md:leading-[48px] text-on-surface">Croquis de mesas</h1>
          <p className="mt-1 text-on-surface-variant">
            {layout.room.name}{room ? ` · ${room.length_m} × ${room.width_m} m · cuadrícula de 1 m` : ""} · {shortDate(event.event_date)}
          </p>
        </div>
        {editable && room && <p role="status" data-testid="b02-guardado" className="text-on-surface-variant">{editor.dirty && editor.error ? "Sin guardar" : editor.saving || editor.dirty ? "Guardando…" : "Todo guardado"}</p>}
      </header>
      <EventFinished event={event} />
      {editor.error && <p role="alert" className="rounded-control bg-error-bg px-3 py-2 text-error">{editor.error}</p>}
      {notice && <p role="status" className="rounded-control bg-success-bg px-3 py-2 text-success">{notice}</p>}

      {!room ? (
        <section className="rounded-card border border-outline bg-surface p-8 text-center shadow-card">
          <span className="material-symbols-outlined text-4xl text-gold" aria-hidden>straighten</span>
          <h2 className="mt-2 text-card text-on-surface">Faltan las medidas del recinto</h2>
          <p className="mt-1 text-on-surface-variant">El croquis se dibuja a escala: necesita el largo y el ancho de {layout.room.name}.</p>
          {role !== "ADMIN" ? <p className="mt-3 text-on-surface">{role === "HOST" ? "Pídele al salón que las capture." : "Pídele a un administrador que las capture en Recintos."}</p>
            : <Link href="/recintos" className="mt-4 inline-flex min-h-touch items-center rounded-full bg-gold px-4 font-medium text-white hover:bg-gold-ink">Capturar en Recintos</Link>}
        </section>
      ) : (
        <>
          <div role="toolbar" aria-label="Herramientas del croquis" className="flex items-center gap-2 overflow-x-auto pb-1 md:flex-wrap md:overflow-visible md:pb-0 [&>*]:shrink-0">
            {editable && <>
              {TABLES.map((t) => (
                <button key={t.shape} type="button" onClick={() => addTable(t.shape)} disabled={plan.tables.length >= MAX_TABLES} aria-label={`Agregar mesa: ${t.label}`} className={TOOL}>
                  <span className="material-symbols-outlined text-gold" aria-hidden>{t.icon}</span>{t.label} <span className="font-normal text-on-surface-variant">{TABLE_PRESET[t.shape].seats} pax</span>
                </button>
              ))}
              {ELEMENTS.map((e) => (
                <button key={e.kind} type="button" onClick={() => addElement(e.kind)} disabled={plan.elements.length >= MAX_ELEMENTS} aria-label={`Agregar: ${ELEMENT_PRESET[e.kind].name}`} className={TOOL}>
                  <span className="material-symbols-outlined text-gold" aria-hidden>{e.icon}</span>{ELEMENT_PRESET[e.kind].name}
                </button>
              ))}
              <IconTool label="Girar 45 grados" icon="rotate_right" onClick={rotate} disabled={!element && (!table || table.shape === "ROUND")} />
              <IconTool label="Deshacer" icon="undo" onClick={() => editor.undo?.()} disabled={!editor.undo} />
              <IconTool label="Rehacer" icon="redo" onClick={() => editor.redo?.()} disabled={!editor.redo} />
            </>}
            <IconTool label="Alejar" icon="remove" onClick={() => zoomBy(-1)} disabled={zoom === ZOOMS[0]} />
            <span className="w-12 text-center text-on-surface" aria-label="Acercamiento">{Math.round(zoom * 100)}%</span>
            <IconTool label="Acercar" icon="add" onClick={() => zoomBy(1)} disabled={zoom === ZOOMS.at(-1)} />
          </div>

          <p data-testid="b02-contadores" className="flex flex-wrap gap-x-4 gap-y-1 text-on-surface">
            <span><strong>{plan.tables.length}</strong> {plan.tables.length === 1 ? "mesa montada" : "mesas montadas"} con {plural(seats, "lugar", "lugares")}</span>
            <span><strong>{seated}/{total}</strong> personas con mesa</span>
          </p>

          {pending.length > 0 && (
            <div role="note" className="flex flex-wrap items-center gap-3 rounded-card bg-ambar-bg p-4 text-ambar">
              <p className="min-w-0 flex-1">{pending.length === 1 ? "Una mesa de tu lista todavía no está en el plano" : `${pending.length} mesas de tu lista todavía no están en el plano`}: {pending.map((p) => p.number).join(", ")}.</p>
              {editable && <button type="button" onClick={placePending} className="min-h-touch rounded-full bg-gold px-4 font-medium text-white hover:bg-gold-ink">{pending.length === 1 ? "Colocarla" : "Colocarlas"}</button>}
            </div>
          )}
          {alerts.length > 0 && <Alerts alerts={alerts} onShow={show} />}

          <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_22rem]">
            <div className="min-w-0 space-y-4">
              <FloorPlan room={room} plan={plan} zoom={zoom} selection={selection} alerted={alerted} seatedAt={seatedAt} editable={editable} onSelect={setSelection}
                onMove={(which, x_m, y_m) => {
                  if ("table" in which) { const t = plan.tables.find((x) => x.number === which.table); if (t) setTable(keepInside(room, { ...t, x_m, y_m })); }
                  else setElement(keepInside(room, { ...plan.elements[which.element], x_m, y_m }), which.element);
                }} />
              {plan.tables.length + plan.elements.length === 0 && <p className="text-on-surface-variant">El plano está vacío. {editable ? "Agrega el escenario, la pista y las mesas con los botones de arriba; luego arrástralas a su lugar." : ""}</p>}
              {plan.tables.length + plan.elements.length > 0 && (
                <label className="flex flex-wrap items-center gap-2 text-on-surface-variant">
                  Ver la ficha de
                  <select value={table ? `t${table.number}` : element ? `e${elementIndex}` : ""} className="h-10 min-w-0 rounded-control border border-outline bg-surface px-3 text-on-surface"
                    onChange={(e) => setSelection(e.target.value === "" ? null : e.target.value[0] === "t" ? { table: Number(e.target.value.slice(1)) } : { element: Number(e.target.value.slice(1)) })}>
                    <option value="">Elige una mesa o elemento</option>
                    {plan.tables.map((t) => <option key={t.number} value={`t${t.number}`}>Mesa {t.number}{t.name ? ` · ${t.name}` : ""}</option>)}
                    {plan.elements.map((e, i) => <option key={i} value={`e${i}`}>{e.name}</option>)}
                  </select>
                </label>
              )}
              {table && <TableEditor key={table.number} piece={table} room={room} editable={editable} seated={seatedAt(table.number)} guests={guests.filter((g) => g.table_number === table.number)} menu={menu}
                onChange={setTable} onRemove={() => removeTable(table)} onUnseat={(g) => seat(g, null)} />}
              {element && <ElementEditor key={`${elementIndex} ${plan.elements.length}`} piece={element} room={room} editable={editable} onChange={(e) => setElement(e)}
                onRemove={() => { edit((p) => ({ ...p, elements: p.elements.filter((_, i) => i !== elementIndex) })); setSelection(null); }} />}
            </div>
            <UnseatedPanel loaded={listed !== null} empty={guests.length === 0} guests={waiting} menu={menu} table={table?.number ?? null} free={table ? table.seats - seatedAt(table.number) : 0} editable={editable} busy={editor.saving}
              canAuto={plan.tables.some((t) => t.shape !== "VIP")} onSeat={(g) => table && seat(g, table.number)} onAuto={autoSeat} />
          </div>
        </>
      )}
    </main>
  );
}

function IconTool({ label, icon, onClick, disabled }: { label: string; icon: string; onClick: () => void; disabled: boolean }) {
  return (
    <button type="button" aria-label={label} title={label} onClick={onClick} disabled={disabled} className={`${TOOL} w-touch justify-center px-0`}>
      <span className="material-symbols-outlined" aria-hidden>{icon}</span>
    </button>
  );
}

function Alerts({ alerts, onShow }: { alerts: Warning[]; onShow: (w: Warning) => void }) {
  const [first, ...more] = alerts;
  const row = (w: Warning) => (
    <span className="flex flex-wrap items-center gap-x-3">
      <span className="min-w-0">{warningText(w)}.</span>
      <button type="button" onClick={() => onShow(w)} aria-label={`Ajustar: ${warningText(w)}`} className="font-medium underline">Ajustar</button>
    </span>
  );
  return (
    <div role="note" data-testid="b02-alerta" className="rounded-card bg-error-bg p-4 text-error">
      <div className="flex items-start gap-2"><span className="material-symbols-outlined" aria-hidden>warning</span><div className="min-w-0"><strong>Alerta de servicio</strong>{row(first)}</div></div>
      {more.length > 0 && (
        <details className="mt-2 pl-8">
          <summary className="cursor-pointer font-medium">{plural(more.length, "aviso más", "avisos más")}</summary>
          <ul className="mt-1 max-h-40 space-y-1 overflow-y-auto">{more.map((w) => <li key={warningText(w)}>{row(w)}</li>)}</ul>
        </details>
      )}
    </div>
  );
}
