// C05 · dibuja las tres formas de la encuesta con las reglas del simulador de WhatsApp y toma la captura.
// No arranca la app: lee las funciones `options` y `botText` de apps/web/app/(portal)/simulador-whatsapp/page.tsx,
// las transpila con el TypeScript de apps/web y pinta las burbujas con el mismo marcado y el CSS ya compilado de apps/web.
// Uso (desde la raíz del repo): node docs/sprint11/c05/pantalla_c05.mjs
import { createRequire } from "node:module";
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { OPTIONS, conversation, templateText, templateTitles, totalTaps } from "./encuesta_c05.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const web = join(here, "..", "..", "..", "apps", "web");
const require = createRequire(join(web, "package.json"));
const ts = require("typescript");
const { chromium } = require("playwright");

// 1. Las reglas del simulador, tal cual están en page.tsx (todo lo que va antes del componente)
const page = readFileSync(join(web, "app", "(portal)", "simulador-whatsapp", "page.tsx"), "utf8");
const start = page.indexOf("type Msg =");
const end = page.indexOf("export default function");
if (start < 0 || end < 0) throw new Error("page.tsx cambió: no encuentro las funciones del simulador");
const js = ts.transpileModule(page.slice(start, end), { compilerOptions: { target: ts.ScriptTarget.ES2022 } }).outputText;
const sim = new Function(`${js}\nreturn { options, botText, TEMPLATE_BUTTONS };`)();

// 2. Lo que el 11b le agrega al simulador: los títulos de la plantilla encuesta_evento y su texto (como invitacion_evento)
const VARS = { name: "Ana", event: "la boda de Camila y Andrés", location: "Salón Gran Imperial" };
const names = { A: "encuesta_evento_a", B: "encuesta_evento", C: "encuesta_evento_c" };
for (const [opt, name] of Object.entries(names)) sim.TEMPLATE_BUTTONS[name] = templateTitles(opt);
const botText = (m, opt) => (m.body.template?.name?.startsWith("encuesta_evento") ? templateText(VARS, opt) : sim.botText(m));

// 3. Una conversación por forma, con las mismas calificaciones: salón 5, banquete 4, atención 2
const SCORES = [5, 4, 2];
const COMMENT = "Todo muy bien. Solo el aire del foyer estaba frío al inicio.";
const ID = "3f2b8c1e-9a7d-4c55-8e21-6b0f4d2a9c10";
const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function bubble(m, opt, i) {
  const msg = { id: String(i), direction: m.direction, kind: "", body: m.body, status: "", created_at: "" };
  if (m.direction === "IN") {
    return `<li class="ml-auto max-w-[80%] rounded-card rounded-tr-none bg-[#E1FFC7] px-3 py-2 shadow-card">
      <p class="whitespace-pre-wrap text-on-surface">${esc(m.body.text ?? "")}</p>
      <p class="text-right text-label font-normal text-on-surface-variant">10:${30 + i} <span class="material-symbols-outlined align-middle text-sm text-[#34B7F1]" aria-hidden>done_all</span></p></li>`;
  }
  const buttons = sim.options(msg).map((o) => `<button type="button" class="mt-2 w-full rounded-control border border-outline bg-surface-low py-2 font-semibold text-gold-ink">${esc(o.label)}</button>`).join("");
  const isList = m.body.interactive?.type === "list";
  return `<li class="max-w-[85%] rounded-card rounded-tl-none bg-surface p-3 shadow-card">
      <p class="mb-1 flex items-center gap-1 font-semibold text-gold-ink"><span class="material-symbols-outlined text-base" aria-hidden>favorite</span>Asistente Salón Gran Imperial</p>
      <p class="whitespace-pre-wrap break-words text-on-surface">${esc(botText(msg, opt))}</p>${buttons}
      ${isList ? `<p class="mt-1 text-label text-error">En un teléfono real es un botón «${esc(m.body.interactive.action.button)}» que abre la lista: +1 toque.</p>` : ""}
      <p class="text-right text-label font-normal text-on-surface-variant">10:${30 + i}</p></li>`;
}

function phone(opt) {
  const { msgs } = conversation(opt, ID, VARS, SCORES, COMMENT);
  const taps = totalTaps(opt, SCORES);
  return `<div class="space-y-3" id="forma-${opt}">
    <h2 class="font-display text-2xl text-on-surface">${esc(OPTIONS[opt].name)}</h2>
    <p class="text-label text-on-surface-variant">Salón 5, banquete 4, atención 2: <strong class="text-on-surface">${taps} toques</strong> en un teléfono real</p>
    <section aria-label="Teléfono simulado" class="flex w-[400px] flex-col overflow-hidden rounded-[40px] border-8 border-navy bg-[#EFEAE2] shadow-card">
      <header class="flex items-center gap-3 bg-[#128C7E] px-4 pb-3 pt-5 text-white">
        <span class="material-symbols-outlined" aria-hidden>arrow_back</span>
        <span class="grid h-10 w-10 place-items-center rounded-full bg-navy font-display text-gold-soft">SG</span>
        <div class="min-w-0 flex-1 leading-tight"><p class="truncate font-semibold">Salón Gran Imperial</p>
          <p class="text-label font-normal text-white/80">● En línea · Salón Studio Bot</p></div>
        <span class="material-symbols-outlined" aria-hidden>call</span>
      </header>
      <div class="flex items-center justify-between bg-navy px-4 py-2 text-label text-white"><span>Simulador · nada sale a WhatsApp</span>
        <span class="rounded-full bg-gold-soft px-2 py-0.5 text-gold-ink">Prototipo C05</span></div>
      <ol class="flex-1 space-y-3 px-3 py-4" aria-label="Conversación">
        <li class="mx-auto w-fit rounded-control bg-surface px-3 py-1 text-label text-on-surface-variant">HOY · DÍA SIGUIENTE AL CIERRE</li>
        ${msgs.map((m, i) => bubble(m, opt, i)).join("\n")}
      </ol>
    </section></div>`;
}

const cssPath = join(web, ".next-e2e", "static", "css", "app", "layout.css");
if (!existsSync(cssPath)) throw new Error("Falta el CSS compilado de apps/web (.next-e2e): corre antes el build de e2e de apps/web");
const out = join(here, "c05_prototipo.html");
writeFileSync(out, `<!doctype html><html lang="es"><head><meta charset="utf-8"><title>C05 · prototipo de la encuesta</title>
<link rel="stylesheet" href="${relative(here, cssPath).replace(/\\/g, "/")}">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@20..48,100..700,0..1,-50..200&display=block">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600&family=Playfair+Display:wght@500&display=block">
<style>:root{--font-jakarta:'Plus Jakarta Sans';--font-playfair:'Playfair Display'} body{font-family:'Plus Jakarta Sans',system-ui,sans-serif}</style>
</head><body class="bg-background"><main class="flex flex-wrap items-start gap-8 px-8 pb-10 pt-6">
${["B", "A", "C"].map(phone).join("\n")}
</main></body></html>`);

// 4. La captura (Chromium de Playwright de apps/web, sin servidor)
const browser = await chromium.launch();
const tab = await browser.newPage({ viewport: { width: 1420, height: 900 }, deviceScaleFactor: 1 });
await tab.goto(pathToFileURL(out).href, { waitUntil: "networkidle" });
await tab.evaluate(() => document.fonts.ready);
await tab.screenshot({ path: join(here, "c05_opciones.png"), fullPage: true });
await tab.locator("#forma-B").screenshot({ path: join(here, "c05_opcion_B.png") });
await browser.close();
console.log("listo:", relative(process.cwd(), out), "c05_opciones.png", "c05_opcion_B.png");
