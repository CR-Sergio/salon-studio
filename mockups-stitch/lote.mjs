// Genera en paralelo las pantallas indicadas, con límite de tiempo (para sesiones con tiempo máximo por comando).
// Uso: node lote.mjs A01 A02 A03   |   node lote.mjs --descargar
import fs from "node:fs";
import path from "node:path";
import { StitchToolClient, Stitch } from "@google/stitch-sdk";
import { PANTALLAS, SISTEMA_VISUAL } from "./pantallas.mjs";
const key = fs.readFileSync(".env","utf8").match(/STITCH_API_KEY=(\S+)/)[1];
const ESTADO = "estado.json";
const leer = () => fs.existsSync(ESTADO) ? JSON.parse(fs.readFileSync(ESTADO,"utf8")) : { projectId: null, pantallas: {} };
const t0 = Date.now(); const seg = () => ((Date.now()-t0)/1000).toFixed(0)+"s";
async function bajar(url, dest) {
  if (!url) return false;
  const headers = url.includes("stitch.googleapis.com") ? { "X-Goog-Api-Key": key } : {};
  for (const u of (url.includes("googleusercontent") && !url.includes("=") ? [url+"=s0", url] : [url])) {
    try { const r = await fetch(u, { headers }); if (r.ok) { let b = Buffer.from(await r.arrayBuffer()); try { const j = JSON.parse(b.toString('utf8')); if (j && typeof j.dataString === 'string') b = dest.endsWith('.png') ? Buffer.from(j.dataString, 'base64') : Buffer.from(j.dataString, 'utf8'); } catch {} fs.writeFileSync(dest, b); return true; } } catch {}
  }
  return false;
}
async function guardar(s, id) {
  const dir = path.join("mockups", id); fs.mkdirSync(dir, { recursive: true });
  const h = await bajar(s.htmlCode?.downloadUrl, path.join(dir, "screen.html"));
  const i = await bajar(s.screenshot?.downloadUrl, path.join(dir, "screen.png"));
  console.log(`  ${id}: html ${h?"✓":"✗"} png ${i?"✓":"✗"}`);
}
const client = new StitchToolClient({ apiKey: key, timeout: 168000 });
const est = leer();
if (process.argv.includes("--descargar")) {
  for (const [id, info] of Object.entries(est.pantallas)) {
    const s = await client.callTool("get_screen", { name: `projects/${est.projectId}/screens/${info.screenId}` });
    await guardar(s, id);
  }
  process.exit(0);
}
const ids = process.argv.slice(2);
const lista = PANTALLAS.filter(p => ids.some(f => p.id.startsWith(f)));
console.log(`Generando en paralelo: ${lista.map(p=>p.id).join(", ")}`);
await Promise.allSettled(lista.map(async p => {
  try {
    const r = await client.callTool("generate_screen_from_text", { projectId: est.projectId, prompt: `${SISTEMA_VISUAL}\n${p.prompt}`, deviceType: p.dispositivo });
    const s = (r?.outputComponents ?? []).find(c => c?.design?.screens)?.design?.screens?.[0];
    if (!s) throw new Error("respuesta sin pantalla: " + JSON.stringify(r).slice(0,700));
    const e = leer(); e.pantallas[p.id] = { screenId: s.id, dispositivo: p.dispositivo, generadoEn: new Date().toISOString() };
    fs.writeFileSync(ESTADO, JSON.stringify(e, null, 2));
    console.log(`✓ ${p.id} en ${seg()}`);
    await guardar(s, p.id);
  } catch (e) { console.log(`✗ ${p.id} en ${seg()}: ${e.message}`); }
}));
process.exit(0);
