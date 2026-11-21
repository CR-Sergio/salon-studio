// Vista del skill statechart para Sprint11.tla: el flujo del invitado en las palabras de MrM.
export const title = "Sprint 11 · Flujo del invitado (diseño final)";

export const state = (v) => {
  if (v.ev !== "CONFIRMED") return "Evento cancelado o cerrado";
  if (v.inv === "NOT_SENT") return "Sin invitación";
  if (v.inv === "QUEUED" || v.inv === "IN_FLIGHT") return "Invitación en camino";
  if (v.rsvp === "DECLINED") return "No asistirá";
  if (v.rsvp === "CONFIRMED") return v.phone.includes(v.cur) ? "Confirmado con pase" : "Confirmado, pase en camino";
  if (v.dishes) return "Eligiendo platillo";
  return "Invitado, sin responder";
};

const LABELS = {
  SendInvitations: "Enviar invitaciones",
  InvitationArrives: "Llega la invitación",
  TapConfirm: "Toca Confirmar",
  OpenList: "Abre la lista de platillos",
  PickDish: "Elige platillo",
  TapDecline: "Toca No podré asistir",
  PassArrives: "Llega el pase",
  Cancel: "El ADMIN cancela / El coordinador cierra",
  Close: "El ADMIN cancela / El coordinador cierra",
};

export const step = (action, from, to) => {
  const base = LABELS[action] ?? action;
  if (action === "PickDish" && from.rsvp === "DECLINED") return `${base} [si se permite cambiar la respuesta]`;
  if (action === "TapDecline" && from.rsvp === "CONFIRMED") return `${base} [si se permite cambiar la respuesta]`;
  return base;
};

export const group = (v) => (v.ev !== "CONFIRMED" ? "fin" : v.rsvp === "CONFIRMED" ? "confirmado" : "rsvp");
export const colors = { rsvp: "fill:#F4F4F1", confirmado: "fill:#FDCD7C", fin: "fill:#E2E3E0" };
