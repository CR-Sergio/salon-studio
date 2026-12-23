import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, type EventLayout } from "@/lib/api";
import { type Plan, samePlan } from "@/lib/layout-geometry";

const SAVE_MS = 500;
const MAX_UNDO = 50;
const KEEPALIVE_BYTES = 60_000; // el navegador rechaza más de 64 KB al salir de la página
const EMPTY: Plan = { tables: [], elements: [] };

const planOf = (l: EventLayout): Plan => ({
  tables: l.tables.flatMap((t) => (t.placed
    ? [{ number: t.number, name: t.name, shape: t.shape, x_m: t.x_m, y_m: t.y_m, length_m: t.length_m, width_m: t.width_m, rotation_deg: t.rotation_deg, seats: t.seats }]
    : [])),
  elements: l.elements.map((e) => ({ kind: e.kind, name: e.name, x_m: e.x_m, y_m: e.y_m, length_m: e.length_m, width_m: e.width_m, rotation_deg: e.rotation_deg })),
});
const tidy = (p: Plan): Plan => ({ ...p, tables: [...p.tables].sort((a, b) => a.number - b.number) });

/** El croquis en pantalla y su guardado automático (B02). Los guardados van de uno en uno; el servidor manda si alguien más lo cambió. */
export function useLayout(eventId: string) {
  const [layout, setLayout] = useState<EventLayout | null>(null);
  const [plan, setPlan] = useState<Plan>(EMPTY);
  const [history, setHistory] = useState<{ past: Plan[]; future: Plan[] }>({ past: [], future: [] });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const planRef = useRef(EMPTY);
  const saved = useRef<{ layout: EventLayout; plan: Plan } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const queue = useRef<Promise<unknown>>(Promise.resolve());

  const show = useCallback((next: Plan) => { planRef.current = next; setPlan(next); }, []);
  const isDirty = () => saved.current !== null && !samePlan(planRef.current, saved.current.plan);

  const adopt = useCallback((next: EventLayout) => {
    const keepEditing = isDirty() && saved.current !== null;
    saved.current = { layout: next, plan: planOf(next) };
    setLayout(next);
    if (!keepEditing) show(planOf(next));
  }, [show]);

  const reload = useCallback(async () => {
    const next = await api<EventLayout>(`/events/${eventId}/layout`, { cache: "no-store" });
    saved.current = null;
    adopt(next);
    setHistory({ past: [], future: [] });
  }, [eventId, adopt]);

  const save = useCallback(async () => {
    while (isDirty()) {
      const { layout: base, plan: before } = saved.current!;
      const sent = planRef.current;
      const kept = new Set(sent.tables.map((t) => t.number));
      const body = JSON.stringify({ version: base.version, ...sent, removed: before.tables.map((t) => t.number).filter((n) => !kept.has(n)) });
      const next = await api<EventLayout>(`/events/${eventId}/layout`, { method: "PUT", body, keepalive: body.length < KEEPALIVE_BYTES });
      if (planRef.current === sent) planRef.current = planOf(next);
      const editing = planRef.current;
      saved.current = { layout: next, plan: planOf(next) };
      setLayout(next);
      show(editing);
    }
  }, [eventId, show]);

  /** Guarda lo pendiente y luego hace `step`; si algo falla, muestra por qué y vuelve a lo que tiene el servidor. */
  const inOrder = useCallback((step?: () => Promise<void>): Promise<boolean> => {
    clearTimeout(timer.current);
    const run = queue.current.then(async () => {
      setSaving(true);
      try {
        await save();
        await step?.();
        return true;
      } catch (e) {
        setError(e instanceof ApiError ? e.message : "No se pudo guardar el croquis");
        if (!(e instanceof ApiError && e.status === 0)) await reload().catch(() => undefined); // sin conexión se conserva lo que se ve
        return false;
      } finally {
        setSaving(false);
      }
    });
    queue.current = run;
    return run;
  }, [save, reload]);

  const later = useCallback(() => {
    clearTimeout(timer.current);
    timer.current = setTimeout(() => void inOrder(), SAVE_MS);
  }, [inOrder]);

  useEffect(() => {
    reload().catch((e) => setError(e instanceof ApiError ? e.message : "No se pudo cargar el croquis"));
  }, [reload]);

  useEffect(() => {
    const leave = () => { if (isDirty()) void inOrder(); };
    window.addEventListener("pagehide", leave);
    return () => { window.removeEventListener("pagehide", leave); leave(); };
  }, [inOrder]);

  const change = useCallback((next: Plan) => {
    const previous = planRef.current;
    if (samePlan(previous, tidy(next))) return;
    setError("");
    setHistory((h) => ({ past: [...h.past.slice(1 - MAX_UNDO), previous], future: [] }));
    show(tidy(next));
    later();
  }, [show, later]);

  const seatedAt = (n: number) => layout?.tables.find((t) => t.number === n)?.seated ?? 0;

  function step(direction: "undo" | "redo") {
    const [from, to] = direction === "undo" ? [history.past, history.future] : [history.future, history.past];
    const target = from.at(-1);
    if (!target) return;
    const busy = planRef.current.tables.find((t) => !target.tables.some((x) => x.number === t.number) && seatedAt(t.number) > 0);
    if (busy) {
      setError(`La mesa ${busy.number} ya tiene invitados: para quitarla usa "Quitar mesa".`);
      return;
    }
    setError("");
    const [left, right] = [from.slice(0, -1), [...to, planRef.current]];
    setHistory(direction === "undo" ? { past: left, future: right } : { past: right, future: left });
    show(target);
    later();
  }

  const act = useCallback(<T extends EventLayout>(path: string, body?: object) => {
    let result: T | undefined;
    setError("");
    return inOrder(async () => {
      result = await api<T>(`/events/${eventId}/layout/${path}`, { method: "POST", ...(body ? { body: JSON.stringify(body) } : {}) });
      adopt(result);
    }).then(() => result);
  }, [eventId, inOrder, adopt]);

  const placed = new Set(plan.tables.map((t) => t.number));
  return {
    layout, plan, saving, error, setError, change, seatedAt,
    dirty: isDirty(),
    pending: layout?.tables.filter((t) => !t.placed && !placed.has(t.number)) ?? [],
    nextNumber: Math.max(0, ...plan.tables.map((t) => t.number), ...(layout?.tables.map((t) => t.number) ?? [])) + 1,
    undo: history.past.length ? () => step("undo") : null,
    redo: history.future.length ? () => step("redo") : null,
    seat: (guestIds: string[], table: number | null) => act("seating", { guest_ids: guestIds, table_number: table }),
    autoSeat: () => act<EventLayout & { assigned_people: number; unassigned_people: number }>("auto-seat"),
  };
}
