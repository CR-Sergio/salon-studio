// B02 · geometría del croquis en metros (Operativo §2.4; FASE4_DISENO §4). Sin React ni navegador: `npm run check:format` la prueba.
export type TableShape = "ROUND" | "RECTANGULAR" | "VIP";
export type ElementKind = "STAGE" | "DANCE_FLOOR" | "BAR" | "ENTRANCE";
/** Un rectángulo por su centro, girado `rotation_deg`; una mesa redonda es un círculo de diámetro `length_m`. */
export interface Placement { x_m: number; y_m: number; length_m: number; width_m: number; rotation_deg: number }
export interface PlanTable extends Placement { number: number; name: string | null; shape: TableShape; seats: number }
export interface PlanElement extends Placement { kind: ElementKind; name: string }
export interface Plan { tables: PlanTable[]; elements: PlanElement[] }
export interface Room { length_m: number; width_m: number }

export const MIN_AISLE_M = 1.2; // B02 "Pasillo de meseros estrecho (< 1.2 m)"
export const CHAIR_M = 0.45; // lo que ocupa una silla con su invitado desde la orilla de la mesa
const STEP_M = 0.5;
const EPS = 1e-6;
const ROUNDING_M = 0.011; // los metros se guardan con dos decimales (app/seating.py)

export const TABLE_PRESET: Record<TableShape, Pick<PlanTable, "length_m" | "width_m" | "seats">> = {
  ROUND: { length_m: 1.8, width_m: 1.8, seats: 10 },
  RECTANGULAR: { length_m: 3, width_m: 1, seats: 10 },
  VIP: { length_m: 4.8, width_m: 0.9, seats: 12 },
};
export const ELEMENT_PRESET: Record<ElementKind, Pick<PlanElement, "length_m" | "width_m" | "name">> = {
  STAGE: { name: "Escenario", length_m: 10, width_m: 3.5 },
  DANCE_FLOOR: { name: "Pista de baile", length_m: 8, width_m: 8 },
  BAR: { name: "Barra", length_m: 6, width_m: 1 },
  ENTRANCE: { name: "Entrada", length_m: 3.5, width_m: 1 },
};

type Point = [number, number];
type Outline = { center: Point; radius: number; corners: Point[] | null }; // corners null: círculo

export const round2 = (n: number) => Math.round(n * 100) / 100;
const isRound = (p: Placement) => "shape" in p && p.shape === "ROUND";

/** Medio ancho y medio alto de la caja que ocupa la figura ya girada. */
export function halfBox(p: Placement): Point {
  if (isRound(p)) return [p.length_m / 2, p.length_m / 2];
  const a = (p.rotation_deg * Math.PI) / 180;
  const [cos, sin] = [Math.abs(Math.cos(a)), Math.abs(Math.sin(a))];
  return [(p.length_m * cos + p.width_m * sin) / 2, (p.length_m * sin + p.width_m * cos) / 2];
}

/** La figura completa queda dentro del recinto; si no cabe por tamaño, al centro de ese lado. */
export function keepInside<T extends Placement>(room: Room, p: T): T {
  const [hx, hy] = halfBox(p);
  const clamp = (v: number, half: number, side: number) => (half * 2 > side ? side / 2 : Math.min(Math.max(v, half), side - half));
  return { ...p, x_m: round2(clamp(p.x_m, hx, room.length_m)), y_m: round2(clamp(p.y_m, hy, room.width_m)) };
}

export function fitsRoom(room: Room, p: Placement): boolean {
  const [hx, hy] = halfBox(p);
  return hx * 2 <= room.length_m + EPS && hy * 2 <= room.width_m + EPS;
}

function outline(p: Placement): Outline {
  const center: Point = [p.x_m, p.y_m];
  if (isRound(p)) return { center, radius: p.length_m / 2, corners: null };
  const a = (p.rotation_deg * Math.PI) / 180;
  const [cos, sin] = [Math.cos(a), Math.sin(a)];
  const corners = ([[-1, -1], [1, -1], [1, 1], [-1, 1]] as Point[]).map(([sx, sy]): Point => {
    const [dx, dy] = [(sx * p.length_m) / 2, (sy * p.width_m) / 2];
    return [p.x_m + dx * cos - dy * sin, p.y_m + dx * sin + dy * cos];
  });
  return { center, radius: Math.hypot(p.length_m, p.width_m) / 2, corners };
}

const edges = (c: Point[]) => c.map((p, i): [Point, Point] => [p, c[(i + 1) % c.length]]);

function toSegment([px, py]: Point, [[ax, ay], [bx, by]]: [Point, Point]): number {
  const [dx, dy] = [bx - ax, by - ay];
  const t = Math.min(1, Math.max(0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)));
  return Math.hypot(px - ax - t * dx, py - ay - t * dy);
}

const contains = (c: Point[], [px, py]: Point) => edges(c).every(([[ax, ay], [bx, by]]) => (bx - ax) * (py - ay) - (by - ay) * (px - ax) >= 0);
const toPolygon = (p: Point, c: Point[]) => (contains(c, p) ? 0 : Math.min(...edges(c).map((e) => toSegment(p, e))));

function overlap(a: Point[], b: Point[]): boolean {
  return [...edges(a), ...edges(b)].every(([[ax, ay], [bx, by]]) => {
    const along = (c: Point[]) => c.map(([x, y]) => x * (ay - by) + y * (bx - ax));
    const [pa, pb] = [along(a), along(b)];
    return Math.max(...pa) > Math.min(...pb) + EPS && Math.max(...pb) > Math.min(...pa) + EPS;
  });
}

function gapOf(a: Outline, b: Outline): number {
  if (a.corners && b.corners) {
    const [ca, cb] = [a.corners, b.corners];
    if (overlap(ca, cb)) return 0;
    return Math.min(...ca.map((p) => toPolygon(p, cb)), ...cb.map((p) => toPolygon(p, ca)));
  }
  if (a.corners) return Math.max(0, toPolygon(b.center, a.corners) - b.radius);
  if (b.corners) return Math.max(0, toPolygon(a.center, b.corners) - a.radius);
  return Math.max(0, Math.hypot(a.center[0] - b.center[0], a.center[1] - b.center[1]) - a.radius - b.radius);
}

/** Metros libres entre las orillas de dos piezas; 0 si se tocan o se enciman. */
export const gap = (a: Placement, b: Placement) => gapOf(outline(a), outline(b));

export type Warning =
  | { kind: "AISLE"; tables: [number, number]; aisle_m: number }
  | { kind: "OVERLAP"; tables: [number, number] }
  | { kind: "ON_ELEMENT"; table: number; element: string }
  | { kind: "OUTSIDE"; piece: { table: number } | { element: number }; name: string }; // el salón corrigió las medidas del recinto

/** Avisos de servicio: no impiden guardar. El pasillo es lo que queda entre las sillas ocupadas de dos mesas. */
export function warnings(plan: Plan, room: Room): Warning[] {
  const outside = (p: Placement) => { const [hx, hy] = halfBox(p); return p.x_m - hx < -ROUNDING_M || p.y_m - hy < -ROUNDING_M || p.x_m + hx > room.length_m + ROUNDING_M || p.y_m + hy > room.width_m + ROUNDING_M; };
  const out: Warning[] = [
    ...plan.tables.filter(outside).map((t): Warning => ({ kind: "OUTSIDE", piece: { table: t.number }, name: `La mesa ${t.number}` })),
    ...plan.elements.flatMap((e, element): Warning[] => (outside(e) ? [{ kind: "OUTSIDE", piece: { element }, name: e.name }] : [])),
  ];
  const outlines = plan.tables.map(outline);
  const elements = plan.elements.map(outline);
  const reach = MIN_AISLE_M + 2 * CHAIR_M;
  plan.tables.forEach((t, i) => {
    for (let j = i + 1; j < outlines.length; j++) {
      const [a, b] = [outlines[i], outlines[j]];
      if (Math.hypot(a.center[0] - b.center[0], a.center[1] - b.center[1]) - a.radius - b.radius >= reach) continue;
      const free = gapOf(a, b);
      const tables: [number, number] = [t.number, plan.tables[j].number];
      if (free < EPS) out.push({ kind: "OVERLAP", tables });
      else if (free < reach - EPS) out.push({ kind: "AISLE", tables, aisle_m: Math.max(0, round2(free - 2 * CHAIR_M)) });
    }
    elements.forEach((e, k) => { if (gapOf(outlines[i], e) < EPS) out.push({ kind: "ON_ELEMENT", table: t.number, element: plan.elements[k].name }); });
  });
  const severity = (w: Warning) => (w.kind === "AISLE" ? 1 : 0);
  return out.sort((a, b) => severity(a) - severity(b));
}

// Dónde se busca primero lugar, como en B02: escenario arriba al centro, mesa de honor frente a él, barra y entrada abajo
const ANCHOR: Partial<Record<ElementKind | TableShape, Point>> = { STAGE: [0.5, 0], VIP: [0.5, 0.25], DANCE_FLOOR: [0.5, 0.5], BAR: [0, 1], ENTRANCE: [1, 1] };

/** Lugar para una pieza nueva: el primero que respeta el pasillo; si no hay, el primero sin encimarse; si no, el centro. */
export function findSpot<T extends PlanTable | PlanElement>(room: Room, plan: Plan, piece: T): T {
  const isTable = "seats" in piece;
  const tables = plan.tables.map(outline);
  const elements = plan.elements.map(outline);
  const edge = isTable ? CHAIR_M : 0;
  const steps = (half: number, side: number) => {
    const [first, last] = [half + edge, side - half - edge];
    if (last < first) return [];
    return [...Array.from({ length: Math.floor((last - first) / STEP_M + EPS) + 1 }, (_, i) => first + i * STEP_M), last];
  };
  const [hx, hy] = halfBox(piece);
  const spots = steps(hy, room.width_m).flatMap((y) => steps(hx, room.length_m).map((x): Point => [x, y]));
  const anchor = ANCHOR[isTable ? piece.shape : (piece as PlanElement).kind];
  if (anchor) {
    const far = ([x, y]: Point) => Math.hypot(x - anchor[0] * room.length_m, y - anchor[1] * room.width_m);
    spots.sort((a, b) => far(a) - far(b));
  }
  let fallback: T | null = null;
  for (const [x, y] of spots) {
    const spot = keepInside(room, { ...piece, x_m: x, y_m: y });
    const o = outline(spot);
    if (elements.some((e) => gapOf(o, e) < (isTable ? CHAIR_M : EPS))) continue;
    const nearest = Math.min(Infinity, ...tables.map((t) => gapOf(o, t)));
    if (nearest >= (isTable ? MIN_AISLE_M + 2 * CHAIR_M : CHAIR_M) - EPS) return spot;
    if (!fallback && nearest > EPS) fallback = spot;
  }
  return fallback ?? keepInside(room, { ...piece, x_m: room.length_m / 2, y_m: room.width_m / 2 });
}

export const samePlan = (a: Plan, b: Plan) => JSON.stringify(a) === JSON.stringify(b);
