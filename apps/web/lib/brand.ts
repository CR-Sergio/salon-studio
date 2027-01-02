// Marca de cada empresa (DEC 23/12/2026): el core-api manda la paleta ya revisada para contraste AA.
import { darkBrand } from "./brand-dark";

export interface Palette { primary: string; soft: string; ink: string; dark: string }
export interface Brand {
  name: string;
  tagline: string | null;
  palette: Palette;
  logo_url: string | null;
  contact_phone: string | null;
  contact_email: string | null;
  website: string | null;
  proposal_note: string | null;
}

const FACTORY_PRIMARY = "#2036C7"; // docs/IDENTIDAD_VISUAL.md
export const isFactoryBrand = (palette: Palette) => palette.primary.toUpperCase() === FACTORY_PRIMARY;
export const FACTORY_TITLE = "Salón Studio · Banquetería & Galas";
const VARIABLE: Record<keyof Palette, string> = { primary: "--c-gold", soft: "--c-gold-soft", ink: "--c-gold-ink", dark: "--c-navy" };
const channels = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(" ");

export const darkVars = (palette: Palette) =>
  Object.fromEntries(Object.entries(darkBrand(palette)).map(([name, color]) => [`--d-${name}`, color.join(" ")]));

/** Pinta la página con la marca de la empresa. Regresa cómo volver a la de Salón Studio (al salir a /login o /plataforma). */
export function applyBrand(brand: Brand): () => void {
  const root = document.documentElement;
  for (const key of Object.keys(VARIABLE) as (keyof Palette)[]) root.style.setProperty(VARIABLE[key], channels(brand.palette[key]));
  const dark = darkVars(brand.palette);
  for (const [name, color] of Object.entries(dark)) root.style.setProperty(name, color);
  // Next vuelve a poner el título de fábrica en cada navegación. Se compara con lo que el navegador dejó escrito, no con el
  // nombre: junta los espacios dobles, y con el nombre nunca serían iguales
  document.title = brand.name;
  const shown = document.title;
  const watch = new MutationObserver(() => { if (document.title !== shown) document.title = brand.name; });
  watch.observe(document.head, { childList: true, subtree: true, characterData: true });
  return () => {
    watch.disconnect();
    document.title = FACTORY_TITLE;
    [...Object.values(VARIABLE), ...Object.keys(dark)].forEach((name) => root.style.removeProperty(name));
  };
}

/** El primer número completo de lo que se escribió («55 1234 5678 ext. 102», «55 1111 1111 / 55 2222 2222»); vacío si no hay. */
export const dialable = (phone: string) =>
  phone.split(/\s[-–—]\s|[^\d\s+().–—-]/).map((part) => part.replace(/[^+\d]/g, "")).find((n) => n.length >= 7) ?? phone.replace(/[^+\d]/g, "");
