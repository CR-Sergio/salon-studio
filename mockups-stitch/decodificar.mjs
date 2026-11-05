// Convierte archivos descargados en formato JSON {dataString: base64} a su contenido real.
import fs from "node:fs"; import path from "node:path";
for (const d of fs.readdirSync("mockups")) for (const f of ["screen.png","screen.html"]) {
  const p = path.join("mockups", d, f); if (!fs.existsSync(p)) continue;
  const b = fs.readFileSync(p); if (b[0] !== 0x7b) continue;
  try { const j = JSON.parse(b.toString("utf8")); if (j.dataString) { fs.writeFileSync(p, Buffer.from(j.dataString, "base64")); console.log("decodificado", p); } } catch {}
}
