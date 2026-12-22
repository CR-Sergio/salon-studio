// Textos de producto: las referencias a documentos y sprints van en comentarios (CLAUDE.md), no en la pantalla
import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

const ROOT = path.resolve(__dirname, "..");

function sources(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) return sources(p);
    return /\.tsx$/.test(e.name) ? [p] : [];
  });
}

function withoutComments(src: string): string {
  return src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[\s;,{(])\/\/.*$/gm, "$1");
}

const VISIBLE_LEAKS: [string, RegExp][] = [
  ["referencia a un sprint", /Sprint \d/],
  ["referencia a una decisión", /\(DEC\b|\bDEC P-\d|\bP-\d+\)/],
  ["referencia al Operativo", /Operativo §/],
  ["referencia al SRS", /SRS §/],
  ["plural fijo", /\} secciones/],
];

test("ninguna pantalla muestra referencias a documentos, sprints ni plurales fijos", () => {
  const found: string[] = [];
  for (const dir of ["app", "components"]) {
    for (const file of sources(path.join(ROOT, dir))) {
      const text = withoutComments(fs.readFileSync(file, "utf8"));
      for (const [label, re] of VISIBLE_LEAKS) if (re.test(text)) found.push(`${path.relative(ROOT, file)}: ${label}`);
    }
  }
  expect(found).toEqual([]);
});
