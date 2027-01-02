"use client";

import type Konva from "konva";
import { useEffect, useRef, useState } from "react";
import { Circle, Group, Layer, Line, Rect, Stage, Text } from "react-konva";
import { onThemeChange } from "@/lib/theme";
import { CHAIR_M, halfBox, keepInside, type Placement, type Plan, type PlanElement, type PlanTable, type Room } from "@/lib/layout-geometry";

// SRS §6 Fase 4: Konva.js. El lienzo dibuja en metros × escala; todo lo que hace el ratón también se puede con los campos del panel.
export type Selection = { table: number } | { element: number } | null;
const MIN_PX_PER_M = 14;
const TOUCH_MIN_PX_PER_M = 24; // en el teléfono el plano se desplaza en vez de encogerse hasta no leerse ni poder tocarse
const TOUCH_OR_NARROW = "(pointer: coarse), (max-width: 767px)";
const MIN_FONT = 12; // IDENTIDAD_VISUAL
const SNAP_M = 0.1;

interface Props {
  room: Room;
  plan: Plan;
  zoom: number;
  selection: Selection;
  alerted: Set<number>; // mesas con aviso de servicio
  seatedAt: (n: number) => number;
  editable: boolean;
  onSelect: (s: Selection) => void;
  onMove: (s: NonNullable<Selection>, x_m: number, y_m: number) => void;
}

// Konva pinta en un lienzo y no lee clases: los mismos tokens de globals.css, resueltos
const TOKENS = {
  ink: "on-surface", muted: "on-surface-variant", outline: "outline", surface: "surface", low: "surface-low", high: "surface-high", accent: "gold-text",
  error: "error", stage: "violeta", stageBg: "violeta-bg", dance: "rosa", danceBg: "rosa-bg", bar: "ambar", barBg: "ambar-bg", door: "success", doorBg: "success-bg",
} as const;
type Theme = Record<keyof typeof TOKENS, string> & { font: string };

export default function FloorPlan({ room, plan, zoom, selection, alerted, seatedAt, editable, onSelect, onMove }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [theme, setTheme] = useState<Theme | null>(null);

  useEffect(() => {
    const el = box.current!;
    const observer = new ResizeObserver(() => setWidth(el.clientWidth));
    observer.observe(el);
    const read = () => {
      const css = getComputedStyle(el);
      const color = (name: string) => `rgb(${css.getPropertyValue(`--c-${name}`).trim().split(/\s+/).join(",")})`;
      setTheme({ ...Object.fromEntries(Object.entries(TOKENS).map(([k, name]) => [k, color(name)])), font: css.fontFamily } as Theme);
    };
    document.fonts.ready.then(read); // Konva no vuelve a dibujar cuando llega la fuente
    const unwatch = onThemeChange(read);
    return () => { observer.disconnect(); unwatch(); };
  }, []);

  const minPx = window.matchMedia(TOUCH_OR_NARROW).matches ? TOUCH_MIN_PX_PER_M : MIN_PX_PER_M;
  const px = Math.max(minPx, width / room.length_m) * zoom;
  const [w, h] = [room.length_m * px, room.width_m * px];
  const lines = (side: number) => Array.from({ length: Math.ceil(side) - 1 }, (_, i) => i + 1);

  const drag = (which: NonNullable<Selection>, p: Placement) => ({
    x: p.x_m * px, y: p.y_m * px,
    draggable: editable,
    dragDistance: 3,
    dragBoundFunc(this: Konva.Node, pos: { x: number; y: number }) {
      const snap = (v: number) => Math.round(v / px / SNAP_M) * SNAP_M;
      const inside = keepInside(room, { ...p, x_m: snap(pos.x), y_m: snap(pos.y) });
      return { x: inside.x_m * px, y: inside.y_m * px };
    },
    onDragStart: () => onSelect(which),
    onDragEnd: (e: Konva.KonvaEventObject<DragEvent>) => onMove(which, e.target.x() / px, e.target.y() / px),
    onClick: () => onSelect(which),
    onTap: () => onSelect(which),
    onMouseEnter: (e: Konva.KonvaEventObject<MouseEvent>) => cursor(e, editable ? "grab" : "pointer"),
    onMouseLeave: (e: Konva.KonvaEventObject<MouseEvent>) => cursor(e, "default"),
  });

  const label = (t: Theme, y: number, text: string, size: number, fill: string, bold: boolean, boxWidth: number) => (
    <Text text={text} x={-boxWidth / 2} y={y} width={boxWidth} align="center" fontFamily={t.font} fontSize={size} fontStyle={bold ? "bold" : "normal"} fill={fill}
      wrap="none" ellipsis listening={false} />
  );

  function table(t: Theme, p: PlanTable) {
    const [selected, alert] = [!!selection && "table" in selection && selection.table === p.number, alerted.has(p.number)];
    const taken = seatedAt(p.number);
    const over = taken > p.seats;
    const [lw, ww, chair] = [p.length_m * px, p.width_m * px, CHAIR_M * px];
    const stroke = selected ? t.accent : alert || over ? t.error : p.shape === "VIP" ? t.accent : t.muted;
    const paint = { fill: selected ? t.surface : t.low, stroke, strokeWidth: selected ? 3 : 1.5 };
    const chairs = { stroke: alert ? t.error : t.outline, strokeWidth: 1, dash: [4, 3], listening: false };
    const size = Math.min(15, Math.max(MIN_FONT, px * 0.5));
    const [halfX, halfY] = halfBox(p);
    const span = Math.max(halfX * 2 * px + chair, size * 7);
    const thin = halfY * 2 * px < size * 2.4;
    const name = `${p.shape === "VIP" ? "★ " : ""}${lw < size * (thin ? 8 : 4.5) ? "" : "Mesa "}${p.number}`;
    return (
      <Group key={p.number} {...drag({ table: p.number }, p)}>
        {p.shape === "ROUND" ? (
          <><Circle radius={lw / 2 + chair} {...chairs} /><Circle radius={lw / 2} {...paint} /></>
        ) : (
          <Group rotation={p.rotation_deg}>
            <Rect x={-lw / 2 - chair} y={-ww / 2 - chair} width={lw + 2 * chair} height={ww + 2 * chair} cornerRadius={6} {...chairs} />
            <Rect x={-lw / 2} y={-ww / 2} width={lw} height={ww} cornerRadius={4} {...paint} />
          </Group>
        )}
        {thin ? label(t, -size / 2, `${name} · ${taken}/${p.seats}`, size, over ? t.error : t.ink, true, span) : <>
          {label(t, -size * 1.05, name, size, t.ink, true, span)}
          {label(t, size * 0.1, `${taken}/${p.seats}`, Math.max(MIN_FONT, size * 0.9), over ? t.error : t.muted, over, span)}
        </>}
      </Group>
    );
  }

  function element(t: Theme, p: PlanElement, i: number) {
    const selected = !!selection && "element" in selection && selection.element === i;
    const [lw, ww] = [p.length_m * px, p.width_m * px];
    const [ink, fill] = p.kind === "STAGE" ? [t.stage, t.stageBg] : p.kind === "DANCE_FLOOR" ? [t.dance, t.danceBg] : p.kind === "BAR" ? [t.bar, t.barBg] : p.kind === "ENTRANCE" ? [t.door, t.doorBg] : [t.ink, t.low];
    const size = Math.min(16, Math.max(MIN_FONT, px * 0.55));
    const upright = p.rotation_deg > 90 && p.rotation_deg <= 270 ? 180 : 0; // el nombre nunca queda de cabeza
    return (
      <Group key={`e${i}`} {...drag({ element: i }, p)}>
        <Group rotation={p.rotation_deg}>
          <Rect x={-lw / 2} y={-ww / 2} width={lw} height={ww} cornerRadius={6} fill={fill}
            stroke={selected ? t.accent : fill === t.low ? t.outline : fill} strokeWidth={selected ? 3 : 1.5} />
          <Group rotation={upright}>
            {label(t, ww > size * 3 ? -size : -size / 2, p.name, size, ink, true, lw)}
            {ww > size * 3 && label(t, size * 0.3, `${p.length_m} × ${p.width_m} m`, Math.max(MIN_FONT, size * 0.8), ink, false, lw)}
          </Group>
        </Group>
      </Group>
    );
  }

  return (
    <div ref={box} data-testid="b02-plano" data-px={px} className="max-h-[70vh] overflow-auto rounded-card border border-outline bg-surface">
      {width > 0 && theme && (
        <Stage width={w} height={h} onMouseDown={(e) => { if (e.target === e.target.getStage()) onSelect(null); }} onTap={(e) => { if (e.target === e.target.getStage()) onSelect(null); }}>
          <Layer listening={false}>
            {lines(room.length_m).map((m) => <Line key={`x${m}`} points={[m * px, 0, m * px, h]} stroke={m % 5 ? theme.low : theme.outline} strokeWidth={1} />)}
            {lines(room.width_m).map((m) => <Line key={`y${m}`} points={[0, m * px, w, m * px]} stroke={m % 5 ? theme.low : theme.outline} strokeWidth={1} />)}
            {lines(room.length_m).filter((m) => m % 5 === 0).map((m) => <Text key={`tx${m}`} x={m * px + 3} y={3} text={`${m} m`} fontSize={MIN_FONT} fill={theme.muted} fontFamily={theme.font} />)}
            {lines(room.width_m).filter((m) => m % 5 === 0).map((m) => <Text key={`ty${m}`} x={3} y={m * px + 3} text={`${m} m`} fontSize={MIN_FONT} fill={theme.muted} fontFamily={theme.font} />)}
          </Layer>
          <Layer>
            {plan.elements.map((e, i) => element(theme, e, i))}
            {plan.tables.map((t) => table(theme, t))}
          </Layer>
        </Stage>
      )}
    </div>
  );
}

function cursor(e: Konva.KonvaEventObject<MouseEvent>, value: string) {
  const stage = e.target.getStage();
  if (stage) stage.container().style.cursor = value;
}
