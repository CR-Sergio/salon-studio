import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, type EventLayout, type GuestRow } from "@/lib/api";
import { type Plan, samePlan } from "@/lib/layout-geometry";

const SAVE_MS = 500;
const RETRY_MS = 4000;
const CHANGED = "Alguien más cambió el croquis. Se cargó la versión más reciente";
const MAX_UNDO = 50;
const KEEPALIVE_BYTES = 60_000; // el navegador rechaza más de 64 KB al salir de la página
const OFFLINE = "No se pudo guardar el croquis. Se vuelve a intentar solo";
const UNSEATED = "No se pudo cambiar a los invitados de mesa. Revisa cómo quedaron y vuelve a intentarlo";
const EMPTY: Plan = { tables: [], elements: [] };

const planOf = (l: EventLayout): Plan => ({
  tables: l.tables.flatMap((t) => (t.placed
    ? [{ number: t.number, name: t.name, shape: t.shape, x_m: t.x_m, y_m: t.y_m, length_m: t.length_m, width_m: t.width_m, rotation_deg: t.rotation_deg, seats: t.seats }]
    : [])),
  elements: l.elements.map((e) => ({ kind: e.kind, name: e.name, x_m: e.x_m, y_m: e.y_m, length_m: e.length_m, width_m: e.width_m, rotation_deg: e.rotation_deg })),
});
const temporary = (e: unknown) => !(e instanceof ApiError) || e.status === 0 || e.status >= 500;
/** `crypto.randomUUID` no existe al abrir el portal por la IP de la red local (http). */
const uuid = () => "10000000-1000-4000-8000-100000000000".replace(/[018]/g, (c) => (Number(c) ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (Number(c) / 4)))).toString(16));
const tidy = (p: Plan): Plan => ({ ...p, tables: [...p.tables].sort((a, b) => a.number - b.number) });

/** La que sigue de la más alta; si la lista ya usa la 9999, la primera libre. */
function freeNumber(used: Set<number>): number {
  const next = Math.max(0, ...used) + 1;
  if (next <= 9999) return next;
  let n = 1;
  while (used.has(n)) n++;
  return n;
}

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
  const again = useRef<() => Promise<boolean>>(async () => false);
  const queue = useRef<Promise<unknown>>(Promise.resolve());

  const [screen] = useState(uuid);
  const seq = useRef(0);
  const sentTables = useRef(new Set<number>()); // las que quizá ya guardó el servidor sin que llegara la respuesta
  const draftKey = `croquis:${eventId}`;

  const mounted = useRef(true);
  const retrying = useRef(false);
  const [reloads, setReloads] = useState(0);

  const show = useCallback((next: Plan) => { planRef.current = next; setPlan(next); }, []);
  const unsure = useRef(false); // se mandó algo y falta la respuesta: el servidor pudo guardarlo aunque ya se haya deshecho
  const stale = useRef(false); // falló sentar a alguien: hay que volver a preguntar cómo quedó
  const isDirty = () => saved.current !== null && (unsure.current || !samePlan(planRef.current, saved.current.plan));

  /** El croquis de otra persona sustituye al de la pantalla, con su historial: deshacer sobre el viejo borraría lo suyo. */
  const replace = useCallback((next: EventLayout) => {
    saved.current = { layout: next, plan: planOf(next) };
    unsure.current = false;
    sentTables.current.clear();
    setLayout(next);
    show(planOf(next));
    setHistory({ past: [], future: [] });
    setReloads((n) => n + 1);
  }, [show]);

  const fetchLayout = useCallback(() => api<EventLayout>(`/events/${eventId}/layout`, { cache: "no-store" }), [eventId]);
  const reload = useCallback(async () => replace(await fetchLayout()), [fetchLayout, replace]);

  /** La respuesta de sentar a alguien. Sentar no cambia `version`: si cambió, alguien más guardó mientras tanto. */
  const adopt = useCallback((next: EventLayout) => {
    if (next.version !== saved.current?.layout.version) {
      if (isDirty()) setError(CHANGED);
      return replace(next);
    }
    const editing = isDirty();
    saved.current = { layout: next, plan: planOf(next) };
    setLayout(next);
    if (!editing) show(planOf(next));
  }, [show, replace]);

  /** `save` identifica a esta pantalla: si la red pierde una respuesta, el servidor reconoce que quien repite es la misma. */
  const bodyOf = useCallback((sent: Plan) => {
    const { layout: base, plan: before } = saved.current!;
    const kept = new Set(sent.tables.map((t) => t.number));
    const removed = [...new Set([...before.tables.map((t) => t.number), ...sentTables.current])].filter((n) => !kept.has(n));
    kept.forEach((n) => sentTables.current.add(n));
    unsure.current = true;
    return JSON.stringify({ version: base.version, save: { screen, seq: ++seq.current }, ...sent, removed });
  }, [screen]);
  const put = useCallback((body: string) => api<EventLayout>(`/events/${eventId}/layout`, { method: "PUT", body, keepalive: body.length < KEEPALIVE_BYTES }), [eventId]);

  const save = useCallback(async () => {
    while (isDirty() && mounted.current) { // al salir se encarga `leave`
      const sent = planRef.current;
      const next = await put(bodyOf(sent));
      sentTables.current.clear();
      unsure.current = false;
      if (planRef.current === sent) planRef.current = planOf(next);
      const editing = planRef.current;
      saved.current = { layout: next, plan: planOf(next) };
      setLayout(next);
      show(editing);
    }
  }, [put, bodyOf, show]);

  /** Al salir no se puede esperar la fila: se manda el plano final y se deja una copia, que se repite al volver a abrir el croquis. */
  const leave = useCallback(() => {
    if (!isDirty()) return;
    const body = bodyOf(planRef.current);
    try { sessionStorage.setItem(draftKey, body); } catch { /* sin espacio: queda el envío de abajo */ }
    put(body).then(() => { if (sessionStorage.getItem(draftKey) === body) sessionStorage.removeItem(draftKey); }).catch(() => undefined);
  }, [bodyOf, put, draftKey]);

  const load = useCallback(async () => {
    const draft = sessionStorage.getItem(draftKey);
    let lost = "";
    if (draft) {
      try {
        replace(await put(draft));
        sessionStorage.removeItem(draftKey);
        return setError("");
      } catch (e) {
        if (temporary(e)) throw e; // sin la copia se vería un plano sin el último cambio
        sessionStorage.removeItem(draftKey);
        const { code, message } = e as ApiError;
        lost = code === "LAYOUT_CHANGED" ? "Alguien más cambió el croquis después de que saliste. Revisa que tu último cambio esté" : `Tu último cambio no se guardó. ${message}`;
      }
    }
    await reload();
    setError(lost);
  }, [draftKey, put, replace, reload]);

  /** Guarda lo pendiente y luego hace `step`. Si el servidor lo rechaza, vuelve a lo que él tiene; si es la red, conserva lo que se ve y reintenta. */
  const inOrder = useCallback((step?: () => Promise<void>): Promise<boolean> => {
    clearTimeout(timer.current);
    const run = queue.current.then(async () => {
      setSaving(true);
      try {
        await save();
        if (retrying.current) { retrying.current = false; setError(""); }
        if (stale.current) { adopt(await fetchLayout()); stale.current = false; }
        await step?.();
        return true;
      } catch (e) {
        let failed = temporary(e);
        let message = failed ? OFFLINE : (e as ApiError).message;
        if (!failed) await reload().catch((again) => { failed = temporary(again); message = failed ? OFFLINE : (again as ApiError).message; });
        else if (!isDirty() && step) { stale.current = true; message = UNSEATED; }
        if (step || isDirty() || !stale.current) setError(message);
        if (failed && (isDirty() || stale.current) && mounted.current) {
          retrying.current = isDirty();
          clearTimeout(timer.current);
          timer.current = setTimeout(() => void again.current(), RETRY_MS);
        }
        return false;
      } finally {
        setSaving(false);
      }
    });
    queue.current = run;
    return run;
  }, [save, reload, adopt, fetchLayout]);
  useEffect(() => { again.current = inOrder; }, [inOrder]);

  const later = useCallback(() => {
    clearTimeout(timer.current);
    timer.current = setTimeout(() => void inOrder(), SAVE_MS);
  }, [inOrder]);

  useEffect(() => {
    let next: ReturnType<typeof setTimeout> | undefined;
    let here = true;
    const attempt = () => load().catch((e) => {
      if (!here) return;
      setError(e instanceof ApiError && !temporary(e) ? e.message : "No se pudo cargar el croquis. Se vuelve a intentar solo");
      if (temporary(e)) next = setTimeout(attempt, RETRY_MS);
    });
    void attempt();
    return () => { here = false; clearTimeout(next); };
  }, [load]);

  useEffect(() => {
    mounted.current = true;
    const flush = () => { if (isDirty() || stale.current) void inOrder(); };
    window.addEventListener("pagehide", leave);
    window.addEventListener("online", flush);
    window.addEventListener("pageshow", flush);
    return () => {
      mounted.current = false;
      clearTimeout(timer.current);
      window.removeEventListener("pagehide", leave);
      window.removeEventListener("online", flush);
      window.removeEventListener("pageshow", flush);
      leave();
    };
  }, [inOrder, leave]);

  const change = useCallback((edit: (current: Plan) => Plan) => {
    const previous = planRef.current;
    const next = edit(previous);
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
    dirty: isDirty(), reloads, seating: layout?.tables.map((t) => `${t.number}:${t.seated}`).join() ?? "",
    pending: layout?.tables.filter((t) => !t.placed && !placed.has(t.number)) ?? [],
    nextNumber: freeNumber(new Set([...placed, ...(layout?.tables.map((t) => t.number) ?? [])])),
    undo: history.past.length ? () => step("undo") : null,
    redo: history.future.length ? () => step("redo") : null,
    /** `seen`: si alguien más ya movió a uno de ellos, el servidor lo dice en vez de quitárselo. */
    seat: (guests: GuestRow[], table: number | null) =>
      act("seating", { guest_ids: guests.map((g) => g.id), table_number: table, seen: Object.fromEntries(guests.map((g) => [g.id, g.table_number])) }),
    autoSeat: () => act<EventLayout & { assigned_people: number; unassigned_people: number }>("auto-seat"),
  };
}
