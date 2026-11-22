// C05 · encuesta post-evento (Op §2.6, PLAN_FASE3 §4, Q13). Prototipo de docs/SPRINT11B_DISENO.md §5.
// Arma los mensajes exactos de WhatsApp (formato de Meta) de las tres formas que se compararon y cuenta los toques.
// `apply` es el bosquejo de la función pura del core-api (survey_flow.apply_tap): recibe la fila y un toque y
// devuelve la fila nueva y los mensajes. Correr `node encuesta_c05.mjs` hace la autoprueba y escribe la tabla de toques.
import assert from "node:assert/strict";

export const QUESTIONS = [ // las tres calificaciones de PLAN_FASE3 §4: salón, banquete y atención
  { key: "salon", text: "¿Cómo calificas el *salón*?" },
  { key: "banquet", text: "¿Y el *banquete*?" },
  { key: "service", text: "¿Y la *atención* del personal?" },
];
export const COMMENT_TEXT = "¡Gracias! ¿Algo que podamos mejorar? Escríbelo aquí (opcional).";
export const THANKS_TEXT = "¡Gracias por tu comentario! Lo compartimos con el equipo del salón.";
const BUTTON_MAX = 20; // límite de Meta para el título de un botón de respuesta
const ROW_MAX = 24; // y para el título de una fila de lista

// Las tres formas. Cada una dice qué botones lleva la pregunta y qué hace cada toque.
export const OPTIONS = {
  A: { // Malo / Regular / Bien, y luego el detalle
    name: "A · Malo / Regular / Bien y luego el detalle",
    first: [["Bien", "alto"], ["Regular", "3"], ["Malo", "bajo"]],
    refine: { alto: [["5 · Excelente", "5"], ["4 · Muy bien", "4"]], bajo: [["2 · Malo", "2"], ["1 · Muy malo", "1"]] },
  },
  B: { // 5 y 4 directos; 1 a 3 abre el detalle
    name: "B · 5 y 4 directos, 1 a 3 con detalle",
    first: [["5 · Excelente", "5"], ["4 · Muy bien", "4"], ["1 a 3", "bajo"]],
    refine: { bajo: [["3 · Regular", "3"], ["2 · Malo", "2"], ["1 · Muy malo", "1"]] },
  },
  C: { // una lista con las cinco calificaciones
    name: "C · Lista con 1 a 5",
    list: [["5 · Excelente", "5"], ["4 · Muy bien", "4"], ["3 · Regular", "3"], ["2 · Malo", "2"], ["1 · Muy malo", "1"]],
  },
};

const tapId = (surveyId, q, v) => `enc:${surveyId}:${q}:${v}`;
const TAP = /^enc:([0-9a-f-]{36}):(salon|banquet|service):([1-5]|alto|bajo|abrir)$/;
export function parseTap(id) { // en la frontera (broker → core-api); lanza si no es un toque de la encuesta
  const m = TAP.exec(id ?? "");
  if (!m) throw new Error("No es un toque de la encuesta");
  return { surveyId: m[1], q: m[2], v: m[3] };
}

const buttons = (surveyId, q, pairs) => pairs.map(([title, v]) => ({ type: "reply", reply: { id: tapId(surveyId, q, v), title } }));
const interactive = (text, surveyId, q, pairs) => ({
  type: "interactive", interactive: { type: "button", body: { text }, action: { buttons: buttons(surveyId, q, pairs) } },
});
const list = (text, surveyId, q, pairs) => ({
  type: "interactive", interactive: { type: "list", body: { text }, action: { button: "Ver calificaciones", sections: [
    { title: "Calificación", rows: pairs.map(([title, v]) => ({ id: tapId(surveyId, q, v), title })) }] } },
});
const text = (body) => ({ type: "text", text: { body } });

// La primera pregunta va en la plantilla encuesta_evento (fuera de la ventana de 24 h solo sale una plantilla, P-39).
// Variables: nombre, evento y recinto. Los títulos de sus botones se aprueban en Meta; el payload se pone al enviar.
export function template(opt, surveyId, vars) {
  const first = OPTIONS[opt].first ?? [["Calificar", "abrir"]];
  return {
    type: "template", template: { name: `encuesta_evento${opt === "B" ? "" : `_${opt.toLowerCase()}`}`, language: { code: "es_MX" }, components: [
      { type: "body", parameters: [vars.name, vars.event, vars.location].map((t) => ({ type: "text", text: t })) },
      ...first.map(([, v], i) => ({ type: "button", sub_type: "quick_reply", index: String(i),
        parameters: [{ type: "payload", payload: opt === "C" ? `enc:${surveyId}:salon:abrir` : tapId(surveyId, "salon", v) }] })),
    ] },
  };
}
export const templateTitles = (opt) => (OPTIONS[opt].first ?? [["Calificar", "abrir"]]).map(([t]) => t);
export const templateText = (vars, opt) => `¡Gracias por celebrar con nosotros, ${vars.name}! Fue un gusto recibirlos en ${vars.event} en ${vars.location}.
${opt === "C" ? "Queremos saber cómo te fue: son 3 preguntas." : QUESTIONS[0].text}`;

// survey_flow.apply_tap: la fila es {salon, banquet, service} (NULL = sin contestar). Pura, sin I/O.
// Regla: el último toque de una pregunta gana; la siguiente pregunta sale solo la primera vez que se contesta esta.
export function apply(opt, row, tap) {
  const o = OPTIONS[opt];
  const idx = QUESTIONS.findIndex((x) => x.key === tap.q);
  if (o.refine?.[tap.v]) return { row, messages: [interactive("¿Cuál le das?", tap.surveyId, tap.q, o.refine[tap.v])] };
  const value = Number(tap.v);
  assert.ok(value >= 1 && value <= 5, "calificación fuera de 1 a 5");
  const next = { ...row, [tap.q]: value };
  if (row[tap.q] != null) return { row: next, messages: [text("Anotado.")] }; // cambia su calificación; no repite preguntas
  if (idx === QUESTIONS.length - 1) return { row: next, messages: [text(COMMENT_TEXT)] };
  return { row: next, messages: [ask(opt, tap.surveyId, idx + 1)] };
}
export function ask(opt, surveyId, idx) {
  const q = QUESTIONS[idx];
  return OPTIONS[opt].list ? list(q.text, surveyId, q.key, OPTIONS[opt].list) : interactive(q.text, surveyId, q.key, OPTIONS[opt].first);
}

// Los toques que hacen falta para dar `score` en una pregunta (en un teléfono real; la lista pide abrirla y elegir)
export function tapsFor(opt, score) {
  if (opt === "C") return 2;
  const v = OPTIONS[opt].first.find(([, x]) => x === String(score));
  return v ? 1 : 2;
}
export const totalTaps = (opt, scores) => scores.reduce((n, s) => n + tapsFor(opt, s), 0) + (opt === "C" ? 1 : 0); // C: + "Calificar"

// Una conversación completa: lo que sale (OUT) y lo que toca o escribe el invitado (IN), en el orden del chat
export function conversation(opt, surveyId, vars, scores, comment) {
  const msgs = [{ direction: "OUT", body: template(opt, surveyId, vars) }];
  let row = { salon: null, banquet: null, service: null };
  const tapOn = (body, id, title) => { msgs.push({ direction: "IN", body: { reply: { id, title }, text: title } }); };
  if (opt === "C") {
    tapOn(null, `enc:${surveyId}:salon:abrir`, "Calificar");
    msgs.push({ direction: "OUT", body: ask("C", surveyId, 0) });
  }
  QUESTIONS.forEach((q, i) => {
    const want = String(scores[i]);
    const o = OPTIONS[opt];
    const pairs = o.list ?? o.first;
    const direct = pairs.find(([, v]) => v === want);
    const via = direct ?? pairs.find(([, v]) => o.refine?.[v]?.some(([, x]) => x === want));
    const steps = [via];
    if (!direct) steps.push(o.refine[via[1]].find(([, x]) => x === want));
    for (const [title, v] of steps) {
      const id = tapId(surveyId, q.key, v);
      tapOn(null, id, title);
      const out = apply(opt, row, parseTap(id));
      row = out.row;
      out.messages.forEach((m) => msgs.push({ direction: "OUT", body: m }));
    }
  });
  if (comment) {
    msgs.push({ direction: "IN", body: { text: comment } });
    msgs.push({ direction: "OUT", body: text(THANKS_TEXT) });
  }
  return { msgs, row };
}

// ---------- autoprueba ----------
function selfCheck() {
  const id = "3f2b8c1e-9a7d-4c55-8e21-6b0f4d2a9c10";
  const vars = { name: "Ana", event: "la boda de Camila y Andrés", location: "Salón Gran Imperial" };
  for (const opt of ["A", "B", "C"]) {
    const o = OPTIONS[opt];
    for (const pairs of [o.first, o.list, ...Object.values(o.refine ?? {})].filter(Boolean)) {
      for (const [t] of pairs) assert.ok(t.length <= (o.list ? ROW_MAX : BUTTON_MAX), `título largo: ${t}`);
      if (!o.list) assert.ok(pairs.length <= 3, "Meta: hasta 3 botones por mensaje");
    }
    for (const scores of [[5, 5, 5], [4, 3, 1], [2, 5, 3]]) {
      const { msgs, row } = conversation(opt, id, vars, scores, "Todo bien");
      assert.deepEqual([row.salon, row.banquet, row.service], scores, `${opt}: la fila guarda lo que tocó`);
      const taps = msgs.filter((m) => m.direction === "IN" && m.body.reply).length;
      // abrir una lista es un toque que no deja mensaje: el chat (y el simulador) ven uno menos por pregunta
      const opens = o.list ? QUESTIONS.length : 0;
      assert.equal(taps + opens, totalTaps(opt, scores), `${opt}: toques contados = toques del chat`);
      for (const m of msgs) if (m.body.reply) parseTap(m.body.reply.id);
    }
  }
  // tocar otra vez una pregunta ya contestada cambia la calificación y no repite preguntas
  const again = apply("B", { salon: 5, banquet: null, service: null }, parseTap(`enc:${id}:salon:4`));
  assert.equal(again.row.salon, 4);
  assert.equal(again.messages[0].type, "text");
  assert.throws(() => parseTap(`enc:${id}:salon:7`));
  assert.throws(() => parseTap(`rsvp:si:${id}`));
}

function tapTable() {
  const all = [];
  for (let a = 1; a <= 5; a++) for (let b = 1; b <= 5; b++) for (let c = 1; c <= 5; c++) all.push([a, b, c]);
  const rows = ["A", "B", "C"].map((opt) => {
    const n = all.map((s) => totalTaps(opt, s));
    return [OPTIONS[opt].name, totalTaps(opt, [5, 5, 5]), totalTaps(opt, [4, 4, 4]), totalTaps(opt, [5, 4, 3]),
      totalTaps(opt, [2, 1, 2]), Math.min(...n), Math.max(...n), (n.reduce((x, y) => x + y, 0) / n.length).toFixed(2)];
  });
  return ["| Forma | 5,5,5 | 4,4,4 | 5,4,3 | 2,1,2 | mín. | máx. | promedio (125 combinaciones) |", "|---|---|---|---|---|---|---|---|",
    ...rows.map((r) => `| ${r.join(" | ")} |`)].join("\n");
}

if (import.meta.url === `file:///${process.argv[1].replace(/\\/g, "/")}` || process.argv[1]?.endsWith("encuesta_c05.mjs")) {
  selfCheck();
  console.log("autoprueba: ok\n");
  console.log(tapTable());
}
