// Modo claro u oscuro (MrM, 01/01/2027): arranca con el del dispositivo y recuerda el que elija la persona.
export type Theme = "light" | "dark";
const KEY = "salon.theme";

const VELADA_PATH = "/propuesta/"; // B04 tiene su propio diseño, sin modo claro ni oscuro

/** Va en el <head>, antes de pintar: sin esto, quien usa el modo oscuro vería un destello blanco en cada carga. */
export const THEME_SCRIPT = `(function(){var t=null;try{t=localStorage.getItem("${KEY}")}catch(e){}
if(!t)t=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";
document.documentElement.dataset.theme=location.pathname.indexOf("${VELADA_PATH}")===0?"velada":t})()`;

export const currentTheme = (): Theme => (document.documentElement.dataset.theme === "dark" ? "dark" : "light");

export function setTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(KEY, theme);
  } catch {}
}

export function onThemeChange(listener: () => void): () => void {
  const watch = new MutationObserver(listener);
  watch.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => watch.disconnect();
}
