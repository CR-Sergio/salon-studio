// B02 · guardado automático del croquis (FASE4_DISENO §4). Sin React ni navegador: `npm run check:format` lo prueba.
// Los guardados van de uno en uno; el servidor manda si alguien más cambió el croquis.
import type { ApiError, EventLayout } from "@/lib/api";
import { type Plan, samePlan } from "./layout-geometry.ts";

/** Lo que el guardado necesita de fuera. `request` falla con `ApiError`; `path` cuelga de `/events/{id}/layout`. */
export interface LayoutPorts {
  request<T>(path: string, init?: { method: "PUT" | "POST"; body?: string; keepalive?: boolean }): Promise<T>;
  draft: { get(): string | null; set(body: string): void; remove(): void };
  screen: string; // identifica a esta pantalla: si la red pierde una respuesta, el servidor reconoce que quien repite es la misma
}
export interface LayoutState {
  layout: EventLayout | null;
  plan: Plan;
  past: Plan[];
  future: Plan[];
  saving: boolean;
  error: string;
  reloads: number; // cuántas veces el croquis del servidor sustituyó al de la pantalla
}

export const SAVE_MS = 500;
export const RETRY_MS = 4000;
const MAX_UNDO = 50;
const KEEPALIVE_BYTES = 60_000; // el navegador rechaza más de 64 KB al salir de la página
const CHANGED = "Alguien más cambió el croquis. Se cargó la versión más reciente";
const OFFLINE = "No se pudo guardar el croquis. Se vuelve a intentar solo";
const UNSEATED = "No se pudo cambiar a los invitados de mesa. Revisa cómo quedaron y vuelve a intentarlo";
const FIRST: LayoutState = { layout: null, plan: { tables: [], elements: [] }, past: [], future: [], saving: false, error: "", reloads: 0 };

const planOf = (l: EventLayout): Plan => ({
  tables: l.tables.flatMap((t) => (t.placed
    ? [{ number: t.number, name: t.name, shape: t.shape, x_m: t.x_m, y_m: t.y_m, length_m: t.length_m, width_m: t.width_m, rotation_deg: t.rotation_deg, seats: t.seats }]
    : [])),
  elements: l.elements.map((e) => ({ kind: e.kind, name: e.name, x_m: e.x_m, y_m: e.y_m, length_m: e.length_m, width_m: e.width_m, rotation_deg: e.rotation_deg })),
});
const tidy = (p: Plan): Plan => ({ ...p, tables: [...p.tables].sort((a, b) => a.number - b.number) });
const temporary = (e: unknown) => {
  const status = (e as Partial<ApiError> | null)?.status;
  return !status || status >= 500;
};

export function createLayoutSaver(ports: LayoutPorts) {
  let state = FIRST;
  const listeners = new Set<() => void>();
  const put = (next: Partial<LayoutState>) => { state = { ...state, ...next }; listeners.forEach((l) => l()); };

  let saved: { layout: EventLayout; plan: Plan } | null = null;
  let queue: Promise<unknown> = Promise.resolve();
  let timer: ReturnType<typeof setTimeout> | undefined;
  let seq = 0;
  let open = false;
  let retrying = false;
  let unsure = false; // se mandó algo y falta la respuesta: el servidor pudo guardarlo aunque ya se haya deshecho
  let stale = false; // falló sentar a alguien: hay que volver a preguntar cómo quedó
  const sentTables = new Set<number>(); // las que quizá ya guardó el servidor sin que llegara la respuesta

  const isDirty = () => saved !== null && (unsure || !samePlan(state.plan, saved.plan));
  const fetchLayout = () => ports.request<EventLayout>("");
  const send = (body: string) => ports.request<EventLayout>("", { method: "PUT", body, keepalive: body.length < KEEPALIVE_BYTES });

  /** El croquis de otra persona sustituye al de la pantalla, con su historial: deshacer sobre el viejo borraría lo suyo. */
  function replace(next: EventLayout) {
    saved = { layout: next, plan: planOf(next) };
    unsure = false;
    sentTables.clear();
    put({ layout: next, plan: saved.plan, past: [], future: [], reloads: state.reloads + 1 });
  }
  const reload = async () => replace(await fetchLayout());

  /** La respuesta de sentar a alguien. Sentar no cambia `version`: si cambió, alguien más guardó mientras tanto. */
  function adopt(next: EventLayout) {
    if (next.version !== saved?.layout.version) {
      if (isDirty()) put({ error: CHANGED });
      return replace(next);
    }
    const editing = isDirty();
    saved = { layout: next, plan: planOf(next) };
    put({ layout: next, ...(editing ? {} : { plan: saved.plan }) });
  }

  function bodyOf(sent: Plan) {
    const { layout: base, plan: before } = saved!;
    const kept = new Set(sent.tables.map((t) => t.number));
    const removed = [...new Set([...before.tables.map((t) => t.number), ...sentTables])].filter((n) => !kept.has(n));
    kept.forEach((n) => sentTables.add(n));
    unsure = true;
    return JSON.stringify({ version: base.version, save: { screen: ports.screen, seq: ++seq }, ...sent, removed });
  }

  async function save() {
    while (isDirty() && open) { // al salir se encarga `leave`
      const sent = state.plan;
      const next = await send(bodyOf(sent));
      sentTables.clear();
      unsure = false;
      saved = { layout: next, plan: planOf(next) };
      put({ layout: next, ...(state.plan === sent ? { plan: saved.plan } : {}) });
    }
  }

  /** Al salir no se puede esperar la fila: se manda el plano final y se deja una copia, que se repite al volver a abrir el croquis. */
  function leave() {
    if (!isDirty()) return;
    const body = bodyOf(state.plan);
    try { ports.draft.set(body); } catch { /* sin espacio: queda el envío de abajo */ }
    send(body).then(() => { if (ports.draft.get() === body) ports.draft.remove(); }).catch(() => undefined);
  }

  async function load() {
    const draft = ports.draft.get();
    let lost = "";
    if (draft) {
      try {
        replace(await send(draft));
        ports.draft.remove();
        return put({ error: "" });
      } catch (e) {
        if (temporary(e)) throw e; // sin la copia se vería un plano sin el último cambio
        ports.draft.remove();
        const { code, message } = e as ApiError;
        lost = code === "LAYOUT_CHANGED" ? "Alguien más cambió el croquis después de que saliste. Revisa que tu último cambio esté" : `Tu último cambio no se guardó. ${message}`;
      }
    }
    await reload();
    put({ error: lost });
  }

  /** Guarda lo pendiente y luego hace `step`. Si el servidor lo rechaza, vuelve a lo que él tiene; si es la red, conserva lo que se ve y reintenta. */
  function inOrder(step?: () => Promise<void>): Promise<boolean> {
    clearTimeout(timer);
    const run = queue.then(async () => {
      put({ saving: true });
      try {
        await save();
        if (retrying) { retrying = false; put({ error: "" }); }
        if (stale) { adopt(await fetchLayout()); stale = false; }
        await step?.();
        return true;
      } catch (e) {
        let failed = temporary(e);
        let message = failed ? OFFLINE : (e as ApiError).message;
        if (!failed) await reload().catch((again) => { failed = temporary(again); message = failed ? OFFLINE : (again as ApiError).message; });
        else if (!isDirty() && step) { stale = true; message = UNSEATED; }
        if (step || isDirty() || !stale) put({ error: message });
        if (failed && (isDirty() || stale) && open) {
          retrying = isDirty();
          clearTimeout(timer);
          timer = setTimeout(() => void inOrder(), RETRY_MS);
        }
        return false;
      } finally {
        put({ saving: false });
      }
    });
    queue = run;
    return run;
  }

  function later() {
    clearTimeout(timer);
    timer = setTimeout(() => void inOrder(), SAVE_MS);
  }

  const seatedAt = (n: number) => state.layout?.tables.find((t) => t.number === n)?.seated ?? 0;

  function step(direction: "undo" | "redo") {
    const [from, to] = direction === "undo" ? [state.past, state.future] : [state.future, state.past];
    const target = from.at(-1);
    if (!target) return;
    const busy = state.plan.tables.find((t) => !target.tables.some((x) => x.number === t.number) && seatedAt(t.number) > 0);
    if (busy) return put({ error: `La mesa ${busy.number} ya tiene invitados: para quitarla usa "Quitar mesa".` });
    const [left, right] = [from.slice(0, -1), [...to, state.plan]];
    put({ error: "", plan: target, ...(direction === "undo" ? { past: left, future: right } : { past: right, future: left }) });
    later();
  }

  return {
    getState: () => state,
    subscribe: (l: () => void) => { listeners.add(l); return () => { listeners.delete(l); }; },
    isDirty,
    seatedAt,
    leave,

    /** Carga el croquis (con lo que quedó sin mandar la última vez) y reintenta mientras no haya red. Regresa cómo cerrarlo. */
    start(): () => void {
      let next: ReturnType<typeof setTimeout> | undefined;
      let here = true;
      open = true;
      const attempt = () => load().catch((e) => {
        if (!here) return;
        put({ error: temporary(e) ? "No se pudo cargar el croquis. Se vuelve a intentar solo" : (e as ApiError).message });
        if (temporary(e)) next = setTimeout(attempt, RETRY_MS);
      });
      void attempt();
      return () => { here = open = false; clearTimeout(next); clearTimeout(timer); leave(); };
    },

    /** Volvió la red o la pestaña: lo que faltaba se manda ya. */
    flush: () => { if (isDirty() || stale) void inOrder(); },

    change(edit: (current: Plan) => Plan) {
      const next = tidy(edit(state.plan));
      if (samePlan(state.plan, next)) return;
      put({ error: "", plan: next, past: [...state.past.slice(1 - MAX_UNDO), state.plan], future: [] });
      later();
    },
    undo: () => step("undo"),
    redo: () => step("redo"),

    /** Sienta invitados después de guardar lo pendiente. undefined: no se pudo, y `error` dice por qué. */
    async act<T extends EventLayout>(path: string, body?: object): Promise<T | undefined> {
      let result: T | undefined;
      put({ error: "" });
      await inOrder(async () => {
        result = await ports.request<T>(`/${path}`, { method: "POST", ...(body ? { body: JSON.stringify(body) } : {}) });
        adopt(result);
      });
      return result;
    },
  };
}
