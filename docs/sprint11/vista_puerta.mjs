// Vista del skill statechart para Sprint11.tla: la puerta con un pase de N personas (Q5, Fase 4).
export const title = "Fase 4 · Puerta con un pase de N personas (1 escáner, diseño final)";

export const state = (v) => {
  if (v.rsvp !== "CONFIRMED" || v.phone.length === 0 || v.ev === "CANCELLED") return "Sin pase válido";
  const entered = v.synced + v.l1 + v.l2;
  if (entered === 0) return "Pase válido, nadie ha entrado";
  return entered >= v.n ? "Entraron todos los de la fila" : "Entraron algunos de la fila";
};

const LABELS = {
  Scan1: "El escáner 1 deja pasar a una persona",
  Scan2: "El escáner 2 deja pasar a una persona",
  PickDish: "Elige platillo",
  PassArrives: "Llega el pase",
  TapDecline: "Toca No podré asistir",
  Cancel: "El ADMIN cancela",
};

export const step = (action, from) => {
  if (action === "HostChangesPasses") return null; // solo antes de que entre alguien; no cambia la puerta
  const base = LABELS[action] ?? action;
  if ((action === "PickDish" && from.rsvp === "DECLINED") || (action === "TapDecline" && from.rsvp === "CONFIRMED")) {
    return `${base} [si se permite cambiar la respuesta]`;
  }
  return base;
};
