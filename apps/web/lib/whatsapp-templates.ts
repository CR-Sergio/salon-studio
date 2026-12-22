// El texto de las plantillas vive en Meta: A03 y el simulador lo arman igual a partir de sus variables.
type TemplateComponent = { type: string; parameters?: { type: string; text?: string; payload?: string }[] };
export type Template = { name?: string; components?: TemplateComponent[] };

// C02: la plantilla invitacion_evento con sus 6 variables (anfitriones, tipo, fecha, recinto, fecha límite, pases)
function invitationText(t: Template): string {
  const [hosts, kind, day, place, deadline, passes] = (t.components?.[0]?.parameters ?? []).map((p) => p.text ?? "");
  return `💌 ${hosts} te invitan a su ${kind.toLowerCase()} el ${day} en ${place}.
Pases asignados: ${passes}.
Confirma antes de: ${deadline}.`;
}

// Q25: la plantilla pase_listo trae la imagen del pase en el encabezado y su leyenda en el cuerpo
function passText(t: Template): string {
  const caption = t.components?.find((c) => c.type === "body")?.parameters?.[0]?.text;
  return `🖼️ Pase${caption ? `
${caption}` : ""}`;
}

const bodyParams = (t: Template) => (t.components?.[0]?.parameters ?? []).map((p) => p.text ?? "");

// C05 (Q28): encuesta_evento con nombre, evento y recinto
function surveyText(t: Template): string {
  const [name, event, place] = bodyParams(t);
  return `¡Gracias por celebrar con nosotros, ${name}! Fue un gusto recibirlos en ${event} en ${place}. ¿Cómo calificas el *salón*?`;
}

// P-42: aviso_cancelacion con nombre, evento, fecha, recinto y la frase final
function cancelText(t: Template): string {
  const [name, event, day, place, detail] = bodyParams(t);
  return `Hola ${name}. Te avisamos que ${event}, del ${day} en ${place}, se canceló. ${detail}`;
}

export function templateText(t: Template): string {
  if (t.name === "invitacion_evento") return invitationText(t);
  if (t.name === "pase_listo") return passText(t);
  if (t.name === "encuesta_evento") return surveyText(t);
  if (t.name === "aviso_cancelacion") return cancelText(t);
  return bodyParams(t)[0] || `Plantilla «${t.name}»`;
}
