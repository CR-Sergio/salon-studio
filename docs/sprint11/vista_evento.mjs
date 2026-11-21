// Vista del skill statechart para Sprint11.tla: el flujo del evento (A10, Sprint 11b).
export const title = "Sprint 11/11b · Flujo del evento (diseño final)";

export const state = (v) => {
  if (v.ev === "CANCELLED") {
    return { NONE: "Cancelado sin reembolso (0 %)", OWED: "Cancelado, reembolso por registrar", REGISTERED: "Cancelado, reembolso registrado" }[v.refund];
  }
  if (v.ev === "CLOSED") return v.survey ? "Cerrado, encuesta enviada" : "Cerrado";
  return "Confirmado (anticipo pagado)";
};

const LABELS = {
  Cancel: "El ADMIN cancela el evento",
  Close: "El coordinador cierra el evento",
  RegisterRefund: "El ejecutivo registra el reembolso",
  SendSurvey: "Al día siguiente sale la encuesta",
};

export const step = (action) => LABELS[action] ?? null; // los pasos del invitado no cambian el estado del evento
