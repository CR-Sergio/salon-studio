// Los colores de marca en modo oscuro (docs/IDENTIDAD_VISUAL.md)
import type { Palette } from "./brand";

export type Rgb = [number, number, number];
export const DARK_SURFACE: Rgb = [22, 26, 49];
export const DARK_HIGH: Rgb = [42, 48, 82];
const WHITE: Rgb = [255, 255, 255];
const BLACK: Rgb = [0, 0, 0];

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as Rgb;
const mix = (a: Rgb, b: Rgb, share: number) => a.map((v, i) => Math.round(v * (1 - share) + b[i] * share)) as Rgb;
const luminance = (c: Rgb) => {
  const [r, g, b] = c.map((v) => { const s = v / 255; return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
export const contrast = (a: Rgb, b: Rgb) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

const lighten = (color: Rgb, share: number): Rgb => {
  const [hi, lo] = [Math.max(...color) / 255, Math.min(...color) / 255];
  const l = (hi + lo) / 2;
  const s = hi === lo ? 0 : (hi - lo) / (1 - Math.abs(2 * l - 1));
  const next = l + (1 - l) * share;
  const spread = s * (1 - Math.abs(2 * next - 1));
  return color.map((v) => Math.round(255 * (next + (hi === lo ? 0 : ((v / 255 - lo) / (hi - lo) - 0.5) * spread)))) as Rgb;
};

const lightestFill = (color: Rgb, ratio: number) => {
  let fill = color;
  for (let share = 0.02; share < 1; share += 0.02) {
    const next = lighten(color, share);
    if (contrast(next, WHITE) < ratio) break;
    fill = next;
  }
  return fill;
};
const readable = (color: Rgb, grounds: Rgb[]) => {
  let text = color;
  for (let share = 0; share <= 1 && grounds.some((g) => contrast(text, g) < 4.6); share += 0.02) text = lighten(color, share);
  return text;
};

export function darkBrand(palette: Palette): Record<string, Rgb> {
  const [primary, navy] = [rgb(palette.primary), rgb(palette.dark)];
  const soft = mix(DARK_SURFACE, primary, 0.35);
  const text = readable(primary, [DARK_SURFACE, DARK_HIGH, soft]);
  return {
    menu: mix(navy, BLACK, 0.45),
    "navy-fill": lightestFill(navy, 7),
    "gold-fill": lightestFill(primary, 4.6),
    "gold-soft-fill": soft,
    "gold-text": text,
    "gold-soft-line": mix(DARK_SURFACE, text, 0.45),
  };
}
