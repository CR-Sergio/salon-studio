import type { EventType } from "./api";

/** Un color por tipo de evento, el mismo en cada pantalla ya rediseñada (docs/IDENTIDAD_VISUAL.md). */
export const EVENT_TONE: Record<EventType, string> = {
  BODA: "bg-rosa-bg text-rosa",
  XV_ANOS: "bg-violeta-bg text-violeta",
  CORPORATIVO: "bg-cian-bg text-cian",
  ANIVERSARIO: "bg-ambar-bg text-ambar",
  OTRO: "bg-surface-high text-on-surface",
};
