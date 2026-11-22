// Vista del skill statechart para Sprint11b.tla: el ciclo de vida del evento en las palabras de A10.
export const title = "Sprint 11b, ciclo de vida del evento (diseño final)";

const purged = (v) => (v.gdata === "PURGED" ? " (teléfonos y conversaciones borrados)" : "");

export const state = (v) => {
  if (v.ev === "CONFIRMED") {
    return { ANTES: "Confirmado, antes de la fecha", DIA: "Confirmado, ya fue el día del evento", MAS_90: "Confirmado sin cerrar, 90 días después" }[v.day] + purged(v);
  }
  if (v.ev === "CLOSED") {
    const survey = v.surveys > 0 ? ", encuesta enviada" : v.due ? ", encuesta por salir" : "";
    return `Cerrado${survey}${purged(v)}`;
  }
  const refund = !v.owed ? "Cancelado sin reembolso (0 %)" : v.regs > 0 ? "Cancelado, reembolso registrado" : "Cancelado, reembolso por registrar";
  return refund + purged(v);
};

const WHAT = { INVITATION: "la invitación", PASS: "el pase", ANSWER: "una respuesta del bot", CANCEL_NOTICE: "el aviso de cancelación" };
const EV = { CONFIRMED: "confirmado", CLOSED: "cerrado", CANCELLED: "cancelado" };
const added = (from, to) => to.q.filter((p) => !from.q.includes(p));
const removed = (from, to) => from.q.filter((p) => !to.q.includes(p));

export const step = (action, from, to) => {
  switch (action) {
    case "TimePasses": return from.day === "ANTES" ? "Llega el día del evento" : "Pasan 90 días desde el evento";
    case "CancelRead": return "El ADMIN toca Cancelar (se lee el evento)";
    case "CancelLocked":
    case "CancelCommit": return to.notices > from.notices ? "El ADMIN cancela" : null;
    case "Close": return "El coordinador cierra el evento (asistencia a mano)";
    case "RefundRead":
    case "RefundCommit": return to.regs > from.regs ? "El ejecutivo registra el reembolso" : "El ejecutivo toca Registrar reembolso";
    case "Enqueue": return `Se encola ${WHAT[added(from, to)[0]]} [evento ${EV[from.ev]}]`;
    case "Authorize": {
      const p = WHAT[removed(from, to)[0]];
      return to.badSend !== from.badSend || to.wrongRefusal === from.wrongRefusal && !to.wrongRefusal ? `Sale ${p} [evento ${EV[from.ev]}]` : `authorize-send rechaza ${p} [evento ${EV[from.ev]}]`;
    }
    case "SurveyDue": return "Llegan las 10:00 del día siguiente al cierre";
    case "Claim": return "El tick del broker toma la encuesta";
    case "AuthorizeSurvey":
      if (to.surveys > from.surveys) return "Sale la encuesta";
      return to.wrongRefusal && !from.wrongRefusal ? "authorize-send rechaza la encuesta" : "No sale otra vez [ya enviada]";
    case "OtherEventStarts": return "Otro evento invita al mismo teléfono";
    case "RetentionPick": return "P-45 elige los datos vencidos";
    case "BrokerPurges": return "El broker borra la conversación";
    case "RetentionDone": return "P-45 borra teléfonos y conversaciones";
    case "RetentionCrash": return "El broker se cae a media limpieza";
    default: return null;
  }
};

export const group = (v) => ({ CONFIRMED: "vigente", CLOSED: "cerrado", CANCELLED: "cancelado" })[v.ev];
export const colors = { vigente: "blue", cerrado: "orange", cancelado: "tan" };
