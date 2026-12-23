// Marca de cada empresa (DEC 23/12/2026): el core-api manda la paleta ya revisada para contraste AA.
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

const VARIABLE: Record<keyof Palette, string> = { primary: "--c-gold", soft: "--c-gold-soft", ink: "--c-gold-ink", dark: "--c-navy" };
const channels = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(" ");

/** Pinta la página con la marca de la empresa. Regresa cómo volver a la de Salón Studio (al salir a /login o /plataforma). */
export function applyBrand(brand: Brand): () => void {
  const root = document.documentElement;
  for (const key of Object.keys(VARIABLE) as (keyof Palette)[]) root.style.setProperty(VARIABLE[key], channels(brand.palette[key]));
  // Next vuelve a poner el título de fábrica en cada navegación
  const title = document.title;
  const name = () => { if (document.title !== brand.name) document.title = brand.name; };
  name();
  const watch = new MutationObserver(name);
  watch.observe(document.head, { childList: true, subtree: true, characterData: true });
  return () => {
    watch.disconnect();
    document.title = title;
    Object.values(VARIABLE).forEach((name) => root.style.removeProperty(name));
  };
}

/** El primer número de lo que se escribió: «55 1234 5678 ext. 102» y «55 1111 1111 / 55 2222 2222» marcan solo el primero. */
export const dialable = (phone: string) => (/^[^\d+]*(\+?[\d\s().-]*)/.exec(phone)?.[1] ?? "").replace(/[^+\d]/g, "");
