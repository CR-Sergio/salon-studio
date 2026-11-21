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
  AuthorizeInvitation: "Sale la invitación",
  InvitationArrives: "Llega la invitación",
  DeadlinePasses: "Pasa la fecha límite",
  TapConfirm: "Toca Confirmar",
  OpenList: "Abre la lista de platillos",
  PickDish: "Elige platillo",
  TapDecline: "Toca No podré asistir",
  MoveOnePerson: "Cambia el platillo de una persona",
  AuthorizePass: "Sale el pase",
  PassArrives: "Llega el pase",
  Scan1: "El escáner 1 deja pasar a una persona",
  Scan2: "El escáner 2 deja pasar a una persona",
  HostChangesPasses: "El anfitrión cambia los pases",
  Cancel: "El ADMIN cancela / El coordinador cierra",
  Close: "El ADMIN cancela / El coordinador cierra",
};

const TAPS = new Set(["TapConfirm", "PickDish", "TapDecline", "MoveOnePerson"]);
const same = (x, y) => JSON.stringify(x) === JSON.stringify(y);
const answer = (v) => [v.rsvp, v.cur, v.g, v.a, v.b, v.dishes, v.pmsg];

export const step = (action, from, to) => {
  const base = LABELS[action] ?? action;
  if (TAPS.has(action) && from.late && same(answer(from), answer(to))) return `${base} [no se acepta: pasó la fecha límite]`;
  if (action === "PickDish" && from.rsvp === "DECLINED") return `${base} [cambia su respuesta]`;
  if (action === "TapDecline" && from.rsvp === "CONFIRMED") return `${base} [cambia su respuesta]`;
  return base;
};

export const group = (v) => (v.ev !== "CONFIRMED" ? "fin" : v.rsvp === "CONFIRMED" ? "confirmado" : "rsvp");
export const colors = { rsvp: "blue", confirmado: "orange", fin: "tan" };
