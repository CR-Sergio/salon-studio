// Generador de mockups de Salón Studio en Google Stitch.
// Uso:
//   node generar.mjs              -> genera todas las pantallas que falten (se puede reanudar)
//   node generar.mjs A05 B02      -> genera solo las pantallas cuyo id empiece con esos códigos
//   node generar.mjs --editar     -> aplica las ediciones de ediciones.mjs a pantallas ya generadas
//   node generar.mjs --descargar  -> vuelve a descargar HTML e imagen de todas las pantallas
//   node generar.mjs --probar     -> solo prueba la llave y lista tus proyectos
//
// Resultado: carpeta mockups/<id>/ con screen.html y screen.png, y estado.json con los IDs de Stitch.

import fs from "node:fs";
import path from "node:path";
import readline from "node:readline/promises";
import { fileURLToPath } from "node:url";
import { Stitch, StitchToolClient, Screen } from "@google/stitch-sdk";
import { PANTALLAS, SISTEMA_VISUAL } from "./pantallas.mjs";

const DIR = path.dirname(fileURLToPath(import.meta.url));
const ENV = path.join(DIR, ".env");
const ESTADO = path.join(DIR, "estado.json");
const SALIDA = path.join(DIR, "mockups");
const NOMBRE_PROYECTO = "Salón Studio – Sistema de Eventos";

// ---------- utilidades ----------
const log = (...a) => console.log(new Date().toLocaleTimeString("es-MX"), ...a);
const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

function leerEstado() {
  if (!fs.existsSync(ESTADO)) return { projectId: null, pantallas: {} };
  return JSON.parse(fs.readFileSync(ESTADO, "utf8"));
}
function guardarEstado(e) {
  fs.writeFileSync(ESTADO, JSON.stringify(e, null, 2));
}

async function obtenerLlave() {
  if (process.env.STITCH_API_KEY) return process.env.STITCH_API_KEY.trim();
  if (fs.existsSync(ENV)) {
    const m = fs.readFileSync(ENV, "utf8").match(/^\s*STITCH_API_KEY\s*=\s*"?([^"\r\n]+)"?/m);
    if (m) return m[1].trim();
  }
  const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
  const k = (await rl.question("Pega tu API key de Stitch (se guardará en .env de esta carpeta): ")).trim();
  rl.close();
  if (!k) throw new Error("No se proporcionó la API key.");
  fs.writeFileSync(ENV, `STITCH_API_KEY=${k}\n`);
  return k;
}

async function descargar(url, destino) {
  if (!url) return false;
  const intentos = url.includes("googleusercontent") && !url.includes("=") ? [url + "=s0", url] : [url];
  for (const u of intentos) {
    try {
      const r = await fetch(u, { headers: u.includes('stitch.googleapis.com') ? { 'X-Goog-Api-Key': globalThis.__STITCH_KEY ?? '' } : {} });
      if (!r.ok) continue;
      let b = Buffer.from(await r.arrayBuffer()); try { const j = JSON.parse(b.toString('utf8')); if (j && typeof j.dataString === 'string') b = destino.endsWith('.png') ? Buffer.from(j.dataString, 'base64') : Buffer.from(j.dataString, 'utf8'); } catch {} fs.writeFileSync(destino, b);
      return true;
    } catch {}
  }
  return false;
}

async function guardarArchivos(screen, id) {
  const dir = path.join(SALIDA, id);
  fs.mkdirSync(dir, { recursive: true });
  let okHtml = false, okImg = false;
  try { okHtml = await descargar(await screen.getHtml(), path.join(dir, "screen.html")); } catch {}
  try { okImg = await descargar(await screen.getImage(), path.join(dir, "screen.png")); } catch {}
  if (!okHtml || !okImg) log("   (si falta algún archivo, corre después: node generar.mjs --descargar)");
  log(`   archivos: html ${okHtml ? "✓" : "✗"} · imagen ${okImg ? "✓" : "✗"}  -> mockups/${id}/`);
}

// Si la conexión se corta durante la generación (pasa seguido, tarda 2-10 min),
// la pantalla igual se crea en Stitch: la buscamos comparando la lista de pantallas.
async function recuperarPantallaNueva(project, idsPrevios, minutos = 0) {
  const fin = Date.now() + minutos * 60_000;
  while (Date.now() < fin) {
    await esperar(30_000);
    try {
      const nuevas = (await project.screens()).filter((s) => !idsPrevios.has(s.id));
      if (nuevas.length) return nuevas[nuevas.length - 1];
      log("   …sigue generando en Stitch");
    } catch (e) {
      log("   (no se pudo consultar la lista, reintento)", e.message);
    }
  }
  return null;
}

async function traerPantalla(client, projectId, screenId) {
  const raw = await client.callTool("get_screen", { name: `projects/${projectId}/screens/${screenId}` });
  return new Screen(client, { ...raw, id: screenId, projectId });
}

// ---------- principal ----------
async function main() {
  const args = process.argv.slice(2);
  const apiKey = await obtenerLlave();
  globalThis.__STITCH_KEY = apiKey;
  const client = new StitchToolClient({ apiKey, timeout: 900_000 });
  const sdk = new Stitch(client);
  const estado = leerEstado();

  if (args.includes("--probar")) {
    const ps = await sdk.projects();
    log(`Llave válida. Tienes ${ps.length} proyecto(s):`);
    for (const p of ps) console.log("  -", p.id, p.data?.title ?? "");
    await client.close();
    return;
  }

  // Proyecto
  let project;
  if (estado.projectId) {
    project = sdk.project(estado.projectId);
    log(`Usando proyecto existente ${estado.projectId}`);
  } else {
    project = await sdk.createProject(NOMBRE_PROYECTO);
    estado.projectId = project.id;
    guardarEstado(estado);
    log(`Proyecto creado: ${NOMBRE_PROYECTO} (${project.id})`);
  }

  // Modo descargar
  if (args.includes("--descargar")) {
    for (const [id, info] of Object.entries(estado.pantallas)) {
      log(`Descargando ${id}`);
      await guardarArchivos(await traerPantalla(client, estado.projectId, info.screenId), id);
    }
    await client.close();
    return;
  }

  // Modo editar
  if (args.includes("--editar")) {
    const { EDICIONES } = await import("./ediciones.mjs");
    for (const [id, prompt] of Object.entries(EDICIONES)) {
      const info = estado.pantallas[id];
      if (!info) { log(`✗ ${id}: aún no está generada, la salto`); continue; }
      const def = PANTALLAS.find((p) => p.id === id);
      log(`Editando ${id}…`);
      const idsPrevios = new Set();
      let nueva;
      try {
        const base = await traerPantalla(client, estado.projectId, info.screenId);
        nueva = await base.edit(`${prompt}\n\nMantén exactamente el sistema visual:\n${SISTEMA_VISUAL}`, def?.dispositivo);
      } catch (e) {
        log(`   conexión cortada (${e.message}); buscando el resultado en Stitch…`);
        nueva = await recuperarPantallaNueva(project, idsPrevios);
      }
      if (!nueva) { log(`✗ ${id}: no se obtuvo la edición`); continue; }
      info.historial = [...(info.historial ?? []), info.screenId];
      info.screenId = nueva.id;
      info.editadoEn = new Date().toISOString();
      guardarEstado(estado);
      await guardarArchivos(nueva, id);
    }
    await client.close();
    return;
  }

  // Modo generar
  const filtros = args.filter((a) => !a.startsWith("--"));
  const lista = PANTALLAS.filter((p) => !filtros.length || filtros.some((f) => p.id.startsWith(f)));
  const pendientes = lista.filter((p) => filtros.length || !estado.pantallas[p.id]);
  log(`${pendientes.length} pantalla(s) por generar (${lista.length - pendientes.length} ya listas). Cada una tarda 2-10 min.`);

  let i = 0;
  for (const p of pendientes) {
    i++;
    log(`[${i}/${pendientes.length}] Generando ${p.id} (${p.dispositivo})…`);
    const prompt = `${SISTEMA_VISUAL}\n${p.prompt}`;
    const idsPrevios = new Set();
    let screen = null;
    try {
      screen = await project.generate(prompt, p.dispositivo);
    } catch (e) {
      log(`   conexión cortada o error (${e.code ?? ""} ${e.message}); buscando el resultado en Stitch…`);
      if (e.code === "AUTH_FAILED" || e.code === "PERMISSION_DENIED") throw e;
      screen = await recuperarPantallaNueva(project, idsPrevios);
    }
    if (!screen) { log(`✗ ${p.id}: no se generó. Vuelve a correr el script para reintentar.`); continue; }
    estado.pantallas[p.id] = { screenId: screen.id, dispositivo: p.dispositivo, generadoEn: new Date().toISOString() };
    guardarEstado(estado);
    log(`✓ ${p.id} -> pantalla ${screen.id}`);
    await guardarArchivos(screen, p.id);
  }

  const faltan = PANTALLAS.filter((p) => !estado.pantallas[p.id]).map((p) => p.id);
  log(faltan.length ? `Terminé. Faltan: ${faltan.join(", ")} (vuelve a correrlo).` : "Terminé. Todas las pantallas están generadas.");
  log(`Ábrelas en https://stitch.withgoogle.com (proyecto "${NOMBRE_PROYECTO}") o en la carpeta mockups/.`);
  await client.close();
}

main().catch((e) => {
  console.error("\nERROR:", e.code ?? "", e.message);
  if (e.code === "AUTH_FAILED") console.error("La API key no es válida. Corrige el archivo .env y vuelve a intentar.");
  process.exit(1);
});
