// Autoprueba de la marca en modo oscuro (MrM, 01/01/2027; IDENTIDAD_VISUAL: contraste WCAG AA): `npm run check:format`.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { contrast, DARK_HIGH, DARK_SURFACE, darkBrand, type Rgb } from "./brand-dark.ts";

const WHITE: Rgb = [255, 255, 255];
const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
const inCss = (name: string, from = 0) => css.slice(from, css.indexOf("}", from)).match(new RegExp(`--${name}: (\\d+ \\d+ \\d+);`))?.[1];

for (const [primary, dark] of [["#2036C7", "#1E31B8"], ["#7B5811", "#121C2A"], ["#3F6B3A", "#1D2A1E"], ["#A2356B", "#2A1730"], ["#097453", "#1B0A33"], ["#000000", "#000000"], ["#6B6B00", "#092589"], ["#0000FF", "#000088"]]) {
  const d = darkBrand({ primary, dark, soft: "", ink: "" });
  const at = `${primary} / ${dark}`;
  for (const fill of ["gold-fill", "navy-fill"]) assert(contrast(d[fill], WHITE) >= 4.5, `botón ${fill} con texto blanco: ${at}`);
  assert(contrast(d.menu, WHITE) >= 9, `menú: ${at}`);
  for (const ground of [DARK_SURFACE, DARK_HIGH, d["gold-soft-fill"]]) assert(contrast(d["gold-text"], ground) >= 4.5, `texto de marca: ${at}`);
}

for (const [name, color] of Object.entries(darkBrand({ primary: "#2036C7", dark: "#1E31B8", soft: "", ink: "" }))) assert.equal(inCss(`d-${name}`, css.indexOf(":root {")), color.join(" "), name);
const darkBlock = css.indexOf('[data-theme="dark"]');
assert.equal(inCss("c-surface", darkBlock), DARK_SURFACE.join(" "));
assert.equal(inCss("c-surface-high", darkBlock), DARK_HIGH.join(" "));

const lightBlock = css.indexOf('[data-theme="light"] {');
for (const from of [lightBlock, darkBlock]) {
  const color = (name: string) => inCss(`c-${name}`, from)!.split(" ").map(Number) as Rgb;
  for (const tone of ["success", "error", "rosa", "violeta", "cian", "ambar"])
    for (const ground of ["surface", `${tone}-bg`]) assert(contrast(color(tone), color(ground)) >= 4.5, `${tone} sobre ${ground}`);
  for (const text of ["on-surface", "on-surface-variant"])
    for (const ground of ["background", "surface", "surface-low", "surface-high"]) assert(contrast(color(text), color(ground)) >= 4.5, `${text} sobre ${ground}`);
  for (const fill of ["success-fill", "error-fill"]) assert(contrast(color(fill), WHITE) >= 4.5, fill);
}

console.log("brand-dark: ok");
