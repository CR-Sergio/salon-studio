// Lo que sabe el teléfono: sesión, lista del evento y cola de entradas (Operativo §4 "sin dependencia de internet").
// Una entrada (o su anulación) se guarda en el teléfono ANTES de mostrarse y sale de la cola solo cuando el servidor la contestó.
import { arrivals, type Arrival, type Door, doorIsOpen, type EventInfo, type Method, type QueuedEntry, type QueuedVoid, scan, type ScanResult } from "./door.ts";

export interface Storage {
  get(key: string): Promise<string | null>;
  set(pairs: [string, string][]): Promise<void>;
  remove(keys: string[]): Promise<void>;
  keys(): Promise<string[]>;
}
/** status 0: sin conexión. */
export type Reply = { status: number; body: unknown };
export interface Ports {
  storage: Storage;
  secret: Pick<Storage, "get"> & { set(key: string, value: string): Promise<void>; remove(key: string): Promise<void> };
  request(method: string, path: string, token: string | null, body?: unknown): Promise<Reply>;
  uuid(): string;
  now(): number;
}

export type Connection = "ONLINE" | "OFFLINE" | "SIGNED_OUT" | "REFUSED";
export interface Rejected { entry: QueuedVoid; name: string; reason: string } // una entrada que el salón no aceptó, o una anulación (reason VOID)
export interface State {
  ready: boolean;
  user: { email: string; name: string; role?: string } | null;
  events: EventInfo[];
  door: Door | null;
  gate: string;
  queue: QueuedEntry[];
  voids: QueuedVoid[];
  rejected: Rejected[];
  connection: Connection;
  refusal: string;
  voidFailed: string; // id de la entrada cuya anulación no cupo en el teléfono
  ended: boolean; // la puerta se cerró sola: esa cuenta ya no ve ese evento
  stuck: string; // por qué el salón no recibe entradas de un evento que no está abierto
  lastSync: string | null;
  closedWhy: string; // el salón cerró la sesión: lo dice la pantalla de entrada
  damaged: string; // algo guardado en el teléfono no se pudo leer al abrir la app
}
export type EnterResult = "SAVED" | "FULL" | "CLOSED" | "NOT_STORED";
/** Lo que la puerta contesta a un escaneo o a un toque (D02). */
export type Outcome =
  | { kind: "ASK"; guestId: string; method: Method; changed?: boolean } // falta decir cuántos entran
  | { kind: "IN"; guestId: string; people: number; entryId: string }
  | { kind: "VOIDED"; guestId: string; people: number }
  | { kind: "USED"; guestId: string }
  | Extract<ScanResult, { kind: "INVALID" }>
  | { kind: "CLOSED" }
  | { kind: "NOT_STORED" };

const K = { user: "user", events: "events", queue: "queue", voids: "voids", rejected: "rejected", device: "device", gate: "gate", token: "token", skew: "skew", syncs: "syncs" } as const;
const DOOR = "door:";
const ROWS_PER_CHUNK = 500; // Android lee de su base en renglones de 2 MB como máximo
const BATCH = 200; // el máximo de CheckInsIn
const KEEP_DAYS = 3;
const FRESH_MS = 1_500; // lo que se espera al servidor antes de dejar pasar a alguien
const MUTE_MS = 5_000; // y si no contestó, lo que se tarda en volver a esperarlo: la fila no paga la espera en cada toque
const STALE: Reply = { status: -1, body: null }; // contestó a una sesión que ya no es la de este teléfono
const FIRST: State = { ready: false, user: null, events: [], door: null, gate: "", queue: [], voids: [], rejected: [], connection: "ONLINE", refusal: "", voidFailed: "", ended: false, stuck: "", lastSync: null, closedWhy: "", damaged: "" };
const LOST_ENTRIES = "Se dañaron las entradas que este teléfono tenía por mandar. No se borraron: quedó una copia guardada aquí. Avisa al encargado y revisen en la web quién ya entró.";
const LOST_SESSION = "Se dañó la sesión guardada en este teléfono. Vuelve a entrar.";
const REVOKED = "Se cerró tu sesión: la cuenta se quitó, cambió su contraseña o se salió desde la web. Si no puedes entrar, pregunta al encargado.";

/** null si no hay nada o está dañado. */
const salvage = <T>(text: string | null): T | null => {
  try { return text === null ? null : (JSON.parse(text) as T); } catch { return null; }
};
const message = (body: unknown, fallback: string) => {
  const detail = (body as { detail?: string | { message?: string } } | null)?.detail;
  return typeof detail === "string" ? detail : detail?.message ?? fallback;
};

export function createStore(ports: Ports) {
  let state = FIRST;
  let token: string | null = null;
  let device = "";
  let skew = 0; // reloj del servidor − reloj del teléfono
  let syncs: Record<string, string> = {};
  let running: Promise<void> | null = null;
  let muteSince = -Infinity;
  let writes: Promise<unknown> = Promise.resolve();
  const listeners = new Set<() => void>();
  const known = new Map<string, Door>(); // la lista más nueva que contestó el servidor, por evento
  // ya contestadas, pero la lista que las trae no cupo: en el teléfono siguen en la cola, y reenviarlas no duplica (mismo id)
  let held: { queue: QueuedEntry[]; voids: QueuedVoid[] } = { queue: [], voids: [] };
  const behind = new Set<string>(); // eventos cuya lista más nueva no está guardada
  let rescued: [string, string][] = []; // va en la misma escritura que la cola: el texto dañado nunca se pisa sin copia

  const put = (next: Partial<State>) => { state = { ...state, ...next }; listeners.forEach((l) => l()); };
  const now = () => new Date(ports.now() + skew);
  /** Las escrituras van en fila: la cola que queda en el teléfono siempre es la última. */
  const write = (pairs: () => [string, string][]) => {
    const run = writes.then(() => ports.storage.set(pairs()));
    writes = run.catch(() => undefined);
    return run;
  };
  async function ask(method: string, path: string, body?: unknown): Promise<Reply> {
    const session = token;
    const reply = await ports.request(method, path, session, body);
    if (session !== token) return STALE;
    if (reply.status !== 401 || (reply.body as { detail?: { code?: string } } | null)?.detail?.code !== "SESSION_REVOKED") return reply;
    put({ closedWhy: REVOKED });
    await store.signOut(); // la cuenta ya no vale: sus listas no se quedan en el teléfono; la cola sí
    return STALE;
  }
  const queueRow = (): [string, string][] => [[K.queue, JSON.stringify([...held.queue, ...state.queue])], [K.voids, JSON.stringify([...held.voids, ...state.voids])], [K.rejected, JSON.stringify(state.rejected)], ...rescued];

  const list = () => (state.door ? arrivals(state.door, state.queue, state.voids) : []);
  /** Los eventos a los que el teléfono todavía les debe una entrada o una anulación. */
  const owing = () => new Set([...state.queue, ...state.voids].map((e) => e.event_id));

  /** Lo que estaba en curso es de la sesión anterior: ni se espera ni se guarda. */
  const changeSession = (next: string | null) => { token = next; running = null; };

  async function saveDoor(door: Door) {
    const session = token;
    const { guests, ...meta } = door;
    const chunks = Array.from({ length: Math.ceil(guests.length / ROWS_PER_CHUNK) }, (_, i) => guests.slice(i * ROWS_PER_CHUNK, (i + 1) * ROWS_PER_CHUNK));
    const at = now().toISOString();
    syncs = { ...syncs, [door.event.id]: at };
    if (state.door?.event.id === door.event.id) put({ door, lastSync: at });
    const prefix = `${DOOR}${door.event.id}:`;
    const left = (await ports.storage.keys()).filter((k) => k.startsWith(prefix) && Number(k.slice(prefix.length)) >= chunks.length);
    if (session !== token) return;
    await write(() => [
      ...chunks.map((c, i): [string, string] => [`${DOOR}${door.event.id}:${i}`, JSON.stringify(c)]),
      [`${DOOR}${door.event.id}`, JSON.stringify({ ...meta, chunks: chunks.length })],
      [K.skew, String(skew)], [K.syncs, JSON.stringify(syncs)],
    ]);
    if (left.length) await ports.storage.remove(left);
  }

  async function loadDoor(eventId: string): Promise<Door | null> {
    const meta = salvage<Omit<Door, "guests"> & { chunks: number }>(await ports.storage.get(DOOR + eventId));
    if (!meta) return null;
    const { chunks, ...rest } = meta;
    const parts = await Promise.all(Array.from({ length: chunks }, (_, i) => ports.storage.get(`${DOOR}${eventId}:${i}`)));
    const guests = parts.map((p) => salvage<Door["guests"]>(p));
    return guests.includes(null) ? null : { ...rest, guests: guests.flatMap((g) => g!) }; // media lista rechazaría a invitados buenos
  }

  /** Datos de invitados fuera del teléfono: listas de eventos que ya pasaron y no deben nada. */
  async function forgetOldDoors(all = false) {
    const limit = new Date(now().getTime() - KEEP_DAYS * 86_400_000).toISOString().slice(0, 10);
    const keys = (await ports.storage.keys()).filter((k) => k.startsWith(DOOR));
    const old = new Set<string>();
    const owed = owing();
    for (const key of keys.filter((k) => k.split(":").length === 2)) {
      const id = key.slice(DOOR.length);
      const meta = salvage<Door>(await ports.storage.get(key));
      if ((all || !meta || meta.event.event_date < limit) && !owed.has(id)) old.add(id);
    }
    const gone = keys.filter((k) => old.has(k.split(":")[1]!));
    if (all) for (const id of known.keys()) if (!owed.has(id)) old.add(id);
    old.forEach((id) => known.delete(id));
    if (gone.length) await ports.storage.remove(gone);
  }

  /** Lo que vio la cuenta anterior. La cola se queda: son entradas que el salón todavía no recibe. */
  async function forgetPeople() {
    put({ events: [], door: null, gate: "", rejected: [], voidFailed: "", ended: false, stuck: "", lastSync: null });
    await writes;
    await forgetOldDoors(true); // primero borrar: con el teléfono lleno, escribir falla
    held = { queue: [], voids: [] }; // el salón ya las confirmó: a la siguiente cuenta no se le dejan por mandar
    await write(queueRow).catch(() => undefined);
    await ports.storage.remove([K.events, K.gate, K.rejected]);
  }

  /** Traduce la respuesta a estado de conexión; true si sirve. */
  function heard({ status, body }: Reply): boolean {
    if (status === STALE.status) return false;
    if (status >= 200 && status < 300) { put({ connection: "ONLINE", refusal: "" }); return true; }
    if (status === 401) put({ connection: "SIGNED_OUT" });
    else if (status === 0 || status >= 500 || status === 429) put({ connection: "OFFLINE" });
    else put({ connection: "REFUSED", refusal: message(body, "El servidor no aceptó la petición") });
    return false;
  }

  const holds = (eventId: string) => [...held.queue, ...held.voids].some((e) => e.event_id === eventId);

  /** Dos respuestas pueden llegar en desorden: la más vieja se tira, o quitaría entradas que ya se vieron.
   *  false: la lista no cupo en el teléfono; queda la de memoria. */
  async function received(door: Door, askedAt: number): Promise<boolean> {
    const id = door.event.id;
    const have = known.get(id);
    if (have && Date.parse(door.generated_at) < Date.parse(have.generated_at)) return !behind.has(id);
    known.set(id, door);
    skew = Date.parse(door.generated_at) - Math.round((askedAt + ports.now()) / 2);
    const savedAt = syncs[id];
    behind.add(id); // desde ahora: una respuesta más vieja puede llegar mientras se guarda
    try {
      await saveDoor(door);
    } catch {
      syncs = { ...syncs, [id]: savedAt! }; // la hora es la de la lista que sí está guardada
      return false;
    }
    if (known.get(id) !== door) return !behind.has(id); // llegó otra más nueva: guardar esta no la guarda
    behind.delete(id);
    if (holds(id)) {
      held = { queue: held.queue.filter((e) => e.event_id !== id), voids: held.voids.filter((v) => v.event_id !== id) };
      await write(queueRow).catch(() => undefined);
    }
    return true;
  }

  /** Manda la cola de un evento. DOWN: hoy no hay con quién hablar; REFUSED: el salón no la recibe, pero lo demás puede seguir. */
  async function push(eventId: string): Promise<"SENT" | "REFUSED" | "DOWN"> {
    const session = token;
    for (;;) {
      const batch = state.queue.filter((e) => e.event_id === eventId).slice(0, BATCH);
      const sending = new Set(batch);
      const later = new Set(state.queue.filter((e) => !sending.has(e)).map((e) => e.id)); // se anulan después de mandar su entrada
      const voids = state.voids.filter((v) => v.event_id === eventId && !later.has(v.id)).slice(0, BATCH);
      if (!batch.length && !voids.length) return "SENT";
      const askedAt = ports.now();
      const reply = await ask("POST", `/events/${eventId}/check-ins`, { device_id: device, entries: batch.map(({ event_id: _, ...e }) => e), voids: voids.map(({ event_id: _, ...v }) => v) });
      const refusal = reply.status >= 400 && reply.status < 500 && reply.status !== 401 && reply.status !== 429;
      if (refusal && eventId !== state.door?.event.id) { put({ stuck: message(reply.body, "El salón no las aceptó") }); return "REFUSED"; }
      if (!heard(reply)) return refusal ? "REFUSED" : "DOWN";
      const { results, voided, not_voided, door } = reply.body as { results: { id: string; status: "SAVED" | "REJECTED"; reason: string | null }[]; voided: string[]; not_voided: string[]; door: Door | null };
      const answered = new Map(results.map((r) => [r.id, r]));
      const done = new Set([...voided, ...not_voided]);
      if (!batch.some((e) => answered.has(e.id)) && !voids.some((v) => done.has(v.id))) return "REFUSED";
      const guests = (known.get(eventId) ?? (await loadDoor(eventId)))?.guests;
      const name = (guestId: string) => guests?.find((g) => g.id === guestId)?.name ?? "";
      const refused = batch.filter((e) => answered.get(e.id)?.status === "REJECTED" && !state.voids.some((v) => v.id === e.id)).map((entry): Rejected => ({
        entry, reason: answered.get(entry.id)!.reason ?? "", name: name(entry.guest_id),
      })).concat(voids.filter((v) => not_voided.includes(v.id)).map((entry) => ({ entry, reason: "VOID", name: name(entry.guest_id) })));
      if (session !== token) return "DOWN";
      const listSaved = !door || (await received(door, askedAt)); // primero la lista con las entradas y después la cola sin ellas: nadie desaparece a medias
      if (session !== token) return "DOWN";
      if (!listSaved) {
        held.queue.push(...batch.filter((e) => answered.get(e.id)?.status === "SAVED"));
        held.voids.push(...voids.filter((v) => voided.includes(v.id)));
      }
      put({ queue: state.queue.filter((e) => !answered.has(e.id)), voids: state.voids.filter((v) => !(voids.includes(v) && done.has(v.id))), rejected: [...state.rejected, ...refused] });
      await write(queueRow).catch(() => undefined); // si no cabe, se reenvían al reabrir la app
      if (!door && state.door?.event.id === eventId) put({ door: null, lastSync: null, ended: true }); // su lista ya no se puede actualizar: seguir mostrándola mentiría
    }
  }

  async function syncOnce() {
    if (!token) { if (state.connection !== "SIGNED_OUT") put({ connection: "SIGNED_OUT" }); return; }
    const open = state.door?.event.id;
    const owed = owing();
    let refused = false;
    for (const id of owed) {
      const sent = await push(id);
      if (sent === "DOWN") return;
      refused ||= sent === "REFUSED";
    }
    if (!refused && state.stuck) put({ stuck: "" });
    if (open && !owed.has(open)) {
      const askedAt = ports.now();
      const reply = await ask("GET", `/events/${open}/door`);
      if (heard(reply)) await received(reply.body as Door, askedAt);
    }
    if (!open) await loadEvents();
  }

  async function loadEvents() {
    const reply = await ask("GET", "/events");
    if (!heard(reply)) return;
    const session = token;
    const events = (reply.body as EventInfo[]).filter((e) => e.status === "CONFIRMED").sort((a, b) => a.event_date.localeCompare(b.event_date));
    put({ events });
    await write(() => [[K.events, JSON.stringify(events)]]).catch(() => undefined); // teléfono lleno: el salón sí contestó
    if (session === token) await forgetOldDoors();
  }

  async function register(guestId: string, people: number, method: Method): Promise<Outcome> {
    const entryId = ports.uuid();
    const r = await store.enter(guestId, people, method, entryId);
    void (running ?? Promise.resolve()).then(() => store.sync()); // la que ya corría pudo salir sin ella
    if (r === "SAVED") return { kind: "IN", guestId, people, entryId };
    if (r !== "FULL") return { kind: r };
    const left = list().find((a) => a.guest.id === guestId)?.remaining ?? 0;
    return left ? { kind: "ASK", guestId, method, changed: true } : { kind: "USED", guestId };
  }

  const store = {
    getState: () => state,
    subscribe: (l: () => void) => { listeners.add(l); return () => { listeners.delete(l); }; },
    now,

    async start() {
      const get = ports.storage.get;
      const [user, events, queue, voids, rejected, saved, gate, offset, times] = await Promise.all([get(K.user), get(K.events), get(K.queue), get(K.voids), get(K.rejected), get(K.device), get(K.gate), get(K.skew), get(K.syncs)]);
      token = await ports.secret.get(K.token).catch(() => null);
      skew = Number(offset ?? 0);
      syncs = salvage(times) ?? {};
      const unread = (text: string | null) => text !== null && salvage(text) === null;
      rescued = ([[K.queue, queue], [K.voids, voids]] as const).filter(([, text]) => unread(text))
        .map(([key, text]): [string, string] => [`damaged:${key}:${ports.now()}`, text!]);
      device = saved ?? ports.uuid();
      if (!saved) await ports.storage.set([[K.device, device]]);
      put({ ready: true, user: salvage(user), events: salvage(events) ?? [], queue: salvage(queue) ?? [], voids: salvage(voids) ?? [], rejected: salvage(rejected) ?? [], gate: gate ?? "", connection: token ? "ONLINE" : "SIGNED_OUT", damaged: rescued.length ? LOST_ENTRIES : unread(user) ? LOST_SESSION : "" });
      if (rescued.length) await write(queueRow).catch(() => undefined);
      if (unread(user)) await store.signOut().catch(() => undefined); // sin saber de quién son, sus listas no se quedan
      else await forgetOldDoors();
    },

    /** Devuelve el motivo si no se pudo entrar. La cola no se toca: volver a entrar es lo que la manda. */
    async signIn(email: string, password: string): Promise<string | null> {
      const reply = await ports.request("POST", "/auth/login", null, { email: email.trim(), password });
      if (reply.status === 0) return "No hay conexión. Para entrar por primera vez necesitas internet.";
      if (reply.status !== 200) return message(reply.body, "No se pudo entrar");
      const session = (reply.body as { access_token: string | null }).access_token;
      if (!session) return "Esta cuenta no puede usar la app de recepción";
      const me = await ports.request("GET", "/me", session);
      if (me.status !== 200) return message(me.body, "No se pudo entrar");
      const { full_name, role, tenant } = me.body as { full_name: string; role: string; tenant: { modules: string[] } | null };
      if (!["ADMIN", "SALES", "WORKER"].includes(role)) return "La recepción es para el personal del salón";
      if (!tenant?.modules.includes("CHECKIN_QR")) return "El check-in con QR no está en el plan de tu salón";
      changeSession(session);
      const user = { email: email.trim().toLowerCase(), name: full_name, role };
      try {
        if (state.user && state.user.email !== user.email) await forgetPeople(); // otra persona, quizá de otro salón
        await ports.secret.set(K.token, session);
        await ports.storage.set([[K.user, JSON.stringify(user)]]);
      } catch {
        changeSession(null);
        put({ connection: "SIGNED_OUT" });
        await ports.secret.remove(K.token).catch(() => undefined);
        return "No se pudo entrar. Intenta de nuevo.";
      }
      put({ user, connection: "ONLINE", refusal: "", closedWhy: "" });
      return null;
    },

    async signOut() {
      changeSession(null);
      put({ user: null, connection: "SIGNED_OUT" });
      await ports.secret.remove(K.token);
      await forgetPeople();
      await ports.storage.remove([K.user]); // al final: si la app muere antes, la siguiente cuenta todavía sabe que debe limpiar
    },

    /** Baja la lista; sin red usa la que ya estaba. Devuelve el motivo si no hay ninguna. */
    async openDoor(eventId: string, gate: string): Promise<string | null> {
      const session = token;
      const askedAt = ports.now();
      const reply = await ask("GET", `/events/${eventId}/door`);
      const unsaved = heard(reply) && !(await received(reply.body as Door, askedAt));
      if (unsaved && !holds(eventId) && known.get(eventId) === reply.body) known.delete(eventId); // con entradas retenidas o una lista más nueva en memoria, la guardada ya no alcanza
      const door = known.get(eventId) ?? (await loadDoor(eventId));
      if (session !== token) return "La sesión cambió. Vuelve a elegir el evento.";
      if (!door && unsaved) return "Este teléfono no tiene espacio para guardar la lista. Libera espacio y vuelve a intentar.";
      if (!door) return state.connection === "OFFLINE" ? "Sin conexión, y este teléfono todavía no baja la lista de este evento." : state.refusal || "Vuelve a entrar para bajar la lista.";
      put({ door: known.get(eventId) ?? door, gate, ended: false, lastSync: syncs[eventId] ?? null });
      await write(() => [[K.gate, gate]]).catch(() => undefined);
      return null;
    },

    dismissDamaged: () => put({ damaged: "" }),
    closeDoor: () => put({ door: null, lastSync: null }),
    dismissRejected: () => { put({ rejected: [] }); return write(queueRow); },

    async enter(guestId: string, people: number, method: Method, id = ports.uuid()): Promise<EnterResult> {
      const { door, gate } = state;
      const at = now();
      if (!door || !doorIsOpen(door, at)) return "CLOSED";
      const arrival: Arrival | undefined = list().find((a) => a.guest.id === guestId);
      if (!arrival || people < 1 || people > arrival.remaining) return "FULL";
      const entry: QueuedEntry = { id, event_id: door.event.id, guest_id: guestId, people, method, gate, entered_at: at.toISOString() };
      put({ queue: [...state.queue, entry], voidFailed: "" }); // de una vez: un segundo toque ya la ve
      try {
        await write(queueRow);
      } catch {
        put({ queue: state.queue.filter((e) => e.id !== entry.id) });
        return "NOT_STORED";
      }
      return "SAVED";
    },

    /** «Anular»: deja de contar de una vez y se manda con la cola. No depende del día ni de la red; false si el teléfono no pudo guardarla. */
    async annul(guestId: string, entryId: string): Promise<boolean> {
      if (!state.door || state.voids.some((v) => v.id === entryId && v.guest_id === guestId)) return true;
      const gone: QueuedVoid = { id: entryId, event_id: state.door.event.id, guest_id: guestId };
      put({ voids: [...state.voids, gone], voidFailed: "" });
      try {
        await write(queueRow);
      } catch {
        put({ voids: state.voids.filter((v) => v !== gone), voidFailed: entryId });
        return false;
      }
      void (running ?? Promise.resolve()).then(() => store.sync()); // la que ya corría pudo salir sin ella
      return true;
    },

    /** «Registrar»: pregunta primero por las otras puertas y luego deja pasar. */
    async admit(guestId: string, people: number, method: Method): Promise<Outcome> {
      await store.refresh();
      return register(guestId, people, method);
    },

    /** Un código leído por la cámara. null: la puerta se cerró mientras se revisaba. */
    async scanned(text: string): Promise<Outcome | null> {
      const look = () => state.door && scan(state.door, list(), text);
      const first = look(); // la otra puerta pudo registrar o anular, y quien acaba de confirmar no está en la lista del teléfono
      if (first?.kind === "VALID" || first?.kind === "USED" || (first?.kind === "INVALID" && first.reason === "NOT_CONFIRMED")) await store.refresh();
      const seen = look();
      if (seen?.kind === "INVALID" && seen.reason === "NOT_CONFIRMED" && state.door?.event.status === "CANCELLED") return { kind: "CLOSED" };
      if (!seen || seen.kind === "INVALID") return seen;
      const { guest } = seen.arrival;
      if (seen.kind === "USED") return { kind: "USED", guestId: guest.id };
      if (!doorIsOpen(state.door!, now())) return { kind: "CLOSED" };
      return guest.party_size === 1 ? register(guest.id, 1, "QR") : { kind: "ASK", guestId: guest.id, method: "QR" };
    },

    /** D03 «Registrar entrada manual». */
    byHand: (guestId: string): Outcome => (state.door && doorIsOpen(state.door, now()) ? { kind: "ASK", guestId, method: "MANUAL" } : { kind: "CLOSED" }),

    /** Trae lo que registraron las otras puertas antes de dejar pasar. Si no contesta a tiempo, decide la lista del teléfono. */
    async refresh(): Promise<void> {
      if (state.connection === "SIGNED_OUT" || state.connection === "REFUSED") return; // «Sin conexión» puede ser de hace 15 s: se intenta
      if (ports.now() - muteSince < MUTE_MS) return;
      const latest = (running ?? Promise.resolve()).then(() => store.sync()); // la que ya corría pudo preguntar antes
      let timer: ReturnType<typeof setTimeout> | undefined;
      await Promise.race([latest, new Promise<void>((done) => { timer = setTimeout(() => { muteSince = ports.now(); done(); }, FRESH_MS); })]);
      clearTimeout(timer);
    },

    /** Una a la vez: quien llega mientras otra corre espera a esa misma. */
    sync(): Promise<void> {
      if (running) return running;
      const session = token;
      const mine = syncOnce().catch(() => { if (session === token) put({ connection: "OFFLINE" }); }).finally(() => { if (running === mine) running = null; });
      running = mine;
      return mine;
    },
  };
  return store;
}
export type Store = ReturnType<typeof createStore>;
